#!/usr/bin/env python3
"""UserPromptSubmit hook: refuses prompts while the global rule files are missing.

A session started without the rule files that rc/symlink-map.sh links into
~/.claude runs without most of the global rules and does not know it, so this
hook refuses every prompt in it, and warns once when nothing recorded which rule
files loaded.  See rule_links.py.

The session's user-inputs log and its turn ids are kept by desig
(docs/tool-spec-for-desig.md), not by a hook.
"""

from __future__ import annotations

import json
import sys
import traceback
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import rule_links  # noqa: E402

ERROR_LOG = Path.home() / '.claude' / 'debug' / 'hook-error.log'


def log_error(msg: str) -> None:
    ERROR_LOG.parent.mkdir(parents=True, exist_ok=True)
    with ERROR_LOG.open('a') as f:
        f.write(f'{msg}\n')


def refusal(session_id: str, prompt_number: int) -> str | None:
    """Why this prompt is refused, or None to let it through.

    A session that started on a broken install stays refused after the links
    are fixed, because the always-loaded rules load only when a session starts.
    """
    if rule_links.skipped():
        return None
    if rule_links.marker(session_id).exists():
        return (
            'This session started without the global rule files, so it runs '
            'without most of the global rules.  ' + rule_links.fix_text()
        )
    found = rule_links.problems()
    if found:
        rule_links.mark_broken(session_id, found)
        return (
            'The global rule files are not installed correctly: '
            + '; '.join(found)
            + '.  '
            + rule_links.fix_text()
        )
    if prompt_number < 2:
        return None
    missing = rule_links.unloaded(session_id)
    if missing:
        return (
            'The rule files are installed, but Claude Code did not report loading '
            + ', '.join(missing)
            + ' in this session.  Start a new session.  If this repeats, the check '
            'may be wrong; see rc/claude-hooks/rule_links.py.  ' + rule_links.fix_text()
        )
    return None


def unverified_warning(session_id: str, prompt_number: int) -> str | None:
    """A one-time warning when nothing recorded which rule files loaded."""
    if (
        rule_links.skipped()
        or prompt_number < 2
        or rule_links.unloaded(session_id) is not None
    ):
        return None
    flag = rule_links.LOADED_DIR / f'{session_id}.warned'
    if flag.exists():
        return None
    rule_links.LOADED_DIR.mkdir(parents=True, exist_ok=True)
    flag.touch()
    return (
        'Could not verify that Claude Code loaded the global rule files: the '
        'InstructionsLoaded hook recorded nothing for this session.  The files are '
        'installed; this warning is shown once per session start.'
    )


def main() -> None:
    try:
        data = json.load(sys.stdin)
    except Exception as e:
        log_error(f'JSON parse error: {e}\n{traceback.format_exc()}')
        return
    session_id = data.get('session_id', '')
    if not session_id:
        return
    try:
        prompt_number = rule_links.count_prompt(session_id)
        reason = refusal(session_id, prompt_number)
        warning = None if reason else unverified_warning(session_id, prompt_number)
    except Exception:
        log_error(f'rule link check: {traceback.format_exc()}')
        return
    if reason is not None:
        print(json.dumps({'decision': 'block', 'reason': f'STOP: {reason}'}))
    elif warning is not None:
        print(json.dumps({'systemMessage': warning}))


if __name__ == '__main__':
    main()
