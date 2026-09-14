#!/usr/bin/env python3
"""Recover pre-map rewrites: match dangling cited SHAs to their main equivalents.

The sha-map records a rewrite only from the moment its hooks were installed.
Citations written before that name commits that were later cherry-picked to
main, and the only way to pair those with their successors is by content.
This one-time support script does that pairing for the SHAs cited in the
citation files (the same files ``sha-map.py repoint`` scans) and records the
confident pairs in the map as op ``recovered``, after which ``repoint`` can
rewrite the citations.

A cited SHA is *dangling* when the object still exists here but is unreachable
from HEAD -- this machine's own pre-promotion commit.  It is matched against
``origin/main`` (or ``--base``) by, in order:

* **patch-id** -- byte-identical change; unique match only;
* **author date and subject** -- both preserved by cherry-pick; unique only.

A match by author date alone (the subject was reworded) or by subject alone
(the same title used twice) is listed but never recorded: the map is
write-once, so a wrong pair is permanent.  A cited SHA that does not exist
here at all -- a session id, or a commit from another machine -- cannot be
recovered here and is only counted.

Dry run by default; ``--apply`` records the confident pairs.  Freeze lines that
quote former SHAs as history with ``sha-map:verbatim`` BEFORE running
``sha-map.py repoint --head`` afterwards, or they will be rewritten too.
"""

from __future__ import annotations

import argparse
import collections
import importlib.util
import re
import subprocess
import sys
from pathlib import Path
from types import ModuleType

SHA_MAP = Path(__file__).resolve().parent.parent / 'hooks' / 'sha-map.py'
PATCH_ID = 'patch-id'
DATE_AND_SUBJECT = 'author date + subject'
DATE_ONLY = 'author date only (subject differs) -- not taken'
SUBJECT_ONLY = 'subject only -- not taken'
NO_MATCH = 'no match'


def load_sha_map() -> ModuleType:
    """Imports sha-map.py, whose name is not importable directly."""
    spec = importlib.util.spec_from_file_location('sha_map', SHA_MAP)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules['sha_map'] = module  # dataclasses look the module up by name
    spec.loader.exec_module(module)
    return module


def git(*args: str) -> str:
    return subprocess.run(['git', *args], capture_output=True, text=True).stdout


def patch_ids_of(rev_range: str) -> dict[str, list[str]]:
    """Returns patch-id -> commits for every commit in `rev_range`."""
    log = subprocess.run(
        ['git', 'log', '-p', '--format=%H', rev_range], capture_output=True, text=True
    ).stdout
    ids = subprocess.run(
        ['git', 'patch-id', '--stable'], input=log, capture_output=True, text=True
    ).stdout
    result: dict[str, list[str]] = collections.defaultdict(list)
    for line in ids.splitlines():
        patch_id, commit = line.split()
        result[patch_id].append(commit)
    return result


def cited_tokens(sha_map: ModuleType) -> dict[str, set[str]]:
    """Returns every cited hex token -> the file:line places that cite it.

    Frozen (``sha-map:verbatim``) lines are scanned too: the pair is true
    whether or not the citation will be rewritten, and the map should know it.
    """
    tokens: dict[str, set[str]] = collections.defaultdict(set)
    for path in sha_map.citation_files():
        for number, line in enumerate(path.read_text().splitlines(), 1):
            for match in sha_map.CITATION.finditer(line):
                token = match.group(1)
                if re.search('[a-f]', token):  # all-digit runs are not SHAs
                    tokens[token].add(f'{path}:{number}')
    return tokens


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split('\n\n')[0])
    parser.add_argument('--base', default='origin/main', help='where successors live')
    parser.add_argument(
        '--apply', action='store_true', help='record the confident pairs in the map'
    )
    args = parser.parse_args(argv)
    sha_map = load_sha_map()

    by_patch_id = patch_ids_of(args.base)
    by_date: dict[str, list[str]] = collections.defaultdict(list)
    by_subject: dict[str, list[str]] = collections.defaultdict(list)
    meta: dict[str, tuple[str, str]] = {}
    for line in git('log', '--format=%H%x00%aI%x00%s', args.base).splitlines():
        sha, date, subject = line.split('\x00')
        by_date[date].append(sha)
        by_subject[subject].append(sha)
        meta[sha] = (date, subject)

    counts: collections.Counter[str] = collections.Counter()
    pairs: dict[str, set[str]] = collections.defaultdict(set)
    for token, places in sorted(cited_tokens(sha_map).items()):
        full = git('rev-parse', '-q', '--verify', f'{token}^{{commit}}').strip()
        if not full:
            counts['not a commit here'] += 1
            continue
        if sha_map.is_ancestor(full, 'HEAD'):
            counts['live'] += 1
            continue
        date, subject = (
            git('log', '-1', '--format=%aI%x00%s', full).strip().split('\x00')
        )
        own_ids = subprocess.run(
            ['git', 'patch-id', '--stable'],
            input=git('show', full),
            capture_output=True,
            text=True,
        ).stdout.split()
        same_date = by_date.get(date, [])
        same_both = [c for c in same_date if meta[c][1] == subject]
        candidate, how = None, NO_MATCH
        if own_ids and len(by_patch_id.get(own_ids[0], [])) == 1:
            candidate, how = by_patch_id[own_ids[0]][0], PATCH_ID
        elif len(same_both) == 1:
            candidate, how = same_both[0], DATE_AND_SUBJECT
        elif len(same_date) == 1:
            candidate, how = same_date[0], DATE_ONLY
        elif len(by_subject.get(subject, [])) == 1:
            candidate, how = by_subject[subject][0], SUBJECT_ONLY
        counts[how] += 1
        shown = f'{token:8} -> {candidate[:7] if candidate else "-":8} {how:45}'
        print(f'{shown} {sorted(places)[0]}  | {subject[:50]}')
        if how in (PATCH_ID, DATE_AND_SUBJECT):
            assert candidate is not None
            pairs[candidate].add(full)

    print('----')
    for kind, count in sorted(counts.items()):
        print(f'{count:4} {kind}')
    total = sum(len(olds) for olds in pairs.values())
    if not args.apply:
        print(
            f'(dry run: --apply would record {total} pair(s) in {len(pairs)} file(s))'
        )
        return 0
    written = sha_map.record(dict(pairs), 'recovered')
    print(f'recorded {total} pair(s); {written} map file(s) written')
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
