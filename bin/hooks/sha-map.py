#!/usr/bin/env python3
"""Record commit rewrites in a per-repository ``sha-map`` branch.

A SHA written into a document rots the moment the commit it names is rewritten
-- cherry-picked to ``main``, rebased, amended -- because the rewrite mints a new
SHA and the old one stops resolving.  This hook records every such rewrite, so a
stale SHA can be followed to its successor.

THE MAP
-------
An orphan branch, ``refs/heads/sha-map``, holding one file per rewritten commit
at ``<hh>/<new-sha>`` (256-way fanout on the first two hex digits).  The body is
the SHA(s) the commit was rewritten *from*, one per line, sorted: ordinarily
exactly one, several only when commits were squashed.  Nothing else goes in the
body, so two machines that somehow create the same commit write byte-identical
files and never conflict; who recorded it and when live in the map commit's
message instead.  A file is written once, by the machine that created the
commit, and is never rewritten -- a commit that is rewritten again gets a file
of its own, and a lookup follows the chain.  Nothing is ever deleted.

The branch is written with plumbing alone: a temporary index, ``write-tree``,
``commit-tree`` and ``update-ref`` with the expected old value.  No worktree is
involved, and that compare-and-swap is the only lock needed -- across the
worktrees of one repository and, through the remote, across machines.

WHERE THE PAIRS COME FROM
-------------------------
* ``post-commit``: when ``.git/CHERRY_PICK_HEAD`` exists, the commit just made
  is a cherry-pick of the SHA it names.  Git sets it for ``git cherry-pick`` and
  for every commit a rebase replays.
* ``post-rewrite``: ``git commit --amend`` and ``git rebase`` deliver
  ``<old> <new>`` pairs on stdin.  A rebase therefore reaches both hooks; the
  writes are idempotent, so the second finds nothing to do.

``git cherry-pick`` fires no other hook -- in particular not ``post-rewrite`` --
and a later rebase does not report the commits it drops as already upstream, so
the pair has to be captured when the cherry-pick creates the commit.

CONFIGURATION (git config, per repository)
------------------------------------------
* ``hooks.shaMap``           ``false`` disables recording.  Default: true.
* ``hooks.shaMapRemote``     Remote the branch is published to by ``sync``.
                             Unset: the map is kept locally and a warning
                             says so whenever something is recorded.
* ``hooks.shaMapRemoteRef``  Ref on that remote.  Default ``refs/heads/sha-map``;
                             set e.g. ``refs/heads/sha-map/<project>`` when one
                             private repository holds several projects' maps.

``sync`` fetches the remote ref, replays any local-only map commits on top of
it (they only ever add files, so this cannot conflict unless the same file was
created with different bodies on two machines, which is refused), and pushes
fast-forward.  It never blocks the operation that invoked it.

REPOINTING CITATIONS
--------------------
``repoint`` runs from ``pre-push`` with git's ref list on stdin, or by hand as
``repoint --head [--dry-run]``.  It scans the citation files --
``hooks.shaMapPaths``, default the TODO file, the resolved-TODO file and
``docs/designators/`` -- for commit SHAs no longer reachable from the tip being
pushed, follows each through the map (chains included) to a successor that is,
and rewrites the citation as ``<sha7> @<author date>``.  A citation that already
carries a date must match the successor's author date, or it is left alone and
reported; one with a date but no map entry is looked up by that date instead.
A citation prefixed with ``@@`` is frozen and never followed, nor are files
with uncommitted changes, nor a SHA in the ``<new>|<old>|`` re-designation
form.  The ``@@`` sigil freezes one token, so a line may hold a frozen
historical SHA and a live citation that still tracks; it replaces the retired
``sha-map:verbatim`` line marker, which could only freeze the whole line.

What happens to a stale citation depends on whether it can be fixed safely:

* **The pushed ref names this checkout** -- the checked-out branch's own
  refname, the literal ``HEAD`` as in ``git push origin HEAD:main``, or the
  checkout's SHA as in ``git push origin <sha>:main``.  The files are read from
  the working tree, rewritten and committed, and the push is stopped so that it
  can be re-issued with the fix included.  After the SHA spelling the re-issued
  command has to name ``HEAD`` or the new commit, since the fix sits on top of
  the SHA that was named.
* **Anything else** -- a branch checked out in another worktree, or none -- is
  **audited read-only**, the files being read from the pushed tip itself rather
  than from the working tree.  Nothing is written and nothing is printed when
  the citations are clean; when any is stale the push is stopped and the
  offending citations are named, with the place to fix them.  A branch that
  merely happens to sit on the same commit as this checkout is audited too, not
  written: a fix committed here would land on this branch, never on that one.

That split is not merely caution.  Which successor a citation resolves to is a
function of the tip it is measured against, so a rewrite computed for one
history and committed onto another can leave a citation naming a commit that
the receiving branch has itself already superseded.  Writing only where the tip
and the checkout are the same commit is what makes that impossible.
"""

from __future__ import annotations

import os
import re
import socket
import subprocess
import sys
import tempfile
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

MAP_REF = 'refs/heads/sha-map'
KEY_ENABLED = 'hooks.shaMap'
KEY_REMOTE = 'hooks.shaMapRemote'
KEY_REMOTE_REF = 'hooks.shaMapRemoteRef'
DEFAULT_REMOTE_REF = 'refs/heads/sha-map'
ZERO = '0' * 40
MAX_ATTEMPTS = 5
NETWORK_TIMEOUT = 30
SYNC_GUARD = 'SHA_MAP_SYNCING'
NESTED_GUARD = 'SHA_MAP_NESTED'
KEY_PATHS = 'hooks.shaMapPaths'
DEFAULT_PATHS = (
    'docs/TODO.md docs/Resolved-todos.md docs/designators TODO.md Resolved-todos.md'
)
# Prefixing a citation with this freezes that one token: the SHA is quoted
# deliberately -- a worked example, or a record of what a rotted SHA used to be
# -- so following it to a successor would destroy the very thing it records.
# It replaces the retired `sha-map:verbatim`, which could only freeze a whole
# line and so forced the live citations sharing that line to go stale with it.
SIGIL = '@@'
AUTHOR_DATE = r'\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d[+-]\d\d:\d\d'
# A hex run of 7-40 that is not part of a longer word, a path, a UUID or the
# <new>|<old>| re-designation form, and is not frozen by a preceding SIGIL,
# with an optional " @<author date>" suffix.
CITATION = re.compile(
    rf'(?<!{re.escape(SIGIL)})'
    rf'(?<![0-9A-Za-z_/\-|])([0-9a-f]{{7,40}})(?![0-9A-Za-z_\-|])( @({AUTHOR_DATE}))?'
)
MESSAGE_LINES = 40


class GitError(Exception):
    """A git command failed."""


def git(*args: str, input: str | None = None, env: dict[str, str] | None = None) -> str:
    """Runs git and returns its standard output, raising GitError on failure."""
    result = subprocess.run(
        ['git', *args], input=input, capture_output=True, text=True, env=env
    )
    if result.returncode != 0:
        detail = result.stderr.strip() or f'exit status {result.returncode}'
        raise GitError(f'git {" ".join(args)}: {detail}')
    return result.stdout.rstrip('\n')


def git_maybe(*args: str) -> str | None:
    """Runs git and returns its standard output, or None if it failed."""
    result = subprocess.run(['git', *args], capture_output=True, text=True)
    return result.stdout.rstrip('\n') if result.returncode == 0 else None


def warn(message: str) -> None:
    print(f'sha-map: {message}', file=sys.stderr)


def config(key: str, default: str | None = None) -> str | None:
    value = git_maybe('config', '--get', key)
    return default if value is None else value


def enabled() -> bool:
    return git_maybe('config', '--type=bool', '--get', KEY_ENABLED) != 'false'


def git_path(name: str) -> Path:
    """Returns the path of a per-worktree git state file such as CHERRY_PICK_HEAD."""
    return Path(git('rev-parse', '--git-path', name))


def map_tip() -> str | None:
    return git_maybe('rev-parse', '-q', '--verify', f'{MAP_REF}^{{commit}}')


def map_path(sha: str) -> str:
    return f'{sha[:2]}/{sha}'


def blob_at(tip: str | None, path: str) -> str | None:
    """Returns the blob id of `path` in the map commit `tip`, or None if absent."""
    if tip is None:
        return None
    return git_maybe('rev-parse', '-q', '--verify', f'{tip}:{path}')


def body_at(tip: str | None, path: str) -> set[str]:
    """Returns the SHAs listed in the map file at `path`, or an empty set."""
    blob = blob_at(tip, path)
    if blob is None:
        return set()
    return set(git('cat-file', '-p', blob).split())


def write_tree(base: str | None, blobs: dict[str, str]) -> str:
    """Returns the id of `base`'s tree with `blobs` (path -> blob id) added.

    Built in a throwaway index so neither the working tree nor the real index
    is touched; the map branch is never checked out.
    """
    common_dir = Path(git('rev-parse', '--git-common-dir'))
    fd, index = tempfile.mkstemp(prefix='sha-map-', dir=common_dir)
    os.close(fd)
    os.unlink(index)  # read-tree creates it; an empty file would be corrupt
    env = {**os.environ, 'GIT_INDEX_FILE': index}
    try:
        if base is None:
            git('read-tree', '--empty', env=env)
        else:
            git('read-tree', base, env=env)
        for path, blob in blobs.items():
            git(
                'update-index', '--add', '--cacheinfo', f'100644,{blob},{path}', env=env
            )
        return git('write-tree', env=env)
    finally:
        Path(index).unlink(missing_ok=True)


def commit_on_map(
    base: str | None, blobs: dict[str, str], message: str, expected: str | None
) -> str:
    """Commits `blobs` on top of `base` and moves the map ref there.

    The ref move is a compare-and-swap against `expected`, so a concurrent
    writer -- another worktree's hook, say -- makes it fail rather than be
    overwritten; callers retry from a fresh read.
    """
    tree = write_tree(base, blobs)
    parents = [] if base is None else ['-p', base]
    commit = git('commit-tree', tree, *parents, '-m', message)
    git('update-ref', MAP_REF, commit, expected or ZERO)
    return commit


def describe(new: str, olds: set[str]) -> str:
    return f'{new[:7]} FKA {" ".join(old[:7] for old in sorted(olds))}'


def record(pairs: dict[str, set[str]], op: str) -> int:
    """Records `pairs` (new SHA -> former SHAs) and returns how many files changed.

    Idempotent: a former SHA already listed for a commit is not written again,
    and a call that adds nothing makes no commit.
    """
    host = socket.gethostname()
    last_error: GitError | None = None
    for _ in range(MAX_ATTEMPTS):
        tip = map_tip()
        blobs: dict[str, str] = {}
        lines: list[str] = []
        for new, olds in sorted(pairs.items()):
            path = map_path(new)
            existing = body_at(tip, path)
            merged = existing | olds
            if merged == existing:
                continue
            body = '\n'.join(sorted(merged)) + '\n'
            blobs[path] = git('hash-object', '-w', '--stdin', input=body)
            lines.append(describe(new, olds))
        if not blobs:
            return 0
        if len(lines) == 1:
            message = f'Record {lines[0]} ({op}) on {host}'
        else:
            message = f'Record {len(lines)} rewrites ({op}) on {host}\n\n' + '\n'.join(
                lines
            )
        try:
            commit_on_map(tip, blobs, message, tip)
            return len(blobs)
        except GitError as error:  # the ref moved under us; re-read and retry
            last_error = error
    raise GitError(
        f'could not update {MAP_REF} after {MAX_ATTEMPTS} attempts: {last_error}'
    )


def warn_if_unpublished(count: int) -> None:
    if config(KEY_REMOTE):
        return
    warn(
        f'{count} rewrite(s) recorded on {MAP_REF} locally only; set {KEY_REMOTE} '
        f'(and optionally {KEY_REMOTE_REF}) to publish the map, '
        f'or {KEY_ENABLED}=false to stop recording'
    )


def record_commit() -> None:
    """post-commit: records the commit just made if it is a cherry-pick."""
    cherry_pick_head = git_path('CHERRY_PICK_HEAD')
    if not cherry_pick_head.is_file():
        return
    old = cherry_pick_head.read_text().strip()
    new = git('rev-parse', 'HEAD')
    if old == new:
        return
    in_rebase = any(git_path(d).exists() for d in ('rebase-merge', 'rebase-apply'))
    count = record({new: {old}}, 'rebase' if in_rebase else 'cherry-pick')
    # A rebase fires this once per replayed commit; post-rewrite warns once for
    # the whole batch instead.
    if count and not in_rebase:
        warn_if_unpublished(count)


def record_rewrite(kind: str) -> None:
    """post-rewrite: records the `<old> <new>` pairs git supplies on stdin."""
    pairs: dict[str, set[str]] = {}
    for line in sys.stdin:
        fields = line.split()
        if len(fields) >= 2 and fields[0] != fields[1]:
            pairs.setdefault(fields[1], set()).add(fields[0])
    if not pairs:
        return
    count = record(pairs, kind)
    if count:
        warn_if_unpublished(count)


def is_ancestor(older: str, newer: str) -> bool:
    return (
        subprocess.run(
            ['git', 'merge-base', '--is-ancestor', older, newer], capture_output=True
        ).returncode
        == 0
    )


def fetch_remote_tip(remote: str, remote_ref: str) -> str | None:
    """Fetches the map ref from `remote`; None when the remote has none yet."""
    result = subprocess.run(
        ['git', 'fetch', '--quiet', remote, remote_ref],
        capture_output=True,
        text=True,
        timeout=NETWORK_TIMEOUT,
    )
    if result.returncode != 0:
        if "couldn't find remote ref" in result.stderr:
            return None
        raise GitError(f'fetch from {remote}: {result.stderr.strip()}')
    return git('rev-parse', 'FETCH_HEAD')


def replay(base: str, local: str) -> str:
    """Re-creates the map commits in `base..local` on top of `base`.

    Every map commit only adds files, so this is a cherry-pick that cannot
    conflict -- except when both sides created the same file with different
    bodies, which is refused rather than guessed at.
    """
    tip = base
    for commit in git('rev-list', '--reverse', f'{base}..{local}').split():
        blobs: dict[str, str] = {}
        paths = git(
            'diff-tree',
            '--no-commit-id',
            '--name-only',
            '-r',
            '--diff-filter=AM',
            commit,
        ).split()
        for path in paths:
            blob = git('rev-parse', f'{commit}:{path}')
            existing = blob_at(tip, path)
            if existing == blob:
                continue
            if existing is not None:
                raise GitError(
                    f'{path} was created with different contents here and on the '
                    f'remote ({blob[:7]} vs {existing[:7]}); leaving both as they are'
                )
            blobs[path] = blob
        if blobs:
            message = git('log', '-1', '--format=%B', commit)
            tip = git('commit-tree', write_tree(tip, blobs), '-p', tip, '-m', message)
    return tip


def sync() -> None:
    """Brings the local map and the configured remote's copy into agreement."""
    if os.environ.get(SYNC_GUARD) or os.environ.get(NESTED_GUARD):
        return  # this is the push that sync or repoint itself issues
    remote = config(KEY_REMOTE)
    if not remote:
        if map_tip() is not None:
            count = git('rev-list', '--count', MAP_REF)
            warn(
                f'{count} map commit(s) on {MAP_REF} are local only; '
                f'set {KEY_REMOTE} to publish them'
            )
        return
    remote_ref = config(KEY_REMOTE_REF, DEFAULT_REMOTE_REF)
    assert remote_ref is not None
    last_error = ''
    for _ in range(MAX_ATTEMPTS):
        try:
            remote_tip = fetch_remote_tip(remote, remote_ref)
            local = map_tip()
            if local is None and remote_tip is None:
                return
            if local is None:
                git('update-ref', MAP_REF, remote_tip, ZERO)
                return
            if remote_tip is not None and remote_tip != local:
                if is_ancestor(local, remote_tip):
                    git('update-ref', MAP_REF, remote_tip, local)
                    return
                if not is_ancestor(remote_tip, local):
                    replayed = replay(remote_tip, local)
                    git('update-ref', MAP_REF, replayed, local)
                    local = replayed
            if remote_tip == local:
                return
            push = subprocess.run(
                ['git', 'push', '--quiet', remote, f'{MAP_REF}:{remote_ref}'],
                env={**os.environ, SYNC_GUARD: '1'},
                capture_output=True,
                text=True,
                timeout=NETWORK_TIMEOUT,
            )
            if push.returncode == 0:
                return
            last_error = push.stderr.strip()  # most likely a race; refetch and retry
        except GitError as error:
            last_error = str(error)
            if 'different contents' in last_error:
                break
    warn(f'could not publish {MAP_REF} to {remote} {remote_ref}: {last_error}')


@dataclass
class Change:
    path: Path
    line: int
    old: str
    new: str
    how: str


def load_map() -> dict[str, list[str]]:
    """Returns former SHA -> successor SHAs for every file on the map branch."""
    tip = map_tip()
    if tip is None:
        return {}
    paths = git('ls-tree', '-r', '--name-only', tip).split()
    if not paths:
        return {}
    batch = subprocess.run(
        ['git', 'cat-file', '--batch'],
        input=''.join(f'{tip}:{path}\n' for path in paths).encode(),
        capture_output=True,
        check=True,
    ).stdout
    successors: dict[str, list[str]] = {}
    pos = 0
    for path in paths:
        end = batch.index(b'\n', pos)
        size = int(batch[pos:end].split()[2])
        body = batch[end + 1 : end + 1 + size].decode()
        pos = end + 1 + size + 1
        new = path.split('/')[1]
        for old in body.split():
            successors.setdefault(old, []).append(new)
    return successors


def follow(
    token: str,
    successors: dict[str, list[str]],
    is_live: Callable[[str], bool],
    seen: set[str] | None = None,
) -> str | None:
    """Follows `token` through the map, chains included, to a live successor."""
    seen = set() if seen is None else seen
    for old, news in successors.items():
        if not old.startswith(token) or old in seen:
            continue
        seen.add(old)
        for new in news:
            if is_live(new):
                return new
        for new in news:
            found = follow(new, successors, is_live, seen)
            if found is not None:
                return found
    return None


def citation_files() -> list[Path]:
    spec = config(KEY_PATHS, DEFAULT_PATHS)
    assert spec is not None
    tracked = git('ls-files', '--', *spec.split()).split('\n')
    return [Path(p) for p in sorted(tracked) if p]


def citation_files_at(tip: str) -> list[Path]:
    """Returns the citation files present in `tip`, by the same path spec."""
    spec = config(KEY_PATHS, DEFAULT_PATHS)
    assert spec is not None
    wanted = [entry.rstrip('/') for entry in spec.split()]
    listed = git('ls-tree', '-r', '--name-only', tip).split('\n')
    return [
        Path(path)
        for path in sorted(listed)
        if path and any(path == w or path.startswith(f'{w}/') for w in wanted)
    ]


def sources_at(tip: str) -> dict[Path, str]:
    """Returns each citation file's text as committed in `tip`."""
    return {path: git('show', f'{tip}:{path}') for path in citation_files_at(tip)}


def sources_in_worktree() -> dict[Path, str]:
    """Returns each citation file's working-tree text, skipping dirty ones."""
    sources: dict[Path, str] = {}
    for path in citation_files():
        if has_uncommitted_changes(path):
            warn(f'{path} has uncommitted changes; its citations were not repointed')
            continue
        sources[path] = path.read_text()
    return sources


def worktree_for(ref: str, tip: str) -> Path | None:
    """Returns the worktree holding `ref`, or failing that one sitting on `tip`.

    The second test is what finds the worktree for `HEAD:main` and `<sha>:main`,
    where the pushed ref names no branch at all.
    """
    root: Path | None = None
    by_head: Path | None = None
    for line in git('worktree', 'list', '--porcelain').splitlines():
        if line.startswith('worktree '):
            root = Path(line.split(' ', 1)[1])
        elif line.startswith('HEAD ') and line.split(' ', 1)[1] == tip:
            by_head = by_head or root
        elif line.startswith('branch ') and line.split(' ', 1)[1] == ref:
            return root
    return by_head


def has_uncommitted_changes(path: Path) -> bool:
    return (
        subprocess.run(
            ['git', 'diff', '--quiet', 'HEAD', '--', str(path)], capture_output=True
        ).returncode
        != 0
    )


def scan(tip: str, sources: dict[Path, str]) -> tuple[list[Change], dict[Path, str]]:
    """Returns the citations in `sources` stale relative to `tip`, and the new text.

    `sources` maps each citation file to the text to examine, so one scanner
    serves both the working tree and a pushed tip's own blobs.
    """
    successors = load_map()
    live_cache: dict[str, bool] = {}
    resolved_cache: dict[str, str | None] = {}
    by_date: dict[str, list[str]] = {}

    def is_live(sha: str) -> bool:
        if sha not in live_cache:
            live_cache[sha] = is_ancestor(sha, tip)
        return live_cache[sha]

    def resolve(token: str) -> str | None:
        if token not in resolved_cache:
            resolved_cache[token] = git_maybe(
                'rev-parse', '-q', '--verify', f'{token}^{{commit}}'
            )
        return resolved_cache[token]

    def commits_with_author_date(date: str) -> list[str]:
        if not by_date:
            for line in git('log', '--all', '--format=%H %aI').splitlines():
                sha, when = line.split()
                by_date.setdefault(when, []).append(sha)
        return by_date.get(date, [])

    changes: list[Change] = []
    contents: dict[Path, str] = {}

    def rewrite_line(path: Path, number: int, line: str) -> str:
        def replace(match: re.Match[str]) -> str:
            token, date = match.group(1), match.group(3)
            full = resolve(token)
            if full is not None and is_live(full):
                return match.group(0)
            new = follow(token, successors, is_live)
            how = 'map'
            if new is None and date:
                live = [c for c in commits_with_author_date(date) if is_live(c)]
                if len(live) == 1:
                    new, how = live[0], 'author date'
            if new is None:
                return match.group(0)
            new_date = git('log', '-1', '--format=%aI', new)
            if date and date != new_date:
                warn(
                    f'{path}:{number}: {token} maps to {new[:7]}, whose author '
                    f'date {new_date} is not the cited {date}; left alone'
                )
                return match.group(0)
            changes.append(Change(path, number, token, new[:7], how))
            return f'{new[:7]} @{new_date}'

        return CITATION.sub(replace, line)

    for path, text in sources.items():
        lines = text.split('\n')
        for number, line in enumerate(lines, 1):
            lines[number - 1] = rewrite_line(path, number, line)
        new_text = '\n'.join(lines)
        if new_text != text:
            contents[path] = new_text
    return changes, contents


def repoint_files(tip: str) -> tuple[list[Change], dict[Path, str]]:
    """Returns the working tree's citations stale relative to `tip`."""
    return scan(tip, sources_in_worktree())


def describe_ref(ref: str) -> str:
    """Names a pushed ref for a message; `HEAD` and a bare SHA both arrive here."""
    if re.fullmatch(r'[0-9a-f]{40}', ref):
        return f'pushed commit {ref[:7]}'
    return f'pushed ref {ref}'


def show(lines: list[str]) -> None:
    """Warns each line, capped so a large sweep does not bury the summary."""
    for line in lines[:MESSAGE_LINES]:
        warn(f'  {line}')
    if len(lines) > MESSAGE_LINES:
        warn(f'  ... and {len(lines) - MESSAGE_LINES} more')


def remedy(ref: str, tip: str) -> str:
    """Says where the citations in `ref` can actually be repointed."""
    script = Path(__file__).resolve()
    worktree = worktree_for(ref, tip)
    if worktree is not None:
        return f'cd {worktree} && {script} repoint --head'
    if ref.startswith('refs/heads/'):
        return f'check out {ref[len("refs/heads/") :]} in a worktree, then {script} repoint --head'
    return f'check out {tip[:7]} in a worktree, then {script} repoint --head'


def names_checkout(ref: str, tip: str, current: str | None, head: str) -> bool:
    """Reports whether a pushed ref is just another spelling of this checkout.

    Three spellings reach the same commit: the checked-out branch's own
    refname, the literal ``HEAD``, and the commit's SHA.  A *different* branch
    that merely happens to sit on the same commit is excluded, because a fix
    committed here lands on this branch and never on that one, so pushing it
    again would find the same citations stale all over again.
    """
    if ref == current:
        return True
    spells_a_commit = ref == 'HEAD' or re.fullmatch(r'[0-9a-f]{40}', ref)
    return tip == head and bool(spells_a_commit)


def audit(ref: str, tip: str, dry_run: bool) -> None:
    """Reports, without writing, the stale citations in a ref that is not HEAD.

    The files are read from `tip` itself, never from the working tree: a
    rewrite computed against one history must not be committed onto another.
    """
    changes, _ = scan(tip, sources_at(tip))
    if not changes:
        return  # clean: say nothing at all
    warn(f'{describe_ref(ref)} carries {len(changes)} stale commit citation(s):')
    show([f'{c.path}:{c.line}: {c.old} -> {c.new} ({c.how})' for c in changes])
    warn('repoint them where that commit is checked out, then push again:')
    warn(f'  {remedy(ref, tip)}')
    if not dry_run:
        sys.exit(1)


def repoint_checkout(ref: str, tip: str, dry_run: bool, by_hand: bool) -> None:
    """Rewrites and commits the working tree's stale citations, then stops the push."""
    changes, contents = scan(tip, sources_in_worktree())
    if not changes:
        return
    lines = [f'{c.path}:{c.line}: {c.old} -> {c.new} ({c.how})' for c in changes]
    if dry_run:
        print(f'would repoint {len(changes)} citation(s) relative to {ref}:')
        print('\n'.join(f'  {line}' for line in lines))
        return
    for path, text in contents.items():
        path.write_text(text)
    shown = lines[:MESSAGE_LINES]
    if len(lines) > MESSAGE_LINES:
        shown.append(f'... and {len(lines) - MESSAGE_LINES} more')
    message = (
        f'Repoint {len(changes)} stale commit citation(s) from the sha-map\n\n'
        + '\n'.join(shown)
    )
    commit = subprocess.run(
        ['git', 'commit', '--only', *map(str, contents), '-m', message],
        env={**os.environ, NESTED_GUARD: '1'},
        capture_output=True,
        text=True,
    )
    if commit.returncode != 0:
        warn(
            f'rewrote {len(changes)} citation(s) in {len(contents)} file(s) but '
            f'the commit failed; commit them yourself:\n{commit.stderr.strip()}'
        )
        sys.exit(1)
    done = (
        f'repointed {len(changes)} stale citation(s) in {len(contents)} file(s) '
        f'and committed {git("rev-parse", "--short", "HEAD")}'
    )
    if by_hand:
        warn(done)
        return
    again = 'push again'
    if re.fullmatch(r'[0-9a-f]{40}', ref):
        # The command named a SHA, and the fix is a commit on top of it, so
        # re-issuing it verbatim would push the unfixed commit once more.
        again = (
            f'push again naming HEAD or the new commit '
            f'{git("rev-parse", "--short", "HEAD")}, since {ref[:7]} does not '
            f'carry the fix'
        )
    warn(f'{done}; this push was stopped so that the fix is included -- {again}')
    sys.exit(1)


def repoint(args: list[str]) -> None:
    """pre-push, or `--head` by hand: fix the checkout's citations, audit the rest."""
    if os.environ.get(NESTED_GUARD):
        return  # a push issued by the commit this very command made
    dry_run = '--dry-run' in args
    if '--head' in args:
        repoint_checkout('HEAD', git('rev-parse', 'HEAD'), dry_run, by_hand=True)
        return
    # pre-push supplies "<local ref> <local sha> <remote ref> <remote sha>" per
    # ref.  The local ref is a full refname for `git push <branch>`, the literal
    # "HEAD" for `git push HEAD:main`, and the 40-hex sha for `git push <sha>:main`.
    current = git_maybe('symbolic-ref', '-q', 'HEAD')
    head = git('rev-parse', 'HEAD')
    for entry in sys.stdin.read().splitlines():
        fields = entry.split()
        if len(fields) < 4 or fields[1] == ZERO:
            continue  # nothing to push, or a branch deletion
        ref, tip = fields[0], fields[1]
        if names_checkout(ref, tip, current, head):
            repoint_checkout(ref, tip, dry_run, by_hand=False)
        else:
            audit(ref, tip, dry_run)


COMMANDS = {
    'record-commit': lambda args: record_commit(),
    'record-rewrite': lambda args: record_rewrite(args[0] if args else 'rewrite'),
    'sync': lambda args: sync(),
    'repoint': repoint,
}


def main(argv: list[str]) -> int:
    if len(argv) < 2 or argv[1] not in COMMANDS:
        print(
            f'usage: {Path(argv[0]).name} {{{"|".join(COMMANDS)}}} '
            '[--head] [--dry-run]',
            file=sys.stderr,
        )
        return 2
    if not enabled():
        return 0
    try:
        COMMANDS[argv[1]](argv[2:])
    except (GitError, subprocess.TimeoutExpired, OSError) as error:
        # A hook must never fail the operation it observes.
        warn(f'{argv[1]} failed: {error}')
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv))
