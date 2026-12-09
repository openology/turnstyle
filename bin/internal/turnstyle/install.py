"""Installs this repository, and any overlays, into ``~/.claude``.

What lands where
----------------
* ``~/.claude/CLAUDE.md`` links to ``claude/CLAUDE.md``.  That file ends by
  importing ``~/.claude/overlay/CLAUDE.md``, which the installer writes: one
  ``@<path>`` import per overlay that has a ``CLAUDE.md``.
* ``~/.claude/{rules,docs,hooks,skills}/`` are real directories holding one
  link per entry: first every entry of ``claude/<kind>/``, then every entry of
  each overlay's ``<kind>/``, in overlay order.  An overlay entry with the same
  name as an earlier one replaces it, which is how an overlay overrides a base
  rule.
* ``~/.claude/settings.json`` links to ``state/settings/claude-settings.json``,
  which is untracked and edited only by hand (and by Claude Code).  The
  installer never writes it, except to seed it once from an existing file when
  asked to with ``--adopt-settings``.  See ``settings.py`` for the check that
  compares it with the overlays' settings.

The overlay list is saved to ``state/install.json`` so that the settings check
can run later without being told it again.

Safety
------
The installer replaces only symlinks and the files it generates.  A real file
or directory where it wants a link is reported and left alone, and the run
exits non-zero.  A link it made earlier whose source has gone is removed; it
recognizes its own links by their pointing into this repository or into a
listed overlay.
"""

from __future__ import annotations

import json
import shutil
from dataclasses import dataclass, field
from pathlib import Path

KINDS = ('rules', 'docs', 'hooks', 'skills')
OVERLAY_IMPORTS = Path('overlay') / 'CLAUDE.md'
SETTINGS_DIR = Path('settings')
LIVE_SETTINGS = 'claude-settings.json'
INSTALL_RECORD = 'install.json'
SKIP_NAMES = {'__pycache__', '.dir'}


@dataclass
class Plan:
    """The installer's inputs."""

    repo: Path
    target: Path
    state: Path
    overlays: list[Path]
    dry_run: bool = False
    adopt_settings: bool = False


@dataclass
class Report:
    """What a run did, and what it refused to do."""

    actions: list[str] = field(default_factory=list)
    problems: list[str] = field(default_factory=list)


def _owned(link: Path, roots: list[Path]) -> bool:
    """Whether ``link`` is a symlink this installer made (points into a root)."""
    if not link.is_symlink():
        return False
    dest = Path(link.readlink())
    if not dest.is_absolute():
        dest = link.parent / dest
    return any(dest == r or r in dest.parents for r in roots)


def _link(plan: Plan, report: Report, link: Path, source: Path) -> None:
    """Points ``link`` at ``source``, replacing only a symlink."""
    if link.is_symlink() and Path(link.readlink()) == source:
        return
    if link.exists() and not link.is_symlink():
        report.problems.append(f'{link} is a real file or directory; left alone')
        return
    report.actions.append(f'link {link} -> {source}')
    if plan.dry_run:
        return
    if link.is_symlink():
        link.unlink()
    link.parent.mkdir(parents=True, exist_ok=True)
    link.symlink_to(source)


def _write(plan: Plan, report: Report, path: Path, text: str) -> None:
    """Writes a generated file when its content changed."""
    if path.is_file() and not path.is_symlink() and path.read_text() == text:
        return
    if path.is_symlink() or (path.exists() and not path.is_file()):
        report.problems.append(f'{path} is not a plain file; left alone')
        return
    report.actions.append(f'write {path}')
    if not plan.dry_run:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)


def _entries(directory: Path) -> list[Path]:
    if not directory.is_dir():
        return []
    return sorted(p for p in directory.iterdir() if p.name not in SKIP_NAMES)


def _install_kind(plan: Plan, report: Report, kind: str, roots: list[Path]) -> None:
    target_dir = plan.target / kind
    wanted: dict[str, Path] = {}
    for source_dir in [plan.repo / 'claude' / kind] + [o / kind for o in plan.overlays]:
        for entry in _entries(source_dir):
            wanted[entry.name] = entry

    if target_dir.is_symlink():
        # The layout before overlays: one link for the whole directory.
        report.actions.append(f'replace directory link {target_dir} with a directory')
        if plan.dry_run:
            # Looking through the link would show the files it points at.
            report.actions.extend(
                f'link {target_dir / n} -> {s}' for n, s in wanted.items()
            )
            return
        target_dir.unlink()
    if not plan.dry_run:
        target_dir.mkdir(parents=True, exist_ok=True)

    if target_dir.is_dir():
        for existing in sorted(target_dir.iterdir()):
            if existing.name not in wanted and _owned(existing, roots):
                report.actions.append(f'remove stale link {existing}')
                if not plan.dry_run:
                    existing.unlink()
    for name, source in wanted.items():
        _link(plan, report, target_dir / name, source)


def _install_settings(plan: Plan, report: Report) -> None:
    settings_dir = plan.state / SETTINGS_DIR
    live = settings_dir / LIVE_SETTINGS
    link = plan.target / 'settings.json'
    if not live.exists():
        current = link.resolve() if link.exists() else None
        if plan.adopt_settings and current is not None and current.is_file():
            report.actions.append(f'seed {live} from {current}')
            if not plan.dry_run:
                settings_dir.mkdir(parents=True, exist_ok=True)
                shutil.copy2(current, live)
        else:
            report.problems.append(
                f'{live} does not exist.  Create it by hand, or re-run with '
                '--adopt-settings to copy the current ~/.claude/settings.json'
            )
            return
    if link.exists() and not link.is_symlink():
        report.problems.append(
            f'{link} is a real file.  Move it to {live} (or re-run with '
            '--adopt-settings after moving it aside), then re-run'
        )
        return
    _link(plan, report, link, live)


def install(plan: Plan) -> Report:
    """Brings ``plan.target`` in line with the repository and the overlays."""
    report = Report()
    for overlay in plan.overlays:
        if not overlay.is_dir():
            report.problems.append(f'overlay {overlay} is not a directory')
    if report.problems:
        return report

    roots = [plan.repo, *plan.overlays]
    _link(plan, report, plan.target / 'CLAUDE.md', plan.repo / 'claude' / 'CLAUDE.md')
    imports = [
        f'@{o / "CLAUDE.md"}' for o in plan.overlays if (o / 'CLAUDE.md').is_file()
    ]
    header = '<!-- Written by TurnStyle install.py; edits are overwritten. -->'
    _write(
        plan,
        report,
        plan.target / OVERLAY_IMPORTS,
        '\n'.join([header, *imports]) + '\n',
    )
    for kind in KINDS:
        _install_kind(plan, report, kind, roots)
    _install_settings(plan, report)

    record = json.dumps({'overlays': [str(o) for o in plan.overlays]}, indent=2) + '\n'
    _write(plan, report, plan.state / INSTALL_RECORD, record)
    return report


def recorded_overlays(state: Path) -> list[Path]:
    """The overlays the last install used, from ``state/install.json``."""
    path = state / INSTALL_RECORD
    if not path.is_file():
        return []
    return [Path(p) for p in json.loads(path.read_text()).get('overlays', [])]
