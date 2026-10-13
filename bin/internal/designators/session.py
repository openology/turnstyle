"""Finds the session a ``desig`` call belongs to: its id, turn, log and root.

Nothing here is reconstructed.  The session id comes from ``--session`` or from
``$CLAUDE_CODE_SESSION_ID``, which Claude Code sets for every shell it runs.  The
turn id comes from ``--turn`` or from the newest ``## Input <turn>`` heading in
the session's user-inputs log -- the same id the UserPromptSubmit hook
(rc/claude-hooks/log_user_input.py) injects into context as ``System Info: Turn``.
That hook records the log's current path in ``~/.claude/sessions/<session-id>``.

Design, interpretation rules and maintenance rules: docs/tool-spec-for-desig.md.  Read it
before changing this file, and change it in the same commit.
"""

from __future__ import annotations

import dataclasses
import json
import os
import re
from pathlib import Path

from . import RefusedError
from .gitutil import branch, toplevel

SESSIONS_DIR = Path.home() / '.claude' / 'sessions'
# A DISCARD session's record lives here, under docs/designators/, which the global
# excludes file (rc/gitignore) ignores.
DISCARD_SUBDIR = 'discard'
TURN_ID = re.compile(r'\d+\.\d{8}T\d{6}')
_SESSION_ID = re.compile(r'[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}')
_INPUT = re.compile(r'^## Input (\S+)', re.MULTILINE)


@dataclasses.dataclass(frozen=True)
class Session:
    """Where one agent session keeps its records, and which turn it is on."""

    session_id: str
    root: Path
    log_path: Path | None
    title: str | None
    turn: str | None
    branch: str

    @property
    def record_path(self) -> Path:
        """``docs/designators/<id>.tsv``, under ``discard/`` for a DISCARD session."""
        return self._record_in(discard=self.is_discard)

    @property
    def other_record_path(self) -> Path:
        """Where the record was kept before a rename flipped DISCARD status."""
        return self._record_in(discard=not self.is_discard)

    def _record_in(self, discard: bool) -> Path:
        directory = self.root / 'docs' / 'designators'
        if discard:
            directory /= DISCARD_SUBDIR
        return directory / f'{self.session_id}.tsv'

    @property
    def is_discard(self) -> bool:
        """A ``DISCARD`` session writes its records but never commits them."""
        return self.log_path is not None and 'DISCARD' in self.log_path.name

    def require_turn(self) -> str:
        if self.turn is None:
            raise RefusedError(
                'The current turn id is unknown: the session log has no stamped '
                '"## Input <turn>" heading as its newest entry.  Pass --turn with '
                'the id from the latest "System Info: Turn" line.'
            )
        return self.turn

    def relative(self, path: Path) -> str:
        """``path`` relative to the root when it lies inside it, else absolute."""
        try:
            return str(path.resolve().relative_to(self.root.resolve()))
        except ValueError:
            return str(path)


def discover(session_id: str | None, turn: str | None, root: Path | None) -> Session:
    """Builds the Session for this call from flags, environment and the log."""
    sid = _resolve_id(session_id or os.environ.get('CLAUDE_CODE_SESSION_ID'))
    log = _log_path(sid)
    if root is None:
        root = _root_of(log) or toplevel(Path.cwd())
    if root is None:
        raise RefusedError('Not inside a git worktree; pass --root.')
    if turn is not None and not TURN_ID.fullmatch(turn):
        raise RefusedError(f'--turn {turn!r} is not a <turn>.<stamp> id.')
    if turn is None and log is not None:
        turn = _latest_turn(log)
    return Session(sid, root, log, _title(log), turn, branch(root))


def _resolve_id(value: str | None) -> str:
    """A full session id from a full id or a unique prefix of a known one."""
    if not value:
        raise RefusedError(
            'No session id: pass --session, or run desig from a Claude Code '
            'session, which sets $CLAUDE_CODE_SESSION_ID.'
        )
    if _SESSION_ID.fullmatch(value):
        return value
    known = sorted(p.name for p in SESSIONS_DIR.glob(f'{value}*'))
    if len(known) == 1:
        return known[0]
    detail = f'it matches {", ".join(known)}' if known else 'it matches none'
    raise RefusedError(f'--session {value!r} is not a unique prefix: {detail}.')


def _log_path(session_id: str) -> Path | None:
    """The session's user-inputs log, as the prompt hook last recorded it."""
    state = SESSIONS_DIR / session_id
    if state.is_file():
        recorded = Path(state.read_text().strip())
        if recorded.is_file():
            return recorded
    top = toplevel(Path.cwd())
    if top is None:
        return None
    candidates = sorted((top / 'docs' / 'user_inputs').glob(f'*__{session_id}.md'))
    if len(candidates) > 1:
        # A /rename leaves the old log behind, frozen; the live one has the
        # newest turn in it.
        candidates.sort(key=lambda p: _turn_number(_latest_turn(p)))
        if _latest_turn(candidates[-1]) == _latest_turn(candidates[-2]):
            names = ', '.join(p.name for p in candidates)
            raise RefusedError(f"Several logs could be this session's: {names}.")
    return candidates[-1] if candidates else None


def _root_of(log: Path | None) -> Path | None:
    """The project root that owns a log kept at <root>/docs/user_inputs/."""
    if log is None or log.parent.name != 'user_inputs':
        return None
    docs = log.parent.parent
    return docs.parent if docs.name == 'docs' else None


def _title(log: Path | None) -> str | None:
    """The session name from the log's JSON header line, if it has one."""
    if log is None:
        return None
    with log.open(encoding='utf-8') as fh:
        first = fh.readline().rstrip('\n')
    if not first.startswith('# '):
        return None
    try:
        header = json.loads(first[2:])
    except json.JSONDecodeError:
        return None
    return header.get('title') if isinstance(header, dict) else None


def _latest_turn(log: Path) -> str | None:
    """The newest turn id in a log, or None when the newest entry has none."""
    headings = _INPUT.findall(log.read_text(encoding='utf-8'))
    if headings and TURN_ID.fullmatch(headings[-1]):
        return headings[-1]
    return None


def _turn_number(turn: str | None) -> int:
    return int(turn.split('.', 1)[0]) if turn else -1
