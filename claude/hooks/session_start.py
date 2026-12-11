#!/usr/bin/env python3
"""SessionStart hook: reports a --name title and checks the global rule files.

It checks that the global rule files are installed: claude/rules/turnstyle.md keeps
most rules in ~/.claude/rules and ~/.claude/docs, linked into this repository by
install.py, and a session without them would run without those rules and
not know it.  A broken install is shown to the user, and marks the session so
that check_rule_files.py refuses every prompt in it (see rule_links.py).
The session's user-inputs log is kept by desig, not by a hook.

It also runs claude-settings-check quietly, so that a live settings file that
Claude Code (or anything else) changed away from what the overlays ask for is
reported at the start of the next session.
"""

import json
import subprocess
import sys
import time
import traceback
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

try:
    check = subprocess.run(
        [str(rule_links.REPO / 'bin' / 'claude-settings-check'), '--quiet'],
        capture_output=True,
        text=True,
        timeout=20,
        check=False,
    )
    if check.returncode != 0:
        if check.returncode == 1:
            problem = 'Claude settings differ from the settings overlays.'
        else:
            detail = (check.stderr.strip().splitlines() or ['no detail'])[-1]
            problem = f'Claude settings could not be checked: {detail}.'
        settings_message = (
            f'{problem}  Run `claude-settings-check` in a terminal to see why, or '
            '`claude-settings-check --reconcile` to change the overlays instead.'
        )
        user_message = (
            settings_message
            if user_message is None
            else f'{user_message}  {settings_message}'
        )
        context.append(f'System Info: {settings_message}')
except Exception:
    log_error(f'settings check: {traceback.format_exc()}')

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
