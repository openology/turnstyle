"""Finds the session a ``desig`` call belongs to: its id, turn, log and root.

Nothing here is reconstructed.  The session id comes from ``--session`` or from
``$CLAUDE_CODE_SESSION_ID``, which Claude Code sets for every shell it runs.  The
turn id comes from ``--turn``, which names a turn in the session's user-inputs
log, or else from the newest ``## Input <turn>`` heading in it.  The agent asks
``desig turn`` once per response and passes the id it prints to every call in
that response, so a turn added while it works does not move it.  ``inputs``
keeps the log, and records its current path in ``~/.claude/sessions/<id>``
where it can.

Design, interpretation rules and maintenance rules: docs/tool-spec-for-desig.md.  Read it
before changing this file, and change it in the same commit.
"""

from __future__ import annotations

import dataclasses
import json
import os
import re
from pathlib import Path

from . import RefusedError, inputs
from .gitutil import branch, toplevel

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
    sync_error: str | None = None
    """Why the log could not be brought up to date from the transcript, if so."""
    explicit_turn: bool = False
    appended: int = 0
    """How many log entries this call added from the transcript."""
    moved_from: Path | None = None
    """The log this call copied into the session's current project, if any."""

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

    def require_given_turn(self) -> str:
        """The turn for a call that writes the record, which must name it."""
        if not self.explicit_turn and self.sync_error:
            return self.require_turn()  # refuses, naming why the log is stale
        if not self.explicit_turn:
            raise RefusedError(
                'Pass --turn: run "desig turn" once at the start of the response '
                'and pass the id it prints to every desig call in that response.'
            )
        return self.require_turn()

    def require_turn(self) -> str:
        if self.sync_error and not self.explicit_turn:
            raise RefusedError(
                f"{self.sync_error}  Without it the log's newest turn may be "
                'stale, so it is not used.'
            )
        if self.turn is None:
            raise RefusedError(
                'The current turn id is unknown: the session log has no stamped '
                '"## Input <turn>" heading as its newest entry.  Run "desig input" '
                'to record the prompts, or pass --turn.'
            )
        return self.turn

    def relative(self, path: Path) -> str:
        """``path`` relative to the root when it lies inside it, else absolute."""
        try:
            return str(path.resolve().relative_to(self.root.resolve()))
        except ValueError:
            return str(path)


def discover(
    session_id: str | None,
    turn: str | None,
    root: Path | None,
    write_log: bool = True,
) -> Session:
    """Builds the Session for this call from flags, environment and the log.

    Unless ``write_log`` is false the log is first brought up to date from Claude
    Code's transcript (``inputs.sync``), so the newest turn is the prompt being
    answered.  A transcript that cannot be read is recorded in ``sync_error``
    rather than raised, so that read-only commands still work; ``require_turn``
    refuses to use the log's turn then, unless ``--turn`` was given.  ``--turn``
    may name any turn in the log, not only the newest.  Without ``--root``, the
    sync also follows the session into the project it now runs in, and the root
    is that project.
    """
    sid = _resolve_id(session_id or os.environ.get('CLAUDE_CODE_SESSION_ID'))
    log = _log_path(sid)
    root_given = root is not None
    if root is None:
        root = _root_of(log) or toplevel(Path.cwd())
    if root is None:
        raise RefusedError('Not inside a git worktree; pass --root.')
    if turn is not None and not TURN_ID.fullmatch(turn):
        raise RefusedError(f'--turn {turn!r} is not a <turn>.<stamp> id.')
    given = turn is not None
    sync_error = None
    newest = _latest_turn(log) if log is not None else None
    appended = 0
    moved_from = None
    try:
        result = inputs.sync(sid, root, log, write=write_log, follow=not root_given)
        log, newest, appended = result.log, result.turn, result.appended
        moved_from = result.moved_from
    except RefusedError as err:
        sync_error = str(err)
    if not root_given:
        root = _root_of(log) or root
    if turn is not None and log is not None and newest is not None:
        logged = _INPUT.findall(log.read_text(encoding='utf-8'))
        if turn not in logged and turn != newest:
            raise RefusedError(
                f'--turn {turn} is not a turn in {log.name}; run "desig turn" '
                'for the current one.'
            )
    if turn is None:
        turn = newest
    return Session(
        sid,
        root,
        log,
        _title(log),
        turn,
        branch(root),
        sync_error,
        given,
        appended,
        moved_from,
    )


def _resolve_id(value: str | None) -> str:
    """A full session id from a full id or a unique prefix of a known one."""
    if not value:
        raise RefusedError(
            'No session id: pass --session, or run desig from a Claude Code '
            'session, which sets $CLAUDE_CODE_SESSION_ID.'
        )
    if _SESSION_ID.fullmatch(value):
        return value
    known = sorted(p.name for p in inputs.SESSIONS_DIR.glob(f'{value}*'))
    if len(known) == 1:
        return known[0]
    detail = f'it matches {", ".join(known)}' if known else 'it matches none'
    raise RefusedError(f'--session {value!r} is not a unique prefix: {detail}.')


def _log_path(session_id: str) -> Path | None:
    """The session's user-inputs log: the newest of the copies it may have.

    The candidates are the log ``~/.claude/sessions/<session-id>`` names, which
    the prompt hook and ``inputs`` keep current, and every ``*__<id>.md`` beside it
    or in the working directory's ``docs/user_inputs/``.  A /rename leaves the old
    log behind, frozen, and the sessions file may be stale where it could not be
    written, so the newest turn wins.  Copies tied on it whose entries are the same
    are the same log, and the one written last is taken; otherwise it refuses.
    """
    found: dict[Path, None] = {}
    dirs = []
    state = inputs.SESSIONS_DIR / session_id
    if state.is_file():
        recorded = Path(state.read_text().strip())
        if recorded.is_file():
            found[recorded] = None
            dirs.append(recorded.parent)
    top = toplevel(Path.cwd())
    if top is not None:
        dirs.append(top / 'docs' / 'user_inputs')
    for directory in dirs:
        for path in sorted(directory.glob(f'*__{session_id}.md')):
            found[path] = None
    if not found:
        return None
    turns = {path: _turn_number(_latest_turn(path)) for path in found}
    best = max(turns.values())
    tied = [path for path in found if turns[path] == best]
    if len({_entries(path) for path in tied}) > 1:
        names = ', '.join(str(p) for p in tied)
        raise RefusedError(f"Several logs could be this session's: {names}.")
    return max(tied, key=lambda path: path.stat().st_mtime_ns)


def _entries(log: Path) -> str:
    """A log's text without its header line, which a /rename rewrites."""
    text = log.read_text(encoding='utf-8')
    return text.split('\n', 1)[1] if '\n' in text else ''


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
