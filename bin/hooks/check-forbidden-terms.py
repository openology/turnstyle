#!/usr/bin/env python3
"""Fails a commit whose staged content matches a privately configured term.

This repository is public, but the machines that contribute to it are not:
each one knows names -- clients, employers, hosts, people -- that must never
appear here.  Those names cannot live in this repository, because listing
them here would publish them.  So the terms live outside it, in files each
machine points at, and this hook reads them at commit time.

Term files
----------
One case-insensitive Python regular expression per line; blank lines and lines
starting with ``#`` are ignored.  A machine names its files with::

    git config --add turnstyle.forbiddenTermsFile <path>

repeated once per file, and ``state/forbidden-terms.txt`` is read too when it
exists (``state/`` is git-ignored).

Unconfigured machines
---------------------
With no term file at all the hook prints a warning and passes, so that a
contributor who has nothing private to protect is not blocked.  Set
``turnstyle.forbiddenTermsRequired`` to ``true`` to make that case fail
instead, which is what a machine with private terms should do.

What is scanned
---------------
The staged (index) content of every added, copied, modified or renamed file,
and the path of each.  A match prints the path and line number but never the
matched text or the term, so the hook's own output does not leak them into a
terminal log or CI transcript.
"""

from __future__ import annotations

import re
import subprocess
import sys
from pathlib import Path

CONFIG_FILES = 'turnstyle.forbiddenTermsFile'
CONFIG_REQUIRED = 'turnstyle.forbiddenTermsRequired'
STATE_FILE = Path('state') / 'forbidden-terms.txt'


def git(*args: str) -> str:
    """Runs git and returns its standard output, or '' when it fails."""
    proc = subprocess.run(['git', *args], capture_output=True, text=True, check=False)
    return proc.stdout if proc.returncode == 0 else ''


def term_files() -> list[Path]:
    """Returns every configured term file, in the order configured."""
    paths = [
        Path(line).expanduser()
        for line in git('config', '--get-all', CONFIG_FILES).splitlines()
        if line.strip()
    ]
    if STATE_FILE.is_file():
        paths.append(STATE_FILE)
    return paths


def load_patterns(paths: list[Path]) -> list[re.Pattern[str]] | None:
    """Compiles the terms in ``paths``; returns None if a file is unusable."""
    patterns = []
    for path in paths:
        if not path.is_file():
            print(f'check-forbidden-terms: term file not found: {path}')
            return None
        for number, line in enumerate(path.read_text().splitlines(), 1):
            term = line.strip()
            if not term or term.startswith('#'):
                continue
            try:
                patterns.append(re.compile(term, re.IGNORECASE))
            except re.error as err:
                print(f'check-forbidden-terms: {path}:{number}: bad regex: {err}')
                return None
    return patterns


def staged_paths() -> list[str]:
    """Returns the paths whose content this commit adds or changes."""
    out = git('diff', '--cached', '--name-only', '-z', '--diff-filter=ACMR')
    return [p for p in out.split('\0') if p]


def staged_text(path: str) -> str:
    """Returns the staged content of ``path``, decoded leniently."""
    proc = subprocess.run(['git', 'show', f':{path}'], capture_output=True, check=False)
    return proc.stdout.decode('utf-8', errors='replace')


def main() -> int:
    paths = term_files()
    required = git('config', '--bool', CONFIG_REQUIRED).strip() == 'true'
    if not paths:
        print(
            'check-forbidden-terms: WARNING: no term file configured; nothing '
            f'was checked.  See `git config {CONFIG_FILES}`.'
        )
        return 1 if required else 0
    patterns = load_patterns(paths)
    if patterns is None:
        return 1
    if not patterns:
        print('check-forbidden-terms: the configured term files hold no terms')
        return 1 if required else 0

    hits = 0
    for path in staged_paths():
        if any(p.search(path) for p in patterns):
            print(f'{path}: the path itself matches a forbidden term')
            hits += 1
        for number, line in enumerate(staged_text(path).splitlines(), 1):
            if any(p.search(line) for p in patterns):
                print(f'{path}:{number}: matches a forbidden term')
                hits += 1
    if hits:
        print(f'check-forbidden-terms: {hits} match(es); the terms are not shown')
        return 1
    return 0


if __name__ == '__main__':
    sys.exit(main())
