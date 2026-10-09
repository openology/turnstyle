#!/usr/bin/env python3
"""Audit every SHA reference in a repository, by reachability and by cited date.

The sha-map tooling covers citations it can act on: ``sha-map.py repoint``
rewrites a stale citation it can follow through the map, and
``sha-map-recover-dangling.py`` pairs a dangling SHA with its successor by
content.  Both confine themselves to ``hooks.shaMapPaths``, and both are silent
about a citation they cannot fix.  Neither answers the question an audit asks:
*across the whole repository, which SHA references are stale, which are frozen,
and is every cited date right?*

So this reports rather than repairs, over every tracked file rather than the
citation paths, and makes two independent checks:

* **Reachability** -- the SHA resolves to a commit that is not an ancestor of
  the reference tip.  A frozen (``@@``) token is classified, never skipped, so
  that the report can say which stale references are deliberate.
* **Cited date** -- a citation carrying ``@<author date>`` whose date is not the
  commit's.  ``repoint`` will not follow such a citation, so one wrong digit
  makes it permanently unfollowable.  This check is the reason the script
  exists: a reachability-only pass misses it entirely, because the SHA is
  perfectly live.

``--since`` bounds the audit by ``git blame``, keeping only reference *lines*
last written inside the window.  That is what makes "the references committed in
the last 60 days" a different question from "the files touched recently".

Hex runs that are not SHAs at all -- ``20260901``, a session-id fragment, a
GitHub run id -- are reported as non-resolving rather than suppressed, because
deciding which is which needs the surrounding sentence.
"""

from __future__ import annotations

import argparse
import datetime as dt
import importlib.util
import json
import re
import subprocess
import sys
from pathlib import Path
from types import ModuleType
from typing import Any

EXCLUDE_PREFIXES = ('archive/', 'no-claude/')
LOG_PREFIXES = ('docs/user_inputs/', 'docs/sessions/')


def load_sha_map(repo: Path) -> ModuleType:
    """Imports sha-map.py, whose hyphenated name blocks a normal import.

    The citation regex is shared with it deliberately: a second copy would
    drift, and then this audit would police a different rule than the hook.
    """
    path = repo / 'bin' / 'hooks' / 'sha-map.py'
    spec = importlib.util.spec_from_file_location('sha_map', path)
    if spec is None or spec.loader is None:
        raise RuntimeError(f'cannot load {path}')
    module = importlib.util.module_from_spec(spec)
    sys.modules['sha_map'] = module  # @dataclass resolves __module__ via this
    spec.loader.exec_module(module)
    return module


class Git:
    """Read-only git, rooted at one repository."""

    def __init__(self, repo: Path) -> None:
        self.repo = repo

    def run(self, *args: str) -> str | None:
        result = subprocess.run(
            ['git', *args],
            cwd=self.repo,
            capture_output=True,
            text=True,
            errors='replace',
        )
        return result.stdout.rstrip('\n') if result.returncode == 0 else None

    def out(self, *args: str) -> str:
        return self.run(*args) or ''

    def resolve(self, token: str) -> str | None:
        return self.run('rev-parse', '-q', '--verify', f'{token}^{{commit}}')

    def is_ancestor(self, sha: str, tip: str) -> bool:
        return (
            subprocess.run(
                ['git', 'merge-base', '--is-ancestor', sha, tip],
                cwd=self.repo,
                capture_output=True,
            ).returncode
            == 0
        )


def unfrozen_token_re(sha_map: ModuleType) -> re.Pattern[str]:
    """The shared citation regex with its sigil lookbehind removed.

    sha-map.py's CITATION deliberately cannot see a frozen token.  An audit
    must see it in order to report it, so the lookbehind is dropped here and
    frozenness is decided from the two characters before the match instead.
    """
    pattern = sha_map.CITATION.pattern
    sigil_guard = f'(?<!{re.escape(sha_map.SIGIL)})'
    return re.compile(pattern.replace(sigil_guard, '', 1))


def blame_lines(git: Git, tip: str, path: str) -> dict[int, int]:
    """Maps 1-based line number to the author timestamp that last wrote it."""
    raw = git.run('blame', '--line-porcelain', tip, '--', path)
    if raw is None:
        return {}
    dates: dict[int, int] = {}
    lineno, stamp = 0, 0
    for line in raw.split('\n'):
        header = re.match(r'^[0-9a-f]{40} \d+ (\d+)', line)
        if header:
            lineno = int(header.group(1))
        elif line.startswith('author-time '):
            stamp = int(line.split(' ', 1)[1])
        elif line.startswith('\t'):
            dates[lineno] = stamp
    return dates


def audit(repo: Path, tip: str, since_days: int | None) -> list[dict[str, Any]]:
    """Returns one record per SHA reference found, classified."""
    git = Git(repo)
    sha_map = load_sha_map(repo)
    token_re = unfrozen_token_re(sha_map)
    tip_sha = git.resolve(tip)
    if tip_sha is None:
        raise SystemExit(f'cannot resolve {tip}')
    cutoff = (
        int(dt.datetime.now().timestamp()) - since_days * 86400
        if since_days is not None
        else None
    )

    verdicts: dict[str, dict[str, Any]] = {}

    def classify(token: str) -> dict[str, Any]:
        if token not in verdicts:
            full = git.resolve(token)
            if full is None:
                verdicts[token] = {'resolves': False, 'in_tip': False}
            else:
                meta = git.out('log', '-1', '--format=%aI%x00%s', full).split('\0')
                verdicts[token] = {
                    'resolves': True,
                    'in_tip': git.is_ancestor(full, tip_sha),
                    'full': full,
                    'author_date': meta[0] if meta else '',
                    'subject': meta[1] if len(meta) > 1 else '',
                }
        return verdicts[token]

    findings: list[dict[str, Any]] = []
    paths = [
        p
        for p in git.out('ls-files').split('\n')
        if p and not p.startswith(EXCLUDE_PREFIXES)
    ]
    for path in paths:
        text = git.run('show', f'{tip_sha}:{path}')
        if text is None or '\0' in text[:8000]:
            continue
        lines = text.split('\n')
        hits = [
            (n, text_line)
            for n, text_line in enumerate(lines, 1)
            if token_re.search(text_line)
        ]
        if not hits:
            continue
        dates = blame_lines(git, tip_sha, path) if cutoff is not None else {}
        for number, line in hits:
            if cutoff is not None and dates.get(number, 0) < cutoff:
                continue
            for match in token_re.finditer(line):
                token, cited = match.group(1), match.group(3)
                verdict = classify(token)
                frozen = line[: match.start(1)].endswith(sha_map.SIGIL)
                # A frozen token is not a citation, so its date is not checked:
                # the whole point of freezing is to quote a pair as it was.
                date_wrong = bool(
                    cited
                    and not frozen
                    and verdict['resolves']
                    and cited != verdict['author_date']
                )
                findings.append(
                    {
                        'path': path,
                        'line': number,
                        'token': token,
                        'cited_date': cited,
                        'frozen': frozen,
                        'is_log': path.startswith(LOG_PREFIXES),
                        'date_wrong': date_wrong,
                        'excerpt': line.strip()[:200],
                        **verdict,
                    }
                )
    return findings


def report(findings: list[dict[str, Any]]) -> None:
    """Prints the two things the audit is for, most actionable first."""
    wrong = [f for f in findings if f['date_wrong']]
    stale = [
        f for f in findings if f['resolves'] and not f['in_tip'] and not f['frozen']
    ]
    print(
        f'{len(findings)} SHA references, '
        f'{len({f["token"] for f in findings})} distinct tokens\n'
    )

    print(f'=== CITED DATE IS WRONG ({len(wrong)}) ===')
    print('repoint will not follow these; each is permanently unfollowable.')
    for f in wrong:
        print(
            f'  {f["path"]}:{f["line"]}: {f["token"]} cites '
            f'{f["cited_date"]}, actual {f["author_date"]}'
        )
    if not wrong:
        print('  none')

    print(
        f'\n=== STALE AND NOT FROZEN ({len(stale)} refs, '
        f'{len({f["token"] for f in stale})} tokens) ==='
    )
    print(
        'Resolves here but is not an ancestor of the tip.  A reference in a '
        'verbatim log\nor a historical record may be correct as it stands; '
        'read the sentence before acting.'
    )
    buckets: dict[str, list[dict[str, Any]]] = {}
    for f in stale:
        key = 'verbatim log' if f['is_log'] else f['path'].split('/')[0] + '/'
        buckets.setdefault(key, []).append(f)
    for key in sorted(buckets, key=lambda k: -len(buckets[k])):
        group = buckets[key]
        print(f'  {len(group):4d}  {key} ({len({f["token"] for f in group})} tokens)')

    counts = {
        'frozen with @@ (deliberate)': sum(1 for f in findings if f['frozen']),
        'live on the tip': sum(1 for f in findings if f['resolves'] and f['in_tip']),
        'does not resolve (often not a SHA)': sum(
            1 for f in findings if not f['resolves']
        ),
    }
    print('\n=== OTHER REFERENCES ===')
    for label, n in counts.items():
        print(f'  {n:4d}  {label}')


def main() -> int:
    parser = argparse.ArgumentParser(
        description=__doc__,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument(
        '--repo',
        type=Path,
        default=Path.cwd(),
        help='repository to audit (default: cwd)',
    )
    parser.add_argument(
        '--tip', default='HEAD', help='reference tip for reachability (default: HEAD)'
    )
    parser.add_argument(
        '--since-days',
        type=int,
        default=None,
        help='keep only reference lines blamed within N days',
    )
    parser.add_argument(
        '--json',
        type=Path,
        default=None,
        help='also write the full findings to this file',
    )
    args = parser.parse_args()

    findings = audit(args.repo.resolve(), args.tip, args.since_days)
    report(findings)
    if args.json:
        args.json.write_text(json.dumps(findings, indent=1))
        print(f'\nfull findings written to {args.json}')
    return 1 if any(f['date_wrong'] for f in findings) else 0


if __name__ == '__main__':
    sys.exit(main())
