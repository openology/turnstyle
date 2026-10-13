"""The few read-only git queries ``desig`` needs.  Nothing here writes to git.

Design, interpretation rules and maintenance rules: docs/tool-spec-for-desig.md.  Read it
before changing this file, and change it in the same commit.
"""

from __future__ import annotations

import subprocess
from pathlib import Path

from . import RefusedError


def git(cwd: Path, *args: str) -> subprocess.CompletedProcess[str]:
    """Runs git in ``cwd`` without raising; the caller inspects the result."""
    return subprocess.run(
        ['git', *args], cwd=cwd, capture_output=True, text=True, check=False
    )


def toplevel(cwd: Path) -> Path | None:
    """The root of the worktree containing ``cwd``, or None outside git."""
    result = git(cwd, 'rev-parse', '--show-toplevel')
    return Path(result.stdout.strip()) if result.returncode == 0 else None


def branch(root: Path) -> str:
    """The checked-out branch, ``detached HEAD``, or ``no branch`` outside git."""
    result = git(root, 'rev-parse', '--abbrev-ref', 'HEAD')
    if result.returncode != 0:
        return 'no branch'
    name = result.stdout.strip()
    return 'detached HEAD' if name == 'HEAD' else name


def is_ignored(path: Path, root: Path) -> bool:
    """Whether git ignores ``path``, so that it can never be committed."""
    return git(root, 'check-ignore', '-q', str(path)).returncode == 0


def is_tracked(path: Path, root: Path) -> bool:
    """Whether ``path`` is in git's index, so that deleting it changes the tree."""
    return git(root, 'ls-files', '--error-unmatch', '--', str(path)).returncode == 0


def cite(rev: str, cwd: Path) -> str:
    """A commit citation, ``<sha7> @<author date>``, read from git.

    The form rc/claude-rules/citing-commits.md requires.  Both halves come
    from ``git log``, because a reconstructed date makes a citation permanently
    unfollowable by ``sha-map.py repoint``.
    """
    result = git(cwd, 'log', '-1', '--abbrev=7', '--format=%h %aI', rev, '--')
    if result.returncode != 0 or not result.stdout.strip():
        raise RefusedError(f'git cannot resolve {rev!r}: {result.stderr.strip()}')
    sha, date = result.stdout.split()
    return f'{sha} @{date}'
