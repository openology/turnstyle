"""Command line for the settings check; see settings.py for what it checks."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from . import settings
from .install import recorded_overlays

REPO = Path(__file__).resolve().parents[3]

BANNER = """\
################################################################################
#  CLAUDE SETTINGS DIFFER FROM THE OVERLAYS
#  {live}
#  lacks or contradicts what the overlays ask for.  Either edit it by hand to
#  match {user_generated},
#  or run `claude-settings-check --reconcile` to change the overlays instead.
################################################################################
"""


def _reconcile(result: settings.Result) -> None:
    """Offers, per difference, to change the overlay that produced it."""
    if not sys.stdin.isatty():
        print('--reconcile needs a terminal; nothing changed', file=sys.stderr)
        return
    for diff in result.found:
        print(settings.describe(diff))
        answer = input(
            f'  change {diff.layer.path} to agree with the live file? [y/N] '
        )
        if answer.strip().lower() == 'y':
            settings.adopt_live(diff)
            print('  changed')


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog='claude-settings-check',
        description='Check ~/.claude/settings.json against the settings overlays.',
    )
    parser.add_argument('--state', type=Path, default=REPO / 'state')
    parser.add_argument(
        '--reconcile',
        action='store_true',
        help='offer to change each overlay so that it agrees with the live file',
    )
    parser.add_argument('--quiet', action='store_true', help='print nothing when clean')
    args = parser.parse_args(argv)

    state = args.state.expanduser().resolve()
    base = settings.Layer('TurnStyle', REPO / 'claude' / 'settings.json')
    users = [
        settings.Layer(str(o), o / 'settings.json') for o in recorded_overlays(state)
    ]
    try:
        result = settings.run(state / 'settings', base, users)
    except settings.SettingsError as err:
        print(f'claude-settings-check: {err}', file=sys.stderr)
        return 2
    if result.clean:
        if not args.quiet:
            print('claude-settings-check: the live settings satisfy every overlay')
        return 0

    settings_dir = state / 'settings'
    print(
        BANNER.format(
            live=settings_dir / settings.LIVE,
            user_generated=settings_dir / settings.USER_GENERATED,
        ),
        file=sys.stderr,
    )
    sys.stderr.writelines(result.diff)
    if args.reconcile:
        _reconcile(result)
        return 0 if settings.run(settings_dir, base, users).clean else 1
    return 1
