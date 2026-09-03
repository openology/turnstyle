#!/usr/bin/env python3
"""Canonicalize ``rc/claude-settings.json`` so Claude Code's rewrites stop churning git.

Claude Code owns this file.  It is the target of the ``~/.claude/settings.json``
symlink declared in ``rc/symlink-map.sh``, and Claude Code rewrites it whenever
settings change -- in its own style, and with object keys in an order that has
been observed to drift between writes.  The settings themselves were identical;
only the ordering moved, and git recorded it as a fifty-line diff.

This script removes that noise by giving the file one fixed written form.  Object
keys are sorted recursively; arrays are left exactly as they are, because
``permissions.allow``, ``hooks`` and ``autoMode.allow`` are order-significant.
Sorting at commit time means a Claude Code reorder produces no diff at all.

THE ASSUMED WRITING STYLE, AND WHY THIS SCRIPT DISTRUSTS IT
----------------------------------------------------------
Beyond key order, this script assumes Claude Code writes the file as exactly::

    json.dumps(obj, indent=2, ensure_ascii=False) + "\\n"

That assumption is thin.  It was verified byte-for-byte on a single host, on one
Claude Code version, on one day, and the repository owner reports seeing
formatting differences between machines that it does not explain.

So the script does not rely on it -- it *tests* it, on every run.  It
re-serializes with key order held fixed, so that ordering cannot mask anything,
and compares bytes.  Any difference is a deviation in writing style alone, and
it is reported under a banner naming the host and platform.

That is also why the canonical form makes no attempt to imitate whatever Claude
Code emits.  It is a fixed target of this repository's own choosing, precisely so
that it stays a stable ruler to measure Claude Code against; a target that
tracked Claude Code's output could not detect a change in it.

Read a deviation banner as a *finding*, not a failure.  Record the host, the
Claude Code version and the reported diff, and see ``TODO-F9`` in
``docs/TODO.md`` for what to do with them.

SAFETY
------
The file is a live configuration read by every Claude Code session on this
machine, so the script refuses to guess.  It will not write unless the
canonical text parses back to an object equal to what it read, it rejects a
document containing duplicate keys, and ``--check`` reports without touching
anything.
"""

from __future__ import annotations

import argparse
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
    """Serialize ``obj`` in the writing style this script assumes."""
    text = json.dumps(obj, indent=INDENT, ensure_ascii=False, sort_keys=sort_keys)
    return text + '\n'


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


def _verify_lossless(path: Path, before: Any, canonical: str) -> None:
    """Refuse to write unless the canonical text still holds every setting.

    Reordering keys must not add, drop or alter a single value.  Re-parsing the
    text this script is about to write and comparing it to what was read tests
    that directly: it is an equality check on the whole document, so it catches
    a changed value or a lost key, which a size or checksum comparison of the
    two texts would not.
    """
    after = json.loads(canonical)
    if after == before:
        return
    raise ValueError(
        f'{path}: canonical form does not round-trip to the settings that were '
        'read; refusing to write.  This is a bug in this script, not in the '
        'settings file, and no change has been made.'
    )


def _report_style_deviation(path: Path, original: str, restyled: str) -> None:
    """Print the banner for a file whose byte form contradicts the assumed style."""
    diff = difflib.unified_diff(
        original.splitlines(keepends=True),
        restyled.splitlines(keepends=True),
        fromfile=f'{path} (as found)',
        tofile=f'{path} (restyled, same key order)',
        n=1,
    )
    print(
        '╔═══════════════════════════════════════════════════════════════╗\n'
        '║  SERIALIZER STYLE DEVIATION -- this file was NOT written in   ║\n'
        '║  the style this script assumes.  THIS IS A FINDING.           ║\n'
        '╚═══════════════════════════════════════════════════════════════╝',
        file=sys.stderr,
    )
    print(f'  host          : {socket.gethostname()}', file=sys.stderr)
    print(f'  platform      : {platform.platform()}', file=sys.stderr)
    print(f'  file          : {path}', file=sys.stderr)
    print(f'  assumed style : {STYLE}', file=sys.stderr)
    print(
        '\n  Key order was held fixed for this comparison, so the difference\n'
        '  below is writing style alone.  Record it, and the host, against\n'
        '  TODO-F9 in docs/TODO.md.\n',
        file=sys.stderr,
    )
    sys.stderr.writelines(diff)
    print('', file=sys.stderr)


def process(path: Path, *, check_only: bool) -> bool:
    """Canonicalize ``path``.  Returns True if it is not already canonical.

    With ``check_only`` the file is never opened for writing, so the script can
    run somewhere a change would be unwelcome -- a Claude Code session hook, or
    against a staged tree -- and still report what it finds.
    """
    original = path.read_text(encoding='utf-8')
    parsed = _load_rejecting_duplicates(original, path)

    # Hold key order fixed so only writing style can account for a difference.
    restyled = _serialize(parsed, sort_keys=False)
    if restyled != original:
        _report_style_deviation(path, original, restyled)

    canonical = _serialize(parsed, sort_keys=True)
    if canonical == original:
        return False

    _verify_lossless(path, parsed, canonical)
    if check_only:
        print(f'{path}: not canonical (object keys unsorted)', file=sys.stderr)
        return True
    path.write_text(canonical, encoding='utf-8')
    print(f'{path}: canonicalized (object keys sorted recursively)', file=sys.stderr)
    return True


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument('paths', nargs='+', type=Path)
    parser.add_argument(
        '--check',
        action='store_true',
        help='report only; never modify the file',
    )
    args = parser.parse_args(argv)

    changed = False
    for path in args.paths:
        try:
            changed |= process(path, check_only=args.check)
        except (ValueError, OSError, json.JSONDecodeError) as exc:
            print(f'error: {exc}', file=sys.stderr)
            return 2
    return 1 if changed else 0


if __name__ == '__main__':
    sys.exit(main())
