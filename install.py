#!/usr/bin/env python3
"""Installs TurnStyle, and any overlays, into ~/.claude.

    ./install.py [--overlay DIR]... [--adopt-settings] [--dry-run]

Overlays apply in the order given; a later one overrides an earlier one.  With
no --overlay the overlays of the previous install are reused; --no-overlays
installs the base alone.  After installing, the settings check runs; see
docs/overlays.md.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parent
sys.path.insert(0, str(REPO / 'bin' / 'internal'))

from turnstyle import checkcli  # noqa: E402
from turnstyle.install import Plan, install, recorded_overlays  # noqa: E402


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=(__doc__ or '').split('\n\n')[0])
    parser.add_argument(
        '--overlay',
        action='append',
        type=Path,
        default=[],
        metavar='DIR',
        help='an overlay directory; repeat for several, in order',
    )
    parser.add_argument(
        '--no-overlays', action='store_true', help='install the base without overlays'
    )
    parser.add_argument(
        '--target', type=Path, default=Path.home() / '.claude', help='default ~/.claude'
    )
    parser.add_argument(
        '--state',
        type=Path,
        default=REPO / 'state',
        help='untracked state directory (default: state/ in this repository)',
    )
    parser.add_argument(
        '--adopt-settings',
        action='store_true',
        help='seed state/settings/claude-settings.json from the current '
        '~/.claude/settings.json if it does not exist yet',
    )
    parser.add_argument('--dry-run', action='store_true', help='report, change nothing')
    args = parser.parse_args(argv)

    state = args.state.expanduser().resolve()
    if args.no_overlays:
        overlays: list[Path] = []
    elif args.overlay:
        overlays = [o.expanduser().resolve() for o in args.overlay]
    else:
        overlays = recorded_overlays(state)

    plan = Plan(
        repo=REPO,
        target=args.target.expanduser(),
        state=state,
        overlays=overlays,
        dry_run=args.dry_run,
        adopt_settings=args.adopt_settings,
    )
    report = install(plan)
    for line in report.actions:
        print(('would ' if args.dry_run else '') + line)
    for line in report.problems:
        print(f'PROBLEM: {line}', file=sys.stderr)
    if report.problems:
        return 1
    if args.dry_run:
        return 0
    return checkcli.main(['--state', str(state)])


if __name__ == '__main__':
    sys.exit(main())
