#!/usr/bin/env python3
"""Sync Claude Code state directories from remote hosts into a local archive.

For each host that answers a ping, runs rsync to pull the remote ~/.claude/
directory (excluding downloads) into <archive>/<host>/.  Hosts that do not
answer are skipped.  The script refuses to run unless the local hostname
matches --expected-host.
"""

import argparse
import socket
import subprocess
import sys
from pathlib import Path


def parse_args() -> argparse.Namespace:
    """Parses command-line arguments."""
    parser = argparse.ArgumentParser(description=__doc__.split('\n\n')[0])
    parser.add_argument(
        '--expected-host',
        required=True,
        metavar='HOST',
        help='Hostname this script must run on; exits with an error otherwise',
    )
    parser.add_argument(
        '-a',
        '--archive',
        required=True,
        metavar='DIR',
        help='Local archive root; each host is synced into DIR/<host>/',
    )
    parser.add_argument(
        '--host',
        dest='hosts',
        action='append',
        required=True,
        metavar='HOST',
        help='Remote host to sync from (repeat for several hosts)',
    )
    return parser.parse_args()


def is_reachable(host: str) -> bool:
    """Returns True if a single ping to the host succeeds within 1 second."""
    try:
        result = subprocess.run(
            ['ping', '-c', '1', '-W', '1', host],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            check=False,
        )
    except OSError:
        return False
    return result.returncode == 0


def main() -> int:
    """Runs the sync and returns the process exit status."""
    args = parse_args()

    if socket.gethostname() != args.expected_host:
        print(f'This must run on {args.expected_host}', file=sys.stderr)
        return 1

    archive = Path(args.archive).expanduser()
    archive.mkdir(parents=True, exist_ok=True)

    for host in args.hosts:
        if is_reachable(host):
            print(f'=========== Syncing from {host}... ===========', flush=True)
            result = subprocess.run(
                [
                    'rsync',
                    '-avz',
                    '--update',
                    '--exclude=downloads',
                    f'{host}:~/.claude/',
                    f'{archive / host}/',
                ],
                check=False,
            )
            if result.returncode != 0:
                return result.returncode
        else:
            print(f'=========== Could not ping {host}; skipping', flush=True)

    print('Sync complete!')
    return 0


if __name__ == '__main__':
    sys.exit(main())
