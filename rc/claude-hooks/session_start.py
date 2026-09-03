#!/usr/bin/env python3
"""SessionStart hook: creates a UUID-based log file and writes per-session state."""

import json
import sys
import time
import traceback
from datetime import datetime
from pathlib import Path

DEBUG_LOG = Path.home() / '.claude' / 'debug' / 'hook-debug.log'
ERROR_LOG = Path.home() / '.claude' / 'debug' / 'hook-error.log'
DEBUG_FLAG = Path('/tmp/debug-claude-hooks')
DEBUG_WINDOW_SECS = 600
_debug = (
    DEBUG_FLAG.exists() and time.time() - DEBUG_FLAG.stat().st_mtime < DEBUG_WINDOW_SECS
)


def dbg(msg: str) -> None:
    if not _debug:
        return
    DEBUG_LOG.parent.mkdir(parents=True, exist_ok=True)
    with DEBUG_LOG.open('a') as f:
        f.write(f'{msg}\n')


def log_error(msg: str) -> None:
    ERROR_LOG.parent.mkdir(parents=True, exist_ok=True)
    with ERROR_LOG.open('a') as f:
        f.write(f'{msg}\n')


def make_header(title: str, session_id: str, created: str) -> str:
    return '# ' + json.dumps(
        {'title': title, 'session_id': session_id, 'created': created}
    )


try:
    data = json.load(sys.stdin)
except Exception as e:
    log_error(f'JSON parse error: {e}\n{traceback.format_exc()}')
    sys.exit(0)
session_title = data.get('session_title', '')
session_id = data.get('session_id', 'unknown')

if session_title:
    dbg(f'Session "{session_id}" has title: {session_title}')
else:
    dbg(f'Session "{session_id}" does not have a title')

date = datetime.now().strftime('%Y-%m-%d')

temp_log_dir = Path.home() / 'tmp' / 'user_inputs_claude'
temp_log_dir.mkdir(parents=True, exist_ok=True)

log_path = temp_log_dir / f'{date}_session-{session_id}.md'
if not log_path.exists():
    created = datetime.now().strftime('%Y-%m-%dT%H:%M:%S')
    log_path.write_text(
        f'{make_header(f"Session {session_id}", session_id, created)}\n'
    )

if session_title:
    message = (
        f'System Info: Session launched with pre-set title '
        f"'{session_title}' (via --name). Session naming requirement is "
        f'already satisfied — do not prompt for /rename.'
    )
    dbg(message)
    print(message)
