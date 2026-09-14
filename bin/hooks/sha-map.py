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
"""

from __future__ import annotations

import os
import socket
import subprocess
import sys
import tempfile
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
    if os.environ.get(SYNC_GUARD):
        return  # this is the push that sync itself issues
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


COMMANDS = {
    'record-commit': lambda args: record_commit(),
    'record-rewrite': lambda args: record_rewrite(args[0] if args else 'rewrite'),
    'sync': lambda args: sync(),
}


def main(argv: list[str]) -> int:
    if len(argv) < 2 or argv[1] not in COMMANDS:
        print(f'usage: {Path(argv[0]).name} {{{"|".join(COMMANDS)}}}', file=sys.stderr)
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
