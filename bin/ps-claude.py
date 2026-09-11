#!/usr/bin/env python3
"""List running Claude processes with their working directory and session name."""

import os
import re
import sys
from pathlib import Path

_UUID_RE = re.compile(r'^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$')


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


def session_name(args: list[str]) -> str:
    """Derive the session label from a claude process's argv."""
    session = ''
    resumed = False
    i = 0
    while i < len(args):
        arg = args[i]
        if arg == '--name':
            i += 1
            session = args[i] if i < len(args) else ''
        elif arg == '--resume':
            resumed = True
            i += 1
            following = args[i] if i < len(args) else ''
            if following and not _UUID_RE.match(following):
                session = following
        elif arg == '-r':
            resumed = True
        i += 1
    if not session and resumed:
        session = '(resumed)'
    return session or '-'


def claude_processes() -> list[tuple[int, str, str]]:
    """Return (pid, working directory, session name) for each running claude."""
    found: list[tuple[int, str, str]] = []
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
        found.append((int(entry.name), collapse_home(cwd), session_name(args)))
    return sorted(found)


def main() -> int:
    rows = [('PID', 'DIRECTORY', 'SESSION')]
    rows += [(str(pid), cwd, session) for pid, cwd, session in claude_processes()]
    widths = [max(len(row[i]) for row in rows) for i in range(3)]
    for row in rows:
        print(
            '  '.join(
                cell.ljust(w) for cell, w in zip(row, widths, strict=True)
            ).rstrip()
        )
    return 0


if __name__ == '__main__':
    sys.exit(main())
