"""Keeps the session's user-inputs log: desig is its only writer.

Claude Code's own transcript (``~/.claude/projects/*/<session-id>.jsonl``)
holds every user-side entry with its submission time, so ``sync`` copies the
entries the log lacks into ``docs/user_inputs/<date>__<title>__<session-id>.md``,
numbering them, and ``session.py`` reads the turns from it.  No prompt hook
writes the log or numbers turns, so the log and the turn ids cannot disagree.

What counts as a turn: every user-side transcript entry except tool results,
harness-injected context (``isMeta``), compaction summaries and subagent traffic.
Entries sharing a ``promptId`` form one turn -- its body is their text in order and
its stamp is the first one's submission time -- so a ``!`` command and its output are
one turn.  Turn numbers are max-plus-one over the log, which is append-only, so a
rewind (whose abandoned entries stay in the transcript) never lowers one.  An entry
is new when its stamp is later than the log's last stamp.

Design, interpretation rules and maintenance rules: docs/tool-spec-for-desig.md.
Read it before changing this file, and change it in the same commit.
"""

from __future__ import annotations

import contextlib
import dataclasses
import fcntl
import json
import re
from collections.abc import Iterator
from datetime import datetime
from pathlib import Path
from typing import Any

from . import DecisionNeededError, RefusedError
from .gitutil import toplevel

PROJECTS_DIR = Path.home() / '.claude' / 'projects'
SESSIONS_DIR = Path.home() / '.claude' / 'sessions'
STAMP_FORMAT = '%Y%m%dT%H%M%S'
_ENTRY = re.compile(r'^## Input (\d+)\.(\d{8}T\d{6})', re.MULTILINE)


@dataclasses.dataclass(frozen=True)
class Entry:
    """One turn to append to the log."""

    number: int
    stamp: str
    body: str
    note: str = ''

    @property
    def turn(self) -> str:
        return f'{self.number}.{self.stamp}'


@dataclasses.dataclass(frozen=True)
class SyncResult:
    """What ``sync`` found: the log, its newest turn, and how many it added."""

    log: Path | None
    turn: str | None
    appended: int
    moved_from: Path | None = None
    """The log this call copied into the session's current project, if any."""


def find_transcript(session_id: str) -> Path:
    """The one transcript file of this session, or a refusal naming the cause."""
    found = sorted(PROJECTS_DIR.glob(f'*/{session_id}.jsonl'))
    if len(found) != 1:
        where = ', '.join(str(p) for p in found) or 'none found'
        raise RefusedError(
            f'Cannot read the user inputs: expected one transcript '
            f'{PROJECTS_DIR}/*/{session_id}.jsonl, got {where}.  Pass --turn, or '
            'record the prompt with "desig input --text -".'
        )
    return found[0]


def local_stamp(timestamp: str) -> str:
    """A transcript UTC timestamp as the local ``YYYYMMDDTHHMMSS`` stamp."""
    when = datetime.fromisoformat(timestamp.replace('Z', '+00:00'))
    return when.astimezone().strftime(STAMP_FORMAT)


def _text(content: Any) -> str | None:
    """The text of a user entry, or None for a tool result or empty entry."""
    if isinstance(content, str):
        return content
    if not isinstance(content, list):
        return None
    parts = []
    for block in content:
        if not isinstance(block, dict) or block.get('type') == 'tool_result':
            return None
        if block.get('type') == 'text':
            parts.append(block.get('text', ''))
        elif block.get('type') == 'image':
            parts.append('[image]')
    return '\n'.join(parts) if parts else None


@dataclasses.dataclass(frozen=True)
class Transcript:
    """What a transcript says: its user turns, latest title and working directory."""

    turns: list[tuple[str, str]]
    title: str | None
    cwd: Path | None


def read_transcript(path: Path) -> Transcript:
    """The user turns as (stamp, body) in file order, the latest title and cwd.

    Raises RefusedError when the file holds no parsable line at all, so that a
    change of format in Claude Code is a refusal rather than an empty log.
    """
    groups: dict[str, list[str]] = {}
    stamps: dict[str, str] = {}
    title = None
    cwd = None
    parsed = 0
    for line in path.read_text(encoding='utf-8').splitlines():
        try:
            entry = json.loads(line)
        except json.JSONDecodeError:
            continue
        if not isinstance(entry, dict):
            continue
        parsed += 1
        if entry.get('type') == 'custom-title' and entry.get('customTitle'):
            title = entry['customTitle']
        if entry.get('type') != 'user' or not entry.get('timestamp'):
            continue
        if isinstance(entry.get('cwd'), str) and not entry.get('isSidechain'):
            cwd = Path(entry['cwd'])
        if (
            entry.get('isMeta')
            or entry.get('isSidechain')
            or entry.get('isCompactSummary')
        ):
            continue
        text = _text(entry.get('message', {}).get('content'))
        if text is None:
            continue
        key = entry.get('promptId') or entry.get('uuid') or entry['timestamp']
        if key not in groups:
            groups[key] = []
            stamps[key] = local_stamp(entry['timestamp'])
        groups[key].append(text)
    if not parsed:
        raise RefusedError(f'{path} has no parsable transcript lines.')
    turns = [(stamps[k], '\n'.join(groups[k])) for k in groups]
    return Transcript(turns, title, cwd)


def pending(log_text: str, turns: list[tuple[str, str]]) -> list[Entry]:
    """The transcript turns the log lacks, numbered max-plus-one."""
    found = _ENTRY.findall(log_text)
    number = max((int(n) for n, _ in found), default=0)
    last = max((s for _, s in found), default='')
    entries = []
    for stamp, body in turns:
        if stamp > last:
            number += 1
            entries.append(Entry(number, stamp, body))
            last = stamp
    return entries


def latest_turn(log_text: str) -> str | None:
    """The newest ``<number>.<stamp>`` heading of a log, or None."""
    found = _ENTRY.findall(log_text)
    return f'{found[-1][0]}.{found[-1][1]}' if found else None


def slug(title: str) -> str:
    """A title as the filename part the hook used."""
    text = re.sub(r'\s+', '-', title.strip())
    return re.sub(r'[^a-zA-Z0-9_.()-]', '@', text)


def header_line(title: str, session_id: str, created: str) -> str:
    return '# ' + json.dumps(
        {'title': title, 'session_id': session_id, 'created': created}
    )


def _header(text: str) -> dict[str, Any] | None:
    first = text.split('\n', 1)[0]
    if not first.startswith('# '):
        return None
    try:
        header = json.loads(first[2:])
    except json.JSONDecodeError:
        return None
    return header if isinstance(header, dict) else None


@contextlib.contextmanager
def _locked(log: Path) -> Iterator[None]:
    """Serializes writers of one log with ``.<log name>.lock`` beside it."""
    log.parent.mkdir(parents=True, exist_ok=True)
    with open(log.with_name(f'.{log.name}.lock'), 'w') as fh:
        fcntl.flock(fh, fcntl.LOCK_EX)
        yield


def append(
    session_id: str,
    root: Path,
    log: Path | None,
    entries_for: Any,
    title: str | None,
    write: bool = True,
) -> SyncResult:
    """Adds the entries ``entries_for(log_text)`` returns to the log.

    Creates the log (with its JSON header line) when it does not exist and, when a
    ``title`` is given and differs from the log's, first renames it to match,
    keeping its date prefix, and adds the entries to the renamed log.  ``title``
    None neither renames nor names a new log.  With ``write`` false nothing is
    touched and the result says what would be added.
    """
    created_title = title or f'session {session_id[:8]}'
    if log is None:
        stem = f'{datetime.now():%Y-%m-%d}__{slug(created_title)}__{session_id}.md'
        log = root / 'docs' / 'user_inputs' / stem
    with _locked(log) if write else contextlib.nullcontext():
        text = log.read_text(encoding='utf-8') if log.exists() else ''
        header = _header(text)
        renamed = None
        if write and header and title and title != header.get('title'):
            renamed = _rename(log, text, header, title, session_id)
    if renamed is not None:
        # New entries go to the renamed log, under its title, as the hook does.
        return append(session_id, root, renamed, entries_for, title, write)
    with _locked(log) if write else contextlib.nullcontext():
        text = log.read_text(encoding='utf-8') if log.exists() else ''
        entries = entries_for(text)
        header = _header(text)
        new_title = header.get('title') if header else created_title
        if write and (entries or not log.exists()):
            if not text:
                created = (
                    datetime.strptime(entries[0].stamp, STAMP_FORMAT).isoformat()
                    if entries
                    else datetime.now().isoformat(timespec='seconds')
                )
                text = header_line(created_title, session_id, created) + '\n'
                new_title = created_title
            for entry in entries:
                suffix = f' ({entry.note})' if entry.note else ''
                text += f'\n## Input {entry.turn} ({new_title}){suffix}\n{entry.body}\n'
            log.parent.mkdir(parents=True, exist_ok=True)
            log.write_text(text, encoding='utf-8')
    turn = entries[-1].turn if entries else latest_turn(text)
    return SyncResult(log if log.exists() else None, turn, len(entries))


def _rename(
    log: Path, text: str, header: dict[str, Any], title: str, session_id: str
) -> Path:
    """Follows a /rename: new title in the header and filename, same date.

    The old log is left where it is, frozen, as the prompt hook leaves it, so a
    copy already committed is not disturbed.  ``~/.claude/sessions/<id>`` is
    pointed at the new log where it can be written; where it cannot, as in a
    sandbox, ``session`` still finds the new log, whose turns are the newest.
    """
    date = log.name.split('__', 1)[0]
    target = log.with_name(f'{date}__{slug(title)}__{session_id}.md')
    header = {**header, 'title': title}
    body = text.split('\n', 1)[1] if '\n' in text else ''
    new_text = '# ' + json.dumps(header) + '\n' + body
    target.write_text(new_text, encoding='utf-8')
    remember(session_id, target)
    return target


def remember(session_id: str, log: Path) -> None:
    """Points ``~/.claude/sessions/<id>`` at the log, where it can be written."""
    with contextlib.suppress(OSError):
        SESSIONS_DIR.mkdir(parents=True, exist_ok=True)
        (SESSIONS_DIR / session_id).write_text(str(log))


def sync(
    session_id: str,
    root: Path,
    log: Path | None,
    write: bool = True,
    follow: bool = True,
) -> SyncResult:
    """Brings the log up to date with the transcript.

    With ``follow`` (and ``write``) the log first follows the session into the
    project it now runs in (``follow_project``).
    """
    found = read_transcript(find_transcript(session_id))
    moved_from = None
    if write and follow and log is not None and found.cwd is not None:
        followed = follow_project(session_id, log, found.cwd)
        if followed != log:
            moved_from, log = log, followed
    result = append(
        session_id,
        root,
        log,
        lambda text: pending(text, found.turns),
        found.title,
        write,
    )
    return dataclasses.replace(result, moved_from=moved_from)


def follow_project(session_id: str, log: Path, cwd: Path) -> Path:
    """The log in the project the session now runs in, copied there if needed.

    A session resumed in another worktree or repository keeps its id, so its
    log would otherwise stay in the project it left.  The project is the git
    root of the session's working directory as the transcript records it, not
    desig's own, so a ``cd`` does not move anything.  The log is copied under
    the same name and the old copy is left where it is, frozen.  A copy already
    there is kept if it is this session's and at least as far along; one that
    belongs to another session raises DecisionNeededError.
    """
    top = toplevel(cwd) if cwd.is_dir() else None
    if top is None:
        return log
    target = top / 'docs' / 'user_inputs' / log.name
    if target.resolve() == log.resolve():
        return log
    text = log.read_text(encoding='utf-8')
    with _locked(target):
        if target.exists():
            existing = target.read_text(encoding='utf-8')
            header = _header(existing)
            if not header or header.get('session_id') != session_id:
                raise DecisionNeededError(
                    f'The session now runs in {top}, but {target} exists and is '
                    "not this session's log.  Ask the user which to move."
                )
            if _number(existing) < _number(text):
                target.write_text(text, encoding='utf-8')
        else:
            target.write_text(text, encoding='utf-8')
    remember(session_id, target)
    return target


def _number(log_text: str) -> int:
    """The highest turn number in a log's text, or -1."""
    return max((int(n) for n, _ in _ENTRY.findall(log_text)), default=-1)


def record_text(
    session_id: str, root: Path, log: Path | None, prompt: str
) -> SyncResult:
    """Appends a prompt the agent transcribed, for when no transcript is readable."""
    stamp = datetime.now().strftime(STAMP_FORMAT)

    def entries_for(text: str) -> list[Entry]:
        found = _ENTRY.findall(text)
        number = max((int(n) for n, _ in found), default=0) + 1
        return [Entry(number, stamp, prompt, 'agent-transcribed')]

    return append(session_id, root, log, entries_for, None)
