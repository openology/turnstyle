#!/usr/bin/env python3
"""Canonicalize ``rc/claude-settings.json`` so Claude Code's rewrites stop churning git.

Claude Code owns this file: it is the target of the ``~/.claude/settings.json``
symlink declared in ``rc/symlink-map.sh``, and it is rewritten in Claude Code's
own style whenever settings change.  Commit ``257c4cb`` excluded it from the
biome hooks for exactly that reason.  What remained was *key-order* churn: the
same settings committed as a nine-line diff because ``autoMode``'s children came
back in a different order (``environment,allow,hard_deny`` at ``66769e0`` and
``b8272a6``; ``allow,hard_deny,environment`` at ``d27a63b``).  Sorting object
keys at commit time makes those reorders produce no diff at all.

THE C1 HYPOTHESIS, AND WHY THIS SCRIPT DOUBTS IT
------------------------------------------------
This was built on the observation -- labelled C1 in the session that produced it
-- that Claude Code's serializer is exactly::

    json.dumps(obj, indent=2, ensure_ascii=False) + "\\n"

which reproduced ``rc/claude-settings.json`` byte for byte on one host, on one
Claude Code version (2.1.259), on one day.  **The user does not trust C1**, and
reports apparent formatting discrepancies across hosts.  That distrust is a
design input, not a caveat: this script therefore does not assume C1: it *tests*
it on every run and reports a violation loudly.

The canonical form deliberately does not try to match whatever Claude Code
emits.  It is a fixed target of our own choosing -- recursively sorted keys, in
the serializer style above -- precisely so that it stays a stable baseline to
measure Claude Code against.  A form that tracked Claude Code's output could not
serve as the test.

So the two classes of change are handled differently:

* **Key reordering** is expected, and is absorbed silently.  That is the point.
* **Serializer-style deviation** -- indentation, separators, non-ASCII escaping,
  the trailing newline, number formatting -- contradicts C1.  It is reported
  under a banner naming the host, because a deviation seen on one machine and
  not another is the finding the user is watching for.

Only object keys are sorted.  Arrays are left alone: ``permissions.allow``,
``hooks``, and ``autoMode.allow`` are order-significant.
"""

from __future__ import annotations

import difflib
import json
import platform
import socket
import sys
from pathlib import Path
from typing import Any

INDENT = 2
STYLE = 'json.dumps(obj, indent=2, ensure_ascii=False) + "\\n"'


def _serialize(obj: Any, *, sort_keys: bool) -> str:
    """Serialize ``obj`` in the style C1 attributes to Claude Code."""
    return (
        json.dumps(obj, indent=INDENT, ensure_ascii=False, sort_keys=sort_keys) + '\n'
    )


def _load_rejecting_duplicates(raw: str, path: Path) -> Any:
    """Parse ``raw``, refusing to proceed if any object has duplicate keys.

    ``json.loads`` keeps only the last of a repeated key, which would let this
    script silently drop a setting while claiming to have merely reordered one.
    """
    duplicates: list[str] = []

    def hook(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
        seen: set[str] = set()
        for key, _ in pairs:
            if key in seen:
                duplicates.append(key)
            seen.add(key)
        return dict(pairs)

    parsed = json.loads(raw, object_pairs_hook=hook)
    if duplicates:
        raise ValueError(
            f'{path}: duplicate keys {sorted(set(duplicates))}; refusing to '
            'canonicalize, because reserializing would silently drop one.'
        )
    return parsed


def _report_c1_violation(path: Path, original: str, restyled: str) -> None:
    """Print the banner for a file whose byte form contradicts the C1 style."""
    diff = list(
        difflib.unified_diff(
            original.splitlines(keepends=True),
            restyled.splitlines(keepends=True),
            fromfile=f'{path} (as written by Claude Code)',
            tofile=f'{path} (restyled, same key order)',
            n=1,
        )
    )
    banner = (
        '╔═══════════════════════════════════════════════════════════════╗\n'
        '║  C1 VIOLATION - Claude Code did NOT write this file in the    ║\n'
        '║  style this canonicalizer assumes.  THIS IS A FINDING.        ║\n'
        '╚═══════════════════════════════════════════════════════════════╝'
    )
    print(banner, file=sys.stderr)
    print(f'  host              : {socket.gethostname()}', file=sys.stderr)
    print(f'  platform          : {platform.platform()}', file=sys.stderr)
    print(f'  file              : {path}', file=sys.stderr)
    print(f'  assumed style (C1): {STYLE}', file=sys.stderr)
    print(
        '\n  The difference below is NOT key ordering - key order was held\n'
        '  fixed to isolate style alone.  Record which host produced it.\n',
        file=sys.stderr,
    )
    sys.stderr.writelines(diff)
    print(
        '\n  The file has still been canonicalized, so re-staging and\n'
        '  committing is safe.  The banner is the finding, not an error.\n',
        file=sys.stderr,
    )


def canonicalize(path: Path) -> bool:
    """Canonicalize ``path`` in place.  Returns True if anything was written."""
    original = path.read_text(encoding='utf-8')
    parsed = _load_rejecting_duplicates(original, path)

    # C1 test: hold key order fixed so only serializer style can differ.
    restyled = _serialize(parsed, sort_keys=False)
    if restyled != original:
        _report_c1_violation(path, original, restyled)

    canonical = _serialize(parsed, sort_keys=True)
    if canonical == original:
        return False
    path.write_text(canonical, encoding='utf-8')
    print(f'{path}: canonicalized (object keys sorted recursively)', file=sys.stderr)
    return True


def main(argv: list[str]) -> int:
    changed = False
    for name in argv:
        try:
            changed |= canonicalize(Path(name))
        except (ValueError, json.JSONDecodeError) as exc:
            print(f'error: {exc}', file=sys.stderr)
            return 2
    return 1 if changed else 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
