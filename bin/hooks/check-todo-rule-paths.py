#!/usr/bin/env python3
"""Checks that the TODO-file rule and its pointer name the same paths.

claude/rules/todo-files.md is a path-scoped Claude rule: Claude Code loads it
only for files matching the globs in its ``paths:`` frontmatter.  The pointer in
claude/rules/turnstyle.md lists the same globs after ``**Paths covered:**`` and tells
the agent to stop on a TODO file matching none of them, so the two lists must stay
identical, in the same order.  Runs from pre-commit and from CI.
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
RULE = 'claude/rules/todo-files.md'
POINTER = 'claude/rules/turnstyle.md'
MARK = '**Paths covered:**'
_ITEM = re.compile(r'  - "([^"]+)"')


def rule_paths(text: str) -> list[str]:
    """The globs in the rule's frontmatter, which must be a quoted YAML list."""
    lines = text.split('\n')
    if lines[0] != '---' or '---' not in lines[1:]:
        raise ValueError(f'{RULE} does not open with --- frontmatter')
    front = lines[1 : lines.index('---', 1)]
    if not front or front[0] != 'paths:':
        raise ValueError(f'{RULE} frontmatter must hold only a paths: list')
    globs = []
    for line in front[1:]:
        match = _ITEM.fullmatch(line)
        if match is None:
            raise ValueError(f'{RULE} frontmatter line {line!r} is not  - "<glob>"')
        globs.append(match[1])
    return globs


def pointer_paths(text: str) -> list[str]:
    """The globs quoted in the pointer's ``**Paths covered:**`` sentence."""
    lines = [line for line in text.split('\n') if MARK in line]
    if len(lines) != 1:
        raise ValueError(f'{POINTER} has {len(lines)} lines naming {MARK}, not 1')
    sentence = lines[0].split(MARK, 1)[1].split('.  ', 1)[0]
    return re.findall(r'`([^`]+)`', sentence)


def main() -> int:
    try:
        rule = rule_paths((ROOT / RULE).read_text(encoding='utf-8'))
        pointer = pointer_paths((ROOT / POINTER).read_text(encoding='utf-8'))
    except (OSError, ValueError) as error:
        print(f'check-todo-rule-paths: {error}', file=sys.stderr)
        return 1
    if rule != pointer:
        print(
            f'check-todo-rule-paths: the paths differ.\n'
            f'  {RULE} paths: {rule}\n'
            f'  {POINTER} {MARK} {pointer}',
            file=sys.stderr,
        )
        return 1
    return 0


if __name__ == '__main__':
    sys.exit(main())
