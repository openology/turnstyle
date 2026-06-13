#!/usr/bin/env bash
# branch-stats.sh — deterministic pre-PR facts for the current branch.
#
# Computes, against a target branch:
#   - the resolved target ref and merge-base
#   - whether HEAD merges cleanly into the target (in-memory, no working-tree changes)
#   - lines changed on the branch (added/deleted), split into "code" vs
#     "generated/vendored" so thresholds aren't skewed by lockfiles etc.
#   - the list of files changed on the branch (for pre-commit scoping)
#   - the commits on the branch
#
# Usage: branch-stats.sh [target-branch]
#   target-branch: optional. If omitted, resolves in this order:
#     1. origin/develop (if it exists)
#     2. origin's default branch (origin/HEAD)
#
# This script only reads git state and prints a report; it never mutates the
# repo. Output is grouped under clearly labelled "## SECTION" headers so the
# calling agent can parse it.

set -uo pipefail

# --- Patterns treated as generated/vendored (excluded from the code line count).
# Extend per-project as needed. Matched against the path with `git diff`'s
# pathspec ":(exclude)" syntax.
EXCLUDE_GLOBS=(
	':(exclude)**/package-lock.json'
	':(exclude)**/pnpm-lock.yaml'
	':(exclude)**/yarn.lock'
	':(exclude)**/Cargo.lock'
	':(exclude)**/poetry.lock'
	':(exclude)**/go.sum'
	':(exclude)**/*.min.js'
	':(exclude)**/*.min.css'
	':(exclude)**/vendor/**'
	':(exclude)**/node_modules/**'
	':(exclude)**/dist/**'
	':(exclude)**/build/**'
	':(exclude)**/*.snap'
	':(exclude)**/*.lock'
)

die() { echo "branch-stats: $*" >&2; exit 2; }

git rev-parse --git-dir >/dev/null 2>&1 || die "not inside a git repository"

# --- Fetch so comparisons aren't stale -------------------------------------
# Done inside the script so the skill needs only ONE allowlisted command (no
# separate, un-allowlisted `git fetch`). Skip with --no-fetch / PREPR_NO_FETCH=1,
# or when there's no 'origin' remote. Fetch failure is non-fatal (offline, etc.).
if [[ "${1:-}" == "--no-fetch" ]]; then
	shift
elif [[ -n "${PREPR_NO_FETCH:-}" ]]; then
	:
elif git remote get-url origin >/dev/null 2>&1; then
	git fetch --quiet origin 2>/dev/null || echo "branch-stats: warning: git fetch origin failed (continuing with cached refs)" >&2
fi

# --- Resolve target branch -------------------------------------------------
TARGET="${1:-}"
if [[ -z "$TARGET" ]]; then
	if git rev-parse --verify -q origin/develop >/dev/null; then
		TARGET="origin/develop"
	elif head_ref=$(git symbolic-ref -q refs/remotes/origin/HEAD); then
		TARGET="${head_ref#refs/remotes/}"
	else
		die "could not resolve a target branch (no origin/develop, no origin/HEAD). Pass one explicitly."
	fi
fi

git rev-parse --verify -q "$TARGET" >/dev/null || die "target ref '$TARGET' does not exist (did you fetch?)"

HEAD_REF=$(git rev-parse --abbrev-ref HEAD)
BASE=$(git merge-base "$TARGET" HEAD) || die "no merge-base between '$TARGET' and HEAD"

echo "## TARGET"
echo "target_ref=$TARGET"
echo "head_branch=$HEAD_REF"
echo "merge_base=$BASE"
echo "target_tip=$(git rev-parse "$TARGET")"
echo "behind_count=$(git rev-list --count "${BASE}..${TARGET}")"
echo "ahead_count=$(git rev-list --count "${BASE}..HEAD")"
echo

# --- Merge cleanliness (in-memory, no working-tree mutation) ---------------
echo "## MERGE"
merge_out=$(git merge-tree --write-tree --name-only "$TARGET" HEAD 2>/dev/null)
merge_rc=$?
if [[ $merge_rc -eq 0 ]]; then
	echo "clean=yes"
else
	echo "clean=no"
	echo "conflicts:"
	# With a conflict, output is: <tree-oid>\n<conflicted paths...>\n\n<messages>
	# Drop the first line (tree oid) and print the conflicted path list.
	echo "$merge_out" | tail -n +2 | sed '/^$/q' | sed '/^$/d' | sed 's/^/  - /'
fi
echo

# --- Line stats on the branch ----------------------------------------------
echo "## LINES"
read -r code_add code_del < <(
	git diff --numstat "$BASE" HEAD -- . "${EXCLUDE_GLOBS[@]}" \
		| awk '{a+=$1; d+=$2} END {printf "%d %d", a+0, d+0}'
)
read -r all_add all_del < <(
	git diff --numstat "$BASE" HEAD \
		| awk '{a+=$1; d+=$2} END {printf "%d %d", a+0, d+0}'
)
echo "code_added=$code_add"
echo "code_deleted=$code_del"
echo "code_total=$((code_add + code_del))"
echo "all_added=$all_add"
echo "all_deleted=$all_del"
echo "all_total=$((all_add + all_del))"
echo

# --- Files changed (for pre-commit scoping; excludes deletions) ------------
echo "## FILES"
git diff --name-only --diff-filter=d "$BASE" HEAD
echo

# --- Per-file numstat (for spotting which files dominate the diff) ---------
echo "## NUMSTAT"
git diff --numstat "$BASE" HEAD
echo

# --- Commits on the branch -------------------------------------------------
echo "## COMMITS"
git log --no-merges --pretty=format:'%h %s' "${BASE}..HEAD"
echo
echo

echo "## MERGE_COMMITS"
git log --merges --pretty=format:'%h %s' "${BASE}..HEAD"
echo
echo

# --- Unfinished-work markers ADDED by the branch ---------------------------
# Parse the unified diff, tracking new-file line numbers, and emit only ADDED
# ('+') lines so we report what THIS branch introduced, not pre-existing markers.
# Output as  path:newline: text  for actionable file:line references.
MARKER_RE='TODO|FIXME|XXX|HACK|\bWIP\b|\bdebugger\b|breakpoint\(|console\.log|[^A-Za-z]dbg!'
echo "## MARKERS"
git diff --no-color "$BASE" HEAD -- . "${EXCLUDE_GLOBS[@]}" \
	| awk '
		/^\+\+\+ / { f=$2; sub(/^b\//,"",f); next }
		/^@@/      { if (match($0,/\+[0-9]+/)) ln=substr($0,RSTART+1,RLENGTH-1)+0; next }
		/^\+/      { print f ":" ln ": " substr($0,2); ln++; next }
		/^-/       { next }
		/^ /       { ln++; next }
	' \
	| grep -iE "$MARKER_RE" \
	| grep -v '/dev/null' \
	| head -60
echo

# --- Commented-out CODE added by the branch --------------------------------
# Heuristic: ADDED lines whose first non-space is a comment leader (// # -- ;)
# AND whose remainder looks like code (contains a code-ish token), excluding
# lines that are clearly prose markers (TODO/NOTE/etc., already covered above).
echo "## COMMENTED_CODE"
git diff --no-color "$BASE" HEAD -- . "${EXCLUDE_GLOBS[@]}" \
	| awk '
		/^\+\+\+ / { f=$2; sub(/^b\//,"",f); next }
		/^@@/      { if (match($0,/\+[0-9]+/)) ln=substr($0,RSTART+1,RLENGTH-1)+0; next }
		/^\+/      { print f ":" ln ": " substr($0,2); ln++; next }
		/^-/       { next }
		/^ /       { ln++; next }
	' \
	| grep -E ':[[:space:]]*((//|#|--)|[[:space:]]\*)[[:space:]]*[A-Za-z_].*[;{}()=]' \
	| grep -ivE 'TODO|FIXME|XXX|HACK|NOTE:|SPDX|shellcheck|eslint|pylint|noqa|type:|pragma' \
	| head -40
echo

echo "## SUMMARY"
echo "marker_count=$(git diff --no-color "$BASE" HEAD -- . "${EXCLUDE_GLOBS[@]}" | grep -E '^\+' | grep -icE "$MARKER_RE")"
echo
