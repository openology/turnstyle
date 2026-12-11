"""Checks that the global rule files are installed, for the session hooks.

claude/rules/turnstyle.md keeps most rules in ~/.claude/rules and ~/.claude/docs, which
install.py fills with links into this repository.  A session started without them runs
without those rules and does not know it, so session_start.py reports a broken
install to the user and to the agent, and check_rule_files.py refuses every prompt
until the session is restarted on a working install.

Setting CLAUDE_SKIP_RULE_LINK_CHECK=1 when launching Claude skips the check, for
when the check itself is wrong.  Both hooks say so when it is set.
"""

from __future__ import annotations

import os
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
SKIP_VAR = 'CLAUDE_SKIP_RULE_LINK_CHECK'
# Sessions that started on a broken install; one empty file per session id.
# Kept out of ~/.claude/sessions, where desig resolves session-id prefixes.
MARKER_DIR = Path.home() / '.claude' / 'rule-link-check'
# Installed directory -> tracked source.  Every .md the source holds must also
# be visible in the installed directory, where an overlay may replace it.
RULE_LINKS = {
    Path.home() / '.claude' / 'rules': REPO / 'claude' / 'rules',
    Path.home() / '.claude' / 'docs': REPO / 'claude' / 'docs',
}
REQUIRED = {
    'rules': [
        'citing-commits.md',
        'coding-guidance.md',
        'designator-record-format.md',
        'designator-records.md',
        'git-conventions.md',
        'todo-files.md',
        'turnstyle.md',
    ],
    'docs': ['collisions-across-branches.md'],
}


def skipped() -> bool:
    return os.environ.get(SKIP_VAR, '') not in ('', '0')


def problems() -> list[str]:
    """Every way the rule links fall short; empty when they are installed."""
    found = []
    for link, source in RULE_LINKS.items():
        names = REQUIRED[link.name]
        missing_source = [n for n in names if not (source / n).is_file()]
        if missing_source:
            found.append(f'{source} lacks {", ".join(missing_source)}')
        if not link.is_symlink() and not link.is_dir():
            found.append(f'{link} does not exist')
            continue
        expected = set(names) | {f.name for f in source.glob('*.md')}
        unseen = sorted(n for n in expected if not (link / n).is_file())
        if unseen:
            found.append(f'{link} does not show {", ".join(unseen)}')
    return found


def marker(session_id: str) -> Path:
    return MARKER_DIR / session_id


def mark_broken(session_id: str, found: list[str]) -> None:
    MARKER_DIR.mkdir(parents=True, exist_ok=True)
    marker(session_id).write_text('\n'.join(found) + '\n')


def clear_mark(session_id: str) -> None:
    marker(session_id).unlink(missing_ok=True)


def fix_text() -> str:
    return (
        'Re-run install.py from your TurnStyle checkout (or the setup script '
        'that calls it) in a terminal, then start a new Claude '
        'session (or resume this one): the always-loaded rules load only when a '
        f'session starts.  To bypass the check because it is wrong, launch Claude '
        f'with {SKIP_VAR}=1.'
    )


# -- Whether Claude Code actually loaded them (InstructionsLoaded) ----------

# One file per session listing every instruction file Claude Code reported
# loading, written by record_instructions_loaded.py: '<load_reason>\t<path>'.
LOADED_DIR = MARKER_DIR / 'loaded'


def loaded_path(session_id: str) -> Path:
    return LOADED_DIR / session_id


def record_loaded(session_id: str, load_reason: str, file_path: str) -> None:
    LOADED_DIR.mkdir(parents=True, exist_ok=True)
    with loaded_path(session_id).open('a', encoding='utf-8') as fh:
        fh.write(f'{load_reason}\t{file_path}\n')


def always_loaded() -> list[Path]:
    """The rule files Claude Code should load at every session start.

    Every rule file in the tracked source without ``paths:`` frontmatter,
    turnstyle.md among them.  A path-scoped rule loads only on demand.  The user's own
    ~/.claude/CLAUDE.md is not checked: it is optional.
    """
    files = []
    for rule in sorted(RULE_LINKS[Path.home() / '.claude' / 'rules'].glob('*.md')):
        head = rule.read_text(encoding='utf-8').split('\n', 3)
        if not (head[0] == '---' and len(head) > 1 and head[1].startswith('paths:')):
            files.append(rule)
    return files


def start_cycle(session_id: str) -> None:
    """Forgets what earlier starts of this session loaded.

    Every start, resume, clear or compaction loads the instruction files afresh,
    so a record left from an earlier process would describe the wrong load.
    """
    LOADED_DIR.mkdir(parents=True, exist_ok=True)
    for path in (
        loaded_path(session_id),
        LOADED_DIR / f'{session_id}.warned',
        LOADED_DIR / f'{session_id}.prompts',
    ):
        path.unlink(missing_ok=True)


def count_prompt(session_id: str) -> int:
    """This prompt's number since the session last started, counting from 1.

    InstructionsLoaded reports the files loaded at a start around the first
    prompt, apparently after the prompt hook runs, so the load check can only
    judge from the second prompt on.
    """
    LOADED_DIR.mkdir(parents=True, exist_ok=True)
    counter = LOADED_DIR / f'{session_id}.prompts'
    try:
        count = int(counter.read_text().strip()) + 1
    except (OSError, ValueError):
        count = 1
    counter.write_text(f'{count}\n')
    return count


def unloaded(session_id: str) -> list[str] | None:
    """Always-loaded files Claude Code did not report loading in this session.

    None when nothing was recorded at all: the recording hook may not be
    installed or may not have run, so absence then proves nothing.
    """
    record = loaded_path(session_id)
    if not record.is_file():
        return None
    paths = {
        Path(line.split('\t', 1)[-1]).resolve()
        for line in record.read_text(encoding='utf-8').splitlines()
        if line.strip()
    }
    if not paths:
        return None
    return [str(f) for f in always_loaded() if f.resolve() not in paths]
