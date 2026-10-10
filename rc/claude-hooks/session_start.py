#!/usr/bin/env python3
"""SessionStart hook: creates a UUID-based log file and writes per-session state.

It also checks that the global rule files are installed: rc/global_CLAUDE.md keeps
most rules in ~/.claude/rules and ~/.claude/docs, linked into ~/stuff by
rc/symlink-map.sh, and a session without them would run without those rules and
not know it.  A broken install puts a STOP notice into the session's context.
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

if session_title:
    message = (
        f'System Info: Session launched with pre-set title '
        f"'{session_title}' (via --name). Session naming requirement is "
        f'already satisfied — do not prompt for /rename.'
    )
    dbg(message)
    print(message)


# Linked directory -> tracked source, and the files each must offer.  Every file
# the source holds must also be visible through the link.
REPO = Path(__file__).resolve().parents[2]
RULE_LINKS = {
    Path.home() / '.claude' / 'rules': REPO / 'rc' / 'claude-rules',
    Path.home() / '.claude' / 'docs': REPO / 'rc' / 'claude-docs',
}
REQUIRED = {
    'rules': [
        'citing-commits.md',
        'coding-guidance.md',
        'designator-record-format.md',
        'designator-records.md',
        'git-conventions.md',
        'todo-files.md',
    ],
    'docs': ['collisions-across-branches.md'],
}


def rule_install_problems() -> list[str]:
    """Every way the rule links fall short; empty when they are installed."""
    problems = []
    for link, source in RULE_LINKS.items():
        names = REQUIRED[link.name]
        missing_source = [n for n in names if not (source / n).is_file()]
        if missing_source:
            problems.append(f'{source} lacks {", ".join(missing_source)}')
        if not link.is_symlink() and not link.is_dir():
            problems.append(f'{link} does not exist')
            continue
        if link.resolve() != source.resolve():
            problems.append(f'{link} resolves to {link.resolve()}, not {source}')
        expected = set(names) | {f.name for f in source.glob('*.md')}
        unseen = sorted(n for n in expected if not (link / n).is_file())
        if unseen:
            problems.append(f'{link} does not show {", ".join(unseen)}')
    return problems


try:
    problems = rule_install_problems()
except Exception as e:
    problems = [f'the check itself failed: {e}']
    log_error(f'rule install check: {traceback.format_exc()}')
if problems:
    message = (
        'System Info: STOP -- the global rule files are not installed correctly: '
        + '; '.join(problems)
        + '.  rc/global_CLAUDE.md keeps most of its rules in ~/.claude/rules and '
        '~/.claude/docs, so this session may be running without them.  Tell the '
        'user to re-run ~/stuff/setupStuff.sh, and do no other work until they '
        'have, or until they tell you to proceed; diagnosing the links is allowed.  '
        f'If told to proceed, read the tracked copies in {REPO}/rc/claude-rules/ and '
        f'{REPO}/rc/claude-docs/ before relying on any rule they hold.'
    )
    dbg(message)
    print(message)
