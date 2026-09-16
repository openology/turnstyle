#!/usr/bin/env python3
"""Reject a commit whose citation dates disagree with the commits they name.

A citation is written ``<sha7> @<author date>``.  ``repoint`` compares the cited
date against the commit's before it will follow a citation, and leaves a
mismatched one alone -- so a single wrong digit makes that citation permanently
unfollowable, and says so in a warning line buried in push output.  Checking the
same thing at commit time turns a warning nobody reads into a blocking error.

Only citations that carry a date can be checked, and only where the SHA resolves
in this repository: a SHA from another clone cannot be verified here and is
counted rather than failed.  A citation frozen with the ``@@`` sigil is not a
citation at all and is skipped, which the shared regex already handles.

Reads the git index rather than the working tree, because the index is exactly
what is about to be committed.
"""

from __future__ import annotations

import importlib.util
import subprocess
import sys
from pathlib import Path
from types import ModuleType

REPO_ROOT = Path(__file__).resolve().parents[2]


def load_sha_map() -> ModuleType:
    """Imports ``sha-map.py``, whose hyphenated name blocks a normal import.

    The citation regex and the citation-path configuration are shared with it
    on purpose: a second copy of either would drift from the one that does the
    repointing, and then this hook would police a different rule.
    """
    path = REPO_ROOT / 'bin' / 'hooks' / 'sha-map.py'
    spec = importlib.util.spec_from_file_location('sha_map', path)
    if spec is None or spec.loader is None:
        raise RuntimeError(f'cannot load {path}')
    module = importlib.util.module_from_spec(spec)
    # Registering before exec: @dataclass resolves the class's __module__
    # through sys.modules and raises AttributeError when it is absent.
    sys.modules['sha_map'] = module
    spec.loader.exec_module(module)
    return module


def git(*args: str) -> str | None:
    """Returns git's stdout, or None when the command fails."""
    result = subprocess.run(['git', *args], capture_output=True, text=True)
    return result.stdout.rstrip('\n') if result.returncode == 0 else None


def citation_prefixes(sha_map: ModuleType) -> list[str]:
    """Returns the configured citation paths, as files or directory prefixes."""
    configured = git('config', '--get', sha_map.KEY_PATHS)
    return (configured or sha_map.DEFAULT_PATHS).split()


def indexed_citation_files(prefixes: list[str]) -> list[str]:
    """Returns index paths that lie under one of `prefixes`."""
    listing = git('ls-files', '--cached') or ''
    paths = []
    for path in listing.splitlines():
        if any(path == p or path.startswith(f'{p.rstrip("/")}/') for p in prefixes):
            paths.append(path)
    return paths


def staged_text(path: str) -> str | None:
    """Returns the staged content of `path`, or None if it is not text."""
    result = subprocess.run(['git', 'show', f':{path}'], capture_output=True)
    if result.returncode != 0:
        return None
    try:
        return result.stdout.decode()
    except UnicodeDecodeError:
        return None


ADVICE = (
    'A citation whose date is wrong is never followed by repoint, so it rots\n'
    'silently.  Read the date rather than reconstructing it:\n'
    '  git log -1 --format=%aI <sha>\n'
    'If the SHA is quoted deliberately, freeze it with the @@ sigil instead.'
)


def main() -> int:
    sha_map = load_sha_map()
    prefixes = citation_prefixes(sha_map)
    staged = set((git('diff', '--cached', '--name-only') or '').splitlines())

    blocking: list[str] = []
    elsewhere: list[str] = []
    unverifiable = checked = 0

    for path in indexed_citation_files(prefixes):
        text = staged_text(path)
        if text is None:
            continue
        for number, line in enumerate(text.split('\n'), 1):
            for match in sha_map.CITATION.finditer(line):
                token, cited = match.group(1), match.group(3)
                if not cited:
                    continue
                actual = git('log', '-1', '--format=%aI', f'{token}^{{commit}}')
                if actual is None:
                    unverifiable += 1
                    continue
                checked += 1
                if actual != cited:
                    report = (
                        f'{path}:{number}: {token} cites {cited} '
                        f'but its author date is {actual}'
                    )
                    # Fail only on what this commit writes.  A stale citation in
                    # a file the commit does not touch is someone else's record
                    # to fix, and blocking on it would stop unrelated work.
                    (blocking if path in staged else elsewhere).append(report)

    if elsewhere:
        print(
            f'check-commit-citations: {len(elsewhere)} citation(s) elsewhere in the '
            'tree carry a date their commit does not have (not blocking, not in '
            'this commit):'
        )
        for line in elsewhere:
            print(f'  {line}')

    if unverifiable:
        print(
            f'check-commit-citations: {checked} citation(s) verified; '
            f'{unverifiable} name a commit absent from this repository and '
            'could not be checked'
        )

    if blocking:
        print(
            'Commit citation(s) name a date the commit does not have:', file=sys.stderr
        )
        for line in blocking:
            print(f'  {line}', file=sys.stderr)
        print(f'\n{ADVICE}', file=sys.stderr)
        return 1

    return 0


if __name__ == '__main__':
    sys.exit(main())
