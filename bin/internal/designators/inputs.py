"""Records the session's user inputs whether or not a UserPromptSubmit hook runs.

Claude hooks are not available on every machine, and where they are not, nothing
injects ``System Info: Turn`` or writes the user-inputs log.  Claude Code's own
transcript (``~/.claude/projects/*/<session-id>.jsonl``) already holds every
user-side entry with its submission time, so ``sync`` copies the entries the log
lacks into ``docs/user_inputs/<date>__<title>__<session-id>.md`` in the format the
prompt hook (rc/claude-hooks/log_user_input.py) writes where it runs, and
``session.py`` reads the newest turn from it unchanged.

What counts as a turn: every user-side transcript entry except tool results,
harness-injected context (``isMeta``), compaction summaries and subagent traffic.
Entries sharing a ``promptId`` form one turn -- its body is their text in order and
its stamp is the first one's submission time -- so a ``!`` command and its output are
one turn.  Turn numbers are max-plus-one over the log, which is append-only, so a
rewind (whose abandoned entries stay in the transcript) never lowers one.  An entry
is new when its stamp is later than the log's last stamp; that is also what keeps a
log written by the hook from being re-appended.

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

from . import RefusedError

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


def read_transcript(path: Path) -> tuple[list[tuple[str, str]], str | None]:
    """The user turns as (stamp, body) in file order, and the latest title.

    Raises RefusedError when the file holds no parsable line at all, so that a
    change of format in Claude Code is a refusal rather than an empty log.
    """
    groups: dict[str, list[str]] = {}
    stamps: dict[str, str] = {}
    title = None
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
    return [(stamps[k], '\n'.join(groups[k])) for k in groups], title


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
    with contextlib.suppress(OSError):
        (SESSIONS_DIR / session_id).write_text(str(target))
    return target


def sync(
    session_id: str, root: Path, log: Path | None, write: bool = True
) -> SyncResult:
    """Brings the log up to date with the transcript."""
    turns, title = read_transcript(find_transcript(session_id))
    return append(
        session_id, root, log, lambda text: pending(text, turns), title, write
    )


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
