#!/usr/bin/env python3
"""SessionStart hook: creates a UUID-based log file and writes per-session state.

It also checks that the global rule files are installed: rc/global_CLAUDE.md keeps
most rules in ~/.claude/rules and ~/.claude/docs, linked into ~/stuff by
rc/symlink-map.sh, and a session without them would run without those rules and
not know it.  A broken install is shown to the user, and marks the session so
that log_user_input.py refuses every prompt in it (see rule_links.py).
"""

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

context = []
if session_title:
    message = (
        f'System Info: Session launched with pre-set title '
        f"'{session_title}' (via --name). Session naming requirement is "
        f'already satisfied — do not prompt for /rename.'
    )
    dbg(message)
    context.append(message)

sys.path.insert(0, str(Path(__file__).resolve().parent))
import rule_links  # noqa: E402

user_message = None
try:
    rule_links.start_cycle(session_id)
    if rule_links.skipped():
        user_message = (
            f'{rule_links.SKIP_VAR} is set: the check that the global rule files '
            'are installed is skipped for this session.'
        )
        context.append(f'System Info: {user_message}')
    else:
        found = rule_links.problems()
        if found:
            rule_links.mark_broken(session_id, found)
            user_message = (
                'STOP: the global rule files are not installed correctly: '
                + '; '.join(found)
                + '.  Every prompt in this session will be refused.  '
                + rule_links.fix_text()
            )
            context.append(
                'System Info: the global rule files are not installed, so this '
                'session runs without most of the global rules, and the prompt '
                f'hook refuses every prompt: {"; ".join(found)}.'
            )
        else:
            rule_links.clear_mark(session_id)
except Exception:
    log_error(f'rule link check: {traceback.format_exc()}')

if user_message is None:
    if context:
        print('\n'.join(context))
else:
    print(
        json.dumps(
            {
                'systemMessage': user_message,
                'hookSpecificOutput': {
                    'hookEventName': 'SessionStart',
                    'additionalContext': '\n'.join(context),
                },
            }
        )
    )
