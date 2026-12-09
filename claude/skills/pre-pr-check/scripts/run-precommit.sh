#!/usr/bin/env bash
# run-precommit.sh — run pre-commit on the files changed on the current branch
# (merge-base TARGET..HEAD), computing the range internally so the *invocation*
# stays static and allowlistable (no inline $(...) in the typed command).
#
# Usage: run-precommit.sh [target-branch]
#   target-branch resolves the same way as collect.sh (origin/develop, else
#   origin/HEAD) when omitted.
#
# NOTE: pre-commit hooks may modify the working tree (formatters). This script
# runs them; inspect the resulting diff afterwards. Exit code is pre-commit's.

set -uo pipefail

die() { echo "run-precommit: $*" >&2; exit 2; }

git rev-parse --git-dir >/dev/null 2>&1 || die "not inside a git repository"

if ! command -v pre-commit >/dev/null 2>&1; then
	echo "run-precommit: pre-commit not installed; skipping." >&2
	exit 0
fi
if [[ ! -f .pre-commit-config.yaml ]]; then
	echo "run-precommit: no .pre-commit-config.yaml at repo root; skipping." >&2
	exit 0
fi

TARGET="${1:-}"
if [[ -z "$TARGET" ]]; then
	if git rev-parse --verify -q origin/develop >/dev/null; then
		TARGET="origin/develop"
	elif head_ref=$(git symbolic-ref -q refs/remotes/origin/HEAD); then
		TARGET="${head_ref#refs/remotes/}"
	else
		die "could not resolve a target branch; pass one explicitly."
	fi
fi
git rev-parse --verify -q "$TARGET" >/dev/null || die "target ref '$TARGET' does not exist (did you fetch?)"

BASE=$(git merge-base "$TARGET" HEAD) || die "no merge-base between '$TARGET' and HEAD"

echo "run-precommit: pre-commit --from-ref $BASE --to-ref HEAD"
exec pre-commit run --from-ref "$BASE" --to-ref HEAD
