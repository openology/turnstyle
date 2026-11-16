#!/usr/bin/env python3
"""List Claude sessions that were recently active, oldest first.

This reads ``~/.claude`` rather than the process table, so it reports sessions
that have since exited -- which is exactly what ``ps-claude.py`` cannot show
once the machine has lost power.  The default window is the last 48 hours;
``--window`` takes ``90m``, ``2h``, ``3d``, ``1w``, or a bare number of hours,
and ``--all`` drops the window entirely.

A session's activity is the timestamp of the newest record in its transcript,
and the window filters on that alone.  A session whose process is still running
but which has been idle for longer than the window is therefore *not* listed;
``ps-claude.py`` is what lists running processes irrespective of their age.

A session can also be marked *completed*, which says the user is finished with
it and does not intend to resume it.  ``--complete`` records the mark and
``--uncomplete`` drops it again; either one with no session id means the
session this command is running inside, so ``claude-sessions.py --complete``
typed at a session's own prompt marks that session.  The mark is machine-local
state under the Claude directory, it never touches the transcript, and it is
reported in every output mode.  Completed sessions are omitted by default;
``--show-completed`` lists them alongside the rest, and ``--only-completed``
lists them alone.  ``--hide-completed`` names the default explicitly.
"""

import argparse
import importlib.util
import json
import os
import re
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
from types import ModuleType
from typing import Any, NamedTuple

# The name as invoked rather than a hardcoded guess at it: the file is on PATH
# under its own name, extension included, so a hardcoded 'claude-sessions'
# would tell the reader to type a command that does not exist.
_PROGRAM = Path(sys.argv[0]).name or 'claude-sessions.py'

_UUID_RE = re.compile(r'^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$')

# A bare number means hours, which is the unit the default window is stated in.
_WINDOW_RE = re.compile(r'^\s*(\d+(?:\.\d+)?)\s*([a-z]*)\s*$', re.IGNORECASE)
_WINDOW_UNITS = {
    '': 3600.0,
    's': 1.0,
    'sec': 1.0,
    'm': 60.0,
    'min': 60.0,
    'h': 3600.0,
    'hr': 3600.0,
    'd': 86400.0,
    'day': 86400.0,
    'w': 604800.0,
    'week': 604800.0,
}

# A slash command reaches the transcript as markup, and the harness echoes the
# command's own output back as a second user record that nobody typed.
_COMMAND_RE = re.compile(
    r'<command-name>\s*(?P<name>\S+?)\s*</command-name>.*?'
    r'(?:<command-args>\s*(?P<args>.*?)\s*</command-args>)?\s*$',
    re.DOTALL,
)
_ECHO_RE = re.compile(r'^<local-command-(?:stdout|stderr)>', re.DOTALL)

# The harness writes its own user record when a request is interrupted.
_MARKER_RE = re.compile(r'^\[Request interrupted\b[^]]*\]$')

# How wide a free-text table cell may grow before it is elided.
_CELL_LIMIT = 44

# proc(5): ppid is field 4 and starttime is field 22; fields 1 and 2 are
# consumed by the split on the comm field's closing parenthesis.
_PPID_INDEX = 1
_STARTTIME_INDEX = 19

# Completion marks are this script's own state, so they get a directory of
# their own rather than sharing ``sessions/``, which the harness writes to.
_STATUS_DIR = 'session-status'

# Tokens that name the session this command is running inside.
_SELF_TOKENS = frozenset({'.', 'self', 'current'})


def load_ps_claude() -> ModuleType:
    """Import the sibling ``ps-claude.py``, whose name is not an identifier."""
    path = Path(__file__).resolve().parent / 'ps-claude.py'
    spec = importlib.util.spec_from_file_location('ps_claude', path)
    if spec is None or spec.loader is None:
        raise ImportError(f'cannot load {path}')
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


collapse_home = load_ps_claude().collapse_home


class Running(NamedTuple):
    """A live claude process, as the registry under ``sessions/`` records it."""

    pid: int
    status: str


class Completion(NamedTuple):
    """A session the user has marked as finished with."""

    marked_at: datetime | None
    note: str


class Transcript(NamedTuple):
    """What one pass over a transcript file yields."""

    started: datetime | None
    last_active: datetime | None
    cwd: str
    branch: str
    version: str
    title: str
    turns: int
    first_prompt: str
    last_prompt: str


class Session(NamedTuple):
    """One session, as reported."""

    session_id: str
    transcript: Path
    started: datetime | None
    last_active: datetime
    cwd: str
    branch: str
    version: str
    title: str
    turns: int
    first_prompt: str
    last_prompt: str
    input_log: str
    running: Running | None
    completed: Completion | None


def warn(message: str) -> None:
    """Report something on stderr under the program's name."""
    print(f'{_PROGRAM}: {message}', file=sys.stderr)


def parse_window(text: str) -> timedelta:
    """Turn ``48h``, ``90m``, ``3d``, ``1w`` or a bare hour count into a span."""
    match = _WINDOW_RE.match(text)
    if not match:
        raise ValueError(f'not a duration: {text!r}')
    amount, unit = float(match.group(1)), match.group(2).lower()
    if unit not in _WINDOW_UNITS:
        raise ValueError(f'unknown duration unit {unit!r} in {text!r}')
    if amount <= 0:
        raise ValueError('a window must be positive; use --all for no window')
    return timedelta(seconds=amount * _WINDOW_UNITS[unit])


def parse_stamp(text: str) -> datetime | None:
    """Parse a transcript's ISO-8601 timestamp, which is always UTC."""
    try:
        moment = datetime.fromisoformat(text.replace('Z', '+00:00'))
    except ValueError:
        return None
    return moment if moment.tzinfo else moment.replace(tzinfo=timezone.utc)


def format_age(delta: timedelta) -> str:
    """Render an age compactly enough to sit in a table column."""
    seconds = max(int(delta.total_seconds()), 0)
    minutes, hours = seconds // 60 % 60, seconds // 3600
    if hours >= 24:
        return f'{hours // 24}d{hours % 24:02d}h'
    if hours:
        return f'{hours}h{minutes:02d}m'
    return f'{minutes}m'


def process_fields(pid: int) -> list[str] | None:
    """Return ``pid``'s /proc stat fields from the state field on, or None."""
    try:
        stat = (Path('/proc') / str(pid) / 'stat').read_text()
    except OSError:
        return None
    # The comm field is parenthesized and may contain spaces or ')', so the
    # remaining fields are whatever follows the final ')'.
    _, _, rest = stat.rpartition(') ')
    return rest.split()


def process_start_ticks(pid: int) -> str | None:
    """Return ``pid``'s start time in clock ticks, or None if it is gone."""
    fields = process_fields(pid)
    if fields is None:
        return None
    return fields[_STARTTIME_INDEX] if len(fields) > _STARTTIME_INDEX else None


def running_sessions(root: Path) -> dict[str, Running]:
    """Map session id to live process, from the ``sessions/<pid>.json`` files."""
    found: dict[str, Running] = {}
    for entry in sorted((root / 'sessions').glob('*.json')):
        try:
            record = json.loads(entry.read_text())
        except (OSError, ValueError):
            continue
        if not isinstance(record, dict):
            continue
        pid, session_id = record.get('pid'), record.get('sessionId')
        if not isinstance(pid, int) or not isinstance(session_id, str):
            continue
        # A process that died without cleaning up leaves its file behind, and
        # pids are reused, so the recorded start time is what proves identity.
        expected, actual = record.get('procStart'), process_start_ticks(pid)
        if actual is None or (expected is not None and str(expected) != actual):
            continue
        found[session_id] = Running(pid, str(record.get('status') or '-'))
    return found


def typed_text(message: Any) -> str:
    """Return the text a user actually typed, ignoring tool results."""
    if not isinstance(message, dict):
        return ''
    content = message.get('content')
    if isinstance(content, str):
        return content
    if not isinstance(content, list):
        return ''
    parts = [
        block.get('text', '')
        for block in content
        if isinstance(block, dict) and block.get('type') == 'text'
    ]
    return '\n'.join(part for part in parts if part)


def normalize_prompt(text: str) -> str:
    """Render what the user typed, or '' for a record they did not type.

    A slash command arrives wrapped in markup, the output it prints comes back
    as a user record of its own, and an interruption leaves a bracketed marker
    behind; of the three only the first is something the user typed.
    """
    text = text.strip()
    if not text or _ECHO_RE.match(text) or _MARKER_RE.match(text):
        return ''
    match = _COMMAND_RE.match(text)
    if not match:
        return text
    args = match.group('args') or ''
    return f'{match.group("name")} {args}'.strip()


def scan_transcript(path: Path) -> Transcript:
    """Read one transcript, gathering everything this script reports on it."""
    started = last_active = None
    cwd = branch = version = ''
    custom_title = agent_name = ''
    # Rewinding or branching replays a prompt record, so the prompt ids are
    # what say how many prompts there were.  A record without one counts once.
    prompt_ids: set[str] = set()
    turns = 0
    first_prompt = last_prompt = registered_prompt = ''
    with path.open(encoding='utf-8', errors='replace') as handle:
        for line in handle:
            if not line.strip():
                continue
            try:
                record = json.loads(line)
            except ValueError:
                continue  # A crash can leave a half-written final line.
            if not isinstance(record, dict):
                continue
            kind = record.get('type')
            # These three carry no timestamp and no context of their own.
            if kind == 'custom-title':
                custom_title = record.get('customTitle') or custom_title
                continue
            if kind == 'agent-name':
                agent_name = record.get('agentName') or agent_name
                continue
            if kind == 'last-prompt':
                registered_prompt = record.get('lastPrompt') or registered_prompt
                continue
            stamp = record.get('timestamp')
            moment = parse_stamp(stamp) if isinstance(stamp, str) else None
            if moment:
                if started is None or moment < started:
                    started = moment
                if last_active is None or moment > last_active:
                    last_active = moment
            # Last writer wins: a session can move directory or branch.
            cwd = record.get('cwd') or cwd
            branch = record.get('gitBranch') or branch
            version = record.get('version') or version
            if kind != 'user' or record.get('isSidechain') or record.get('isMeta'):
                continue
            text = normalize_prompt(typed_text(record.get('message')))
            if not text:
                continue
            prompt_id = record.get('promptId')
            if not isinstance(prompt_id, str):
                turns += 1
            elif prompt_id not in prompt_ids:
                prompt_ids.add(prompt_id)
                turns += 1
            first_prompt = first_prompt or text
            last_prompt = text
    return Transcript(
        started=started,
        last_active=last_active,
        cwd=cwd,
        branch=branch,
        version=version,
        title=custom_title or agent_name,
        turns=turns,
        first_prompt=first_prompt,
        # The registry's copy is the prompt as typed; the transcript's has any
        # harness wrapping around it.
        last_prompt=registered_prompt or last_prompt,
    )


def read_input_log(root: Path, session_id: str) -> str:
    """Return the paired ``docs/user_inputs/`` log, which a hook records here."""
    try:
        return (root / 'sessions' / session_id).read_text().strip()
    except OSError:
        return ''


def read_completions(root: Path) -> dict[str, Completion]:
    """Map session id to its completion mark, from ``session-status/``."""
    found: dict[str, Completion] = {}
    for entry in sorted((root / _STATUS_DIR).glob('*.json')):
        if not _UUID_RE.match(entry.stem):
            continue
        try:
            record = json.loads(entry.read_text())
        except (OSError, ValueError):
            warn(f'ignoring unreadable completion mark {entry}')
            continue
        # A mark that says ``false`` is how a session is un-completed without
        # the file being removed; treat it exactly as an absent file.
        if not isinstance(record, dict) or not record.get('completed'):
            continue
        stamp = record.get('completed_at')
        found[entry.stem] = Completion(
            marked_at=parse_stamp(stamp) if isinstance(stamp, str) else None,
            note=str(record.get('note') or ''),
        )
    return found


def mark_completed(root: Path, session_id: str, note: str, now: datetime) -> None:
    """Record ``session_id`` as completed, replacing any mark it already has."""
    directory = root / _STATUS_DIR
    directory.mkdir(parents=True, exist_ok=True)
    record = {
        'session_id': session_id,
        'completed': True,
        'completed_at': now.isoformat(),
        'note': note,
    }
    # Another session may be reading this directory at any moment, so the file
    # is written whole and renamed over the old one rather than truncated.
    scratch = directory / f'.{session_id}.{os.getpid()}.tmp'
    scratch.write_text(json.dumps(record, indent=2) + '\n')
    scratch.replace(directory / f'{session_id}.json')


def clear_completed(root: Path, session_id: str) -> bool:
    """Drop ``session_id``'s completion mark; False if it had none."""
    try:
        (root / _STATUS_DIR / f'{session_id}.json').unlink()
    except FileNotFoundError:
        return False
    except OSError as exc:
        # Distinguished from the absent file above: nothing was cleared either
        # way, but an unwritable directory is a fault rather than a no-op.
        warn(f'cannot clear the mark for {session_id}: {exc}')
        return False
    return True


def known_session_ids(root: Path) -> set[str]:
    """Every session id with a transcript here, irrespective of any window."""
    return {
        path.stem
        for project in (root / 'projects').glob('*')
        if project.is_dir()
        for path in project.glob('*.jsonl')
        if _UUID_RE.match(path.stem)
    }


def current_session_id(root: Path) -> str | None:
    """Return the session whose claude process is an ancestor of this one.

    ``claude-sessions.py --complete`` typed at a session's prompt has no id to
    hand, and the registry under ``sessions/`` names a session per live pid, so
    walking up the parent chain says which session this command runs inside.
    """
    by_pid = {run.pid: session for session, run in running_sessions(root).items()}
    pid, seen = os.getpid(), set()
    while pid > 1 and pid not in seen:
        seen.add(pid)
        if pid in by_pid:
            return by_pid[pid]
        fields = process_fields(pid)
        if fields is None or len(fields) <= _PPID_INDEX:
            return None
        try:
            pid = int(fields[_PPID_INDEX])
        except ValueError:
            return None
    return None


def resolve_session(token: str, known: set[str], root: Path) -> str | None:
    """Turn a session id, a unique prefix of one, or ``.`` into a session id."""
    if token.lower() in _SELF_TOKENS:
        found = current_session_id(root)
        if found is None:
            warn('cannot tell which session this is running inside')
        return found
    token = token.lower()
    if _UUID_RE.match(token):
        # A full id is taken at face value: the transcript may simply live
        # under a different --root, and refusing would be the wrong guess.
        if token not in known:
            warn(f'no transcript under {root} for {token}; marking it anyway')
        return token
    matches = sorted(session for session in known if session.startswith(token))
    if not matches:
        warn(f'no session id starts with {token!r}')
        return None
    if len(matches) > 1:
        listed = ', '.join(matches[:3]) + ('...' if len(matches) > 3 else '')
        warn(f'{token!r} matches {len(matches)} sessions: {listed}')
        return None
    return matches[0]


def mark_targets(given: list[str] | None) -> list[str]:
    """Read a ``--complete``/``--uncomplete`` value into the ids it names.

    ``None`` is the flag being absent, and an empty list is the flag given with
    no id -- which means the session this command is running inside.
    """
    if given is None:
        return []
    return given or ['.']


def apply_marks(root: Path, args: argparse.Namespace, now: datetime) -> int:
    """Act on ``--complete`` and ``--uncomplete``; return a failure count."""
    if args.complete is None and args.uncomplete is None:
        return 0
    known = known_session_ids(root)
    failures = 0
    for token in mark_targets(args.complete):
        session_id = resolve_session(token, known, root)
        if session_id is None:
            failures += 1
            continue
        mark_completed(root, session_id, args.note, now)
        warn(f'marked {session_id} completed')
    for token in mark_targets(args.uncomplete):
        session_id = resolve_session(token, known, root)
        if session_id is None:
            failures += 1
            continue
        if clear_completed(root, session_id):
            warn(f'{session_id} is no longer marked completed')
        else:
            warn(f'{session_id} was not marked completed')
    return failures


def collect_sessions(root: Path, since: datetime | None) -> list[Session]:
    """Return every session active since ``since``, oldest first."""
    live = running_sessions(root)
    completions = read_completions(root)
    sessions: list[Session] = []
    projects = root / 'projects'
    for project in sorted(p for p in projects.glob('*') if p.is_dir()):
        for path in sorted(project.glob('*.jsonl')):
            if not _UUID_RE.match(path.stem):
                continue
            try:
                mtime = datetime.fromtimestamp(path.stat().st_mtime, timezone.utc)
            except OSError:
                continue
            # Records are appended as they happen, so a file's mtime is never
            # earlier than its newest record: an old mtime rules the file out
            # without reading it.  The reverse does not hold, since the harness
            # also appends untimestamped metadata long afterwards.
            if since is not None and mtime < since:
                continue
            scanned = scan_transcript(path)
            last_active = scanned.last_active or mtime
            if since is not None and last_active < since:
                continue
            sessions.append(
                Session(
                    session_id=path.stem,
                    transcript=path,
                    started=scanned.started,
                    last_active=last_active,
                    # Without a cwd on any record, the project directory's name
                    # is the only clue, and it is not reversible: '/' and '-'
                    # both became '-'.  Show it as-is rather than guess.
                    cwd=scanned.cwd or project.name,
                    branch=scanned.branch,
                    version=scanned.version,
                    title=scanned.title,
                    turns=scanned.turns,
                    first_prompt=scanned.first_prompt,
                    last_prompt=scanned.last_prompt,
                    input_log=read_input_log(root, path.stem),
                    running=live.get(path.stem),
                    completed=completions.get(path.stem),
                )
            )
    return sorted(sessions, key=lambda s: s.last_active)


def print_table(sessions: list[Session], now: datetime) -> None:
    """Print one line per session, newest last."""
    headings = (
        'LAST ACTIVE',
        'AGE',
        'TURNS',
        'PID',
        'DONE',
        'DIRECTORY',
        'SESSION',
        'ID',
    )
    right = {1, 2, 3}
    rows = [headings]
    for session in sessions:
        rows.append(
            (
                session.last_active.astimezone().strftime('%Y-%m-%d %H:%M'),
                format_age(now - session.last_active),
                str(session.turns),
                str(session.running.pid) if session.running else '-',
                'yes' if session.completed else '-',
                # One long path or title would otherwise pad its whole column;
                # --long and --json carry the untruncated values.
                one_line(collapse_home(session.cwd), _CELL_LIMIT),
                one_line(session.title, _CELL_LIMIT),
                session.session_id,
            )
        )
    widths = [max(len(row[i]) for row in rows) for i in range(len(headings))]
    for row in rows:
        cells = [
            cell.rjust(width) if i in right else cell.ljust(width)
            for i, (cell, width) in enumerate(zip(row, widths, strict=True))
        ]
        print('  '.join(cells).rstrip())


def print_long(sessions: list[Session], now: datetime) -> None:
    """Print a block per session, with everything the scan found."""
    for index, session in enumerate(sessions):
        if index:
            print()
        print(session.session_id)
        started = (
            session.started.astimezone().strftime('%Y-%m-%d %H:%M')
            if session.started
            else '?'
        )
        last = session.last_active.astimezone().strftime('%Y-%m-%d %H:%M')
        fields = [
            ('title', session.title or '-'),
            ('directory', collapse_home(session.cwd)),
            ('branch', session.branch or '-'),
            (
                'active',
                f'{started} -> {last} ({format_age(now - session.last_active)} ago)',
            ),
            ('turns', str(session.turns)),
            (
                'running',
                f'pid {session.running.pid} ({session.running.status})'
                if session.running
                else 'no',
            ),
            ('completed', describe_completion(session.completed)),
            ('version', session.version or '-'),
            (
                'input log',
                collapse_home(session.input_log) if session.input_log else '-',
            ),
            ('transcript', collapse_home(str(session.transcript))),
            ('first', one_line(session.first_prompt)),
            ('last', one_line(session.last_prompt)),
            ('resume', f'claude --resume {session.session_id}'),
        ]
        width = max(len(name) for name, _ in fields)
        for name, value in fields:
            print(f'  {name.ljust(width)}  {value}')


def describe_completion(mark: Completion | None) -> str:
    """Render a completion mark for the detailed listing."""
    if mark is None:
        return 'no'
    when = (
        mark.marked_at.astimezone().strftime('%Y-%m-%d %H:%M')
        if mark.marked_at
        else '?'
    )
    return f'yes ({when})' + (f' -- {one_line(mark.note)}' if mark.note else '')


def one_line(text: str, limit: int = 100) -> str:
    """Squash a prompt onto one line so it cannot break the layout."""
    if not text:
        return '-'
    squashed = ' '.join(text.split())
    return squashed if len(squashed) <= limit else squashed[: limit - 1] + '…'


def as_json(sessions: list[Session], now: datetime) -> str:
    """Render the sessions as JSON, for capture or further processing."""
    return json.dumps(
        [
            {
                'id': session.session_id,
                'title': session.title,
                'cwd': session.cwd,
                'branch': session.branch,
                'version': session.version,
                'started': session.started.isoformat() if session.started else None,
                'last_active': session.last_active.isoformat(),
                'age_seconds': int((now - session.last_active).total_seconds()),
                'turns': session.turns,
                'pid': session.running.pid if session.running else None,
                'status': session.running.status if session.running else None,
                'completed': session.completed is not None,
                'completed_at': (
                    session.completed.marked_at.isoformat()
                    if session.completed and session.completed.marked_at
                    else None
                ),
                'completed_note': (
                    session.completed.note or None if session.completed else None
                ),
                'input_log': session.input_log or None,
                'transcript': str(session.transcript),
                'first_prompt': session.first_prompt,
                'last_prompt': session.last_prompt,
            }
            for session in sessions
        ],
        indent=2,
    )


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    """Parse the command line."""
    parser = argparse.ArgumentParser(
        description=__doc__.split('\n\n')[0],
        epilog=(
            'Durations accept a unit -- 90m, 2h, 3d, 1w -- and default to hours '
            'when bare, so "-w 6" means six hours.'
        ),
    )
    parser.add_argument(
        '-w',
        '--window',
        metavar='DURATION',
        default='48h',
        help='list sessions active within this long ago (default: 48h)',
    )
    parser.add_argument(
        '-a',
        '--all',
        action='store_true',
        help='ignore the window and list every session on this machine',
    )
    parser.add_argument(
        '-l',
        '--long',
        action='store_true',
        help='print a detailed block per session instead of a table',
    )
    parser.add_argument(
        '--json',
        action='store_true',
        help='print the sessions as JSON',
    )
    parser.add_argument(
        '--complete',
        metavar='ID',
        nargs='*',
        default=None,
        help=(
            'mark these sessions completed, by id or unique id prefix; with no '
            'ID, the session this command is running inside'
        ),
    )
    parser.add_argument(
        '--uncomplete',
        metavar='ID',
        nargs='*',
        default=None,
        help='drop the completion mark from these sessions, as --complete names them',
    )
    parser.add_argument(
        '--note',
        metavar='TEXT',
        default='',
        help='store this note alongside the marks --complete records',
    )
    completion = parser.add_mutually_exclusive_group()
    completion.add_argument(
        '--show-completed',
        action='store_true',
        help='also list sessions that are marked completed',
    )
    completion.add_argument(
        '--hide-completed',
        action='store_true',
        help='omit sessions that are marked completed (the default)',
    )
    completion.add_argument(
        '--only-completed',
        action='store_true',
        help='list only sessions that are marked completed',
    )
    parser.add_argument(
        '--root',
        metavar='DIR',
        type=Path,
        default=Path(os.environ.get('CLAUDE_CONFIG_DIR') or Path.home() / '.claude'),
        help='the Claude state directory to read (default: ~/.claude)',
    )
    args = parser.parse_args(argv)
    if args.long and args.json:
        parser.error('--long and --json are alternatives')
    if args.note and args.complete is None:
        parser.error('--note only means anything with --complete')
    overlap = set(mark_targets(args.complete)) & set(mark_targets(args.uncomplete))
    if overlap:
        parser.error(
            '--complete and --uncomplete name the same session: '
            + ', '.join(sorted(overlap))
        )
    return args


def main(argv: list[str] | None = None) -> int:
    """Entry point."""
    args = parse_args(argv)
    now = datetime.now(timezone.utc)
    since = None
    if not args.all:
        try:
            since = now - parse_window(args.window)
        except ValueError as exc:
            warn(str(exc))
            return 2
    if not (args.root / 'projects').is_dir():
        warn(f'no transcripts under {args.root}')
        return 1

    # Marking happens before the listing, so the listing shows its effect.
    failures = apply_marks(args.root, args, now)

    sessions = collect_sessions(args.root, since)
    if args.only_completed:
        sessions = [s for s in sessions if s.completed is not None]
    elif not args.show_completed:
        sessions = [s for s in sessions if s.completed is None]
    if args.json:
        print(as_json(sessions, now))
        return 1 if failures else 0
    if not sessions:
        warn(f'no sessions active in the last {args.window}')
        return 1 if failures else 0
    if args.long:
        print_long(sessions, now)
    else:
        print_table(sessions, now)
    return 1 if failures else 0


if __name__ == '__main__':
    sys.exit(main())
