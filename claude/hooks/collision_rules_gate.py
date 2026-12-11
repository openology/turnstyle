#!/usr/bin/env python3
"""PreToolUse hook on Bash: read the collision rules before a rebase or cherry-pick.

The rules for designators that collide across branches are kept out of the
auto-loaded instructions (~/.claude/docs/collisions-across-branches.md), and
claude/rules/turnstyle.md only points to them.  This hook holds back the first
``git rebase``, ``git cherry-pick`` or ``git am`` of a session until the
session's transcript shows the file being read, and tells Claude why.  It uses
a deny with a reason because that is the documented way to put text in front of
Claude here; an ``allow`` would also skip the user's permission prompt.

Any failure lets the command through and is logged: a broken hook must not
stop git.
"""

import json
import re
import sys
import traceback
from pathlib import Path

DOC_NAME = 'collisions-across-branches.md'
LINKED = Path.home() / '.claude' / 'docs' / DOC_NAME
TRACKED = Path(__file__).resolve().parents[2] / 'claude' / 'docs' / DOC_NAME
ERROR_LOG = Path.home() / '.claude' / 'debug' / 'hook-error.log'
GIT_HISTORY_OP = re.compile(
    r'\bgit\s+(?:-[Cc]\s+\S+\s+|--?[\w-]+(?:=\S+)?\s+)*(rebase|cherry-pick|am)\b'
)


def has_read_doc(transcript: Path) -> bool:
    """Whether any tool call in the transcript so far read the rules file."""
    with transcript.open(encoding='utf-8') as fh:
        for line in fh:
            if DOC_NAME not in line:
                continue
            entry = json.loads(line)
            content = entry.get('message', {}).get('content', [])
            for part in content if isinstance(content, list) else []:
                if part.get('type') != 'tool_use':
                    continue
                tool_input = part.get('input', {})
                if part.get('name') == 'Read' and str(
                    tool_input.get('file_path', '')
                ).endswith(DOC_NAME):
                    return True
                if part.get('name') == 'Bash' and DOC_NAME in str(
                    tool_input.get('command', '')
                ):
                    return True
    return False


def main() -> None:
    data = json.load(sys.stdin)
    command = data.get('tool_input', {}).get('command', '')
    match = GIT_HISTORY_OP.search(command)
    if data.get('tool_name') != 'Bash' or not match:
        return
    transcript = Path(data.get('transcript_path') or '')
    if transcript.is_file() and has_read_doc(transcript):
        return
    where = LINKED if LINKED.is_file() else TRACKED
    reason = (
        f'Before `git {match[1]}`, read the collision rules in full: {where}.  '
        'claude/rules/turnstyle.md -> Lists & Designators -> Collisions across branches '
        'requires it, because a rebase, cherry-pick or forward-port can collide two '
        'designator series.  Then run the command again; this hook lets it through '
        'once the session has read the file.'
    )
    if not where.is_file():
        reason = (
            f'Neither {LINKED} nor {TRACKED} exists, so the collision rules cannot '
            f'be read before `git {match[1]}`.  Stop and tell the user.'
        )
    print(
        json.dumps(
            {
                'hookSpecificOutput': {
                    'hookEventName': 'PreToolUse',
                    'permissionDecision': 'deny',
                    'permissionDecisionReason': reason,
                }
            }
        )
    )


if __name__ == '__main__':
    try:
        main()
    except Exception:
        ERROR_LOG.parent.mkdir(parents=True, exist_ok=True)
        with ERROR_LOG.open('a') as fh:
            fh.write(f'collision_rules_gate: {traceback.format_exc()}\n')
    sys.exit(0)
