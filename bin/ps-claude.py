#!/usr/bin/env python3
"""List running Claude processes, and optionally restart one of them.

With no arguments this prints a table of every running ``claude`` process.
``--restart PID`` sends ``SIGTERM`` to that process, waits for it to exit, and
then replaces this process with ``claude --resume <session>`` in the target's
working directory, so the resumed session takes over the current terminal.
``--dry-run`` prints the equivalent shell command instead of acting.  Either way,
arguments the resume cannot reproduce are reported first, and ``--restart`` asks
before discarding them.
"""

import argparse
import os
import re
import shlex
import signal
import sys
import time
from pathlib import Path
from typing import NamedTuple

_UUID_RE = re.compile(r'^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$')

# Session labels that stand in for "unknown"; neither can be passed to --resume.
_UNRESUMABLE = frozenset({'-', '(resumed)'})

_EXIT_POLL_SECONDS = 0.05
_EXIT_TIMEOUT_SECONDS = 30.0

# The name as invoked rather than a hardcoded guess at it: the file is on PATH
# under its own name, extension included, so a hardcoded 'ps-claude' would
# tell the reader to type a command that does not exist.  When this module is
# imported by a sibling script, the name is that script's, which is right:
# it is the program the message is actually coming from.
_PROGRAM = Path(sys.argv[0]).name or 'ps-claude.py'


class Process(NamedTuple):
    """A running claude process."""

    pid: int
    cwd: str
    session: str
    extras: list[str]


def collapse_home(path: str) -> str:
    """Render a path with the user's home directory abbreviated to ``~``."""
    home = os.environ.get('HOME', '').rstrip('/')
    if not home:
        return path
    if path == home:
        return '~'
    if path.startswith(home + '/'):
        return '~' + path[len(home) :]
    return path


def parse_claude_args(args: list[str]) -> tuple[str, list[str]]:
    """Split a claude process's argv into its session label and everything else.

    The second return value is the arguments a resume would *not* reproduce:
    anything beyond the executable, the session flags, and their values.
    """
    session = ''
    resumed = False
    extras: list[str] = []
    i = 1  # argv[0] is the executable, never a flag.
    while i < len(args):
        arg = args[i]
        if not arg:
            i += 1
            continue  # /proc/<pid>/cmdline ends in a NUL, so the split trails ''.
        if arg == '--name':
            # A value beginning with '-' is a malformed --name, not a name.
            following = args[i + 1] if i + 1 < len(args) else ''
            if following and not following.startswith('-'):
                session = following
                i += 1
            else:
                extras.append(arg)
        elif arg in ('--resume', '-r'):
            resumed = True
            # --resume takes an optional value; -r never does.
            following = args[i + 1] if arg == '--resume' and i + 1 < len(args) else ''
            if following and not following.startswith('-'):
                if not _UUID_RE.match(following):
                    session = following
                i += 1
        else:
            extras.append(arg)
        i += 1
    if not session and resumed:
        session = '(resumed)'
    return session or '-', extras


def claude_processes() -> list[Process]:
    """Return every running claude process, sorted by pid."""
    found: list[Process] = []
    for entry in Path('/proc').iterdir():
        if not entry.name.isdigit():
            continue
        try:
            if (entry / 'comm').read_text().strip() != 'claude':
                continue
            cwd = os.readlink(entry / 'cwd')
            args = (entry / 'cmdline').read_bytes().decode().split('\0')
        except OSError:
            continue
        session, extras = parse_claude_args(args)
        found.append(Process(int(entry.name), cwd, session, extras))
    return sorted(found)


def print_table(processes: list[Process]) -> None:
    """Print the pid/directory/session table."""
    rows = [('PID', 'DIRECTORY', 'SESSION')]
    rows += [(str(p.pid), collapse_home(p.cwd), p.session) for p in processes]
    widths = [max(len(row[i]) for row in rows) for i in range(3)]
    for row in rows:
        print(
            '  '.join(
                cell.ljust(w) for cell, w in zip(row, widths, strict=True)
            ).rstrip()
        )


def resume_command(process: Process) -> list[str]:
    """Return the argv that resumes ``process``'s session."""
    return ['claude', '--resume', process.session]


def shell_command(process: Process) -> str:
    """Return the shell one-liner equivalent to ``--restart``."""
    return (
        f'kill -15 {process.pid}'
        f' && cd {shlex.quote(process.cwd)}'
        f' && {shlex.join(resume_command(process))}'
    )


def is_alive(pid: int) -> bool:
    """Report whether ``pid`` still exists and has not become a zombie.

    A zombie counts as gone: the process itself has exited, and only the entry
    its parent has yet to reap remains.
    """
    try:
        stat = (Path('/proc') / str(pid) / 'stat').read_text()
    except OSError:
        return False
    # The comm field is parenthesized and may itself contain spaces or ')',
    # so the state character is the first field after the final ')'.
    _, _, rest = stat.rpartition(') ')
    return bool(rest) and rest[0] != 'Z'


def wait_for_exit(pid: int, timeout: float) -> bool:
    """Poll until ``pid`` is gone; return False if it outlives ``timeout``."""
    deadline = time.monotonic() + timeout
    while is_alive(pid):
        if time.monotonic() >= deadline:
            return False
        time.sleep(_EXIT_POLL_SECONDS)
    return True


def ancestors(pid: int) -> list[int]:
    """Return the chain of parent pids above ``pid``, nearest first."""
    chain: list[int] = []
    current = pid
    while current > 1:
        try:
            fields = (Path('/proc') / str(current) / 'status').read_text()
        except OSError:
            break
        match = re.search(r'^PPid:\s*(\d+)$', fields, re.MULTILINE)
        if not match:
            break
        current = int(match.group(1))
        if current in chain:
            break  # Defensive: /proc should never give us a cycle.
        chain.append(current)
    return chain


def fail(message: str) -> int:
    """Report an error and return the exit status for it."""
    warn(message)
    return 1


def warn(message: str) -> None:
    """Report something on stderr under the program's name."""
    print(f'{_PROGRAM}: {message}', file=sys.stderr)


def confirm(question: str) -> bool:
    """Ask a y/N question on the controlling terminal; anything else is no.

    The terminal is used directly rather than stdin so that the prompt still
    works when this script's input or output is redirected.
    """
    try:
        # Two handles, not one 'r+': a tty is not seekable, so the buffered
        # read/write mode refuses to open it.
        with open('/dev/tty', 'w') as out, open('/dev/tty') as inp:
            print(f'{question} [y/N] ', end='', file=out, flush=True)
            answer = inp.readline()
    except OSError as exc:
        warn(f'cannot reach a terminal to ask ({exc}); assuming no')
        return False
    return answer.strip().lower() in ('y', 'yes')


def report_extras(process: Process) -> None:
    """Warn that the target's extra arguments will be dropped on resume."""
    warn(
        f'pid {process.pid} was launched with {len(process.extras)} argument(s) '
        f'that a resume will NOT carry over:'
    )
    warn(f'    {shlex.join(process.extras)}')
    warn(f'the resumed session would run: {shlex.join(resume_command(process))}')


def restart(pid: int, dry_run: bool) -> int:
    """Kill the claude at ``pid`` and take over this terminal with its session."""
    matches = [p for p in claude_processes() if p.pid == pid]
    if not matches:
        return fail(f'pid {pid} is not a running claude process')
    process = matches[0]
    if process.session in _UNRESUMABLE:
        return fail(
            f'pid {pid} has no session name to resume '
            f'(session shows as {process.session!r})'
        )
    if pid in ancestors(os.getpid()):
        return fail(f'pid {pid} is an ancestor of this process; refusing')

    if process.extras:
        report_extras(process)
        if not dry_run and not confirm('Restart anyway, losing those arguments?'):
            return fail('aborted; nothing was signalled')

    if dry_run:
        print(shell_command(process))
        return 0

    try:
        os.kill(pid, signal.SIGTERM)
    except OSError as exc:
        return fail(f'could not signal pid {pid}: {exc}')
    if not wait_for_exit(pid, _EXIT_TIMEOUT_SECONDS):
        return fail(
            f'pid {pid} was still running {_EXIT_TIMEOUT_SECONDS:g}s after SIGTERM; '
            f'not resuming'
        )

    # From here the old session is gone, so every failure hands the user the
    # command they would otherwise have lost.
    command = resume_command(process)
    try:
        os.chdir(process.cwd)
    except OSError as exc:
        fail(f'could not enter {process.cwd}: {exc}')
        return fail(
            f'run this yourself: cd {shlex.quote(process.cwd)} && {shlex.join(command)}'
        )
    try:
        os.execvp(command[0], command)
    except OSError as exc:
        fail(f'could not exec claude: {exc}')
        return fail(f'run this yourself: {shlex.join(command)}')
    raise AssertionError('unreachable: execvp returned without raising')


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    """Parse the command line."""
    parser = argparse.ArgumentParser(
        description=__doc__.splitlines()[0],
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument(
        '--restart',
        metavar='PID',
        type=int,
        help='SIGTERM this claude process, then resume its session here',
    )
    parser.add_argument(
        '-n',
        '--dry-run',
        action='store_true',
        help='with --restart, print the equivalent shell command instead',
    )
    args = parser.parse_args(argv)
    if args.dry_run and args.restart is None:
        parser.error('--dry-run requires --restart')
    return args


def main(argv: list[str] | None = None) -> int:
    """Entry point."""
    args = parse_args(argv)
    if args.restart is not None:
        return restart(args.restart, args.dry_run)
    print_table(claude_processes())
    return 0


if __name__ == '__main__':
    sys.exit(main())
