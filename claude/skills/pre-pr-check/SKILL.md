---
name: pre-pr-check
description: >-
  Run a pre-PR readiness check on the current branch before opening a pull
  request. Verifies the branch merges cleanly into its target (auto-detected, or
  passed explicitly), runs pre-commit on the branch's changed files, and does a
  cursory review for PR-splitting, unfinished-work markers (TODO/FIXME), and
  commented-out source. Use when the user says they are about to open a PR, asks
  "is this branch ready for a PR / review?", or invokes /pre-pr-check.
---

# Pre-PR readiness check

A **read-first, report-then-offer** workflow. By default this skill changes
nothing in the repo — it gathers facts, reports findings, and *offers* to help
with fixes (merge-conflict resolution, TODO cleanup, splitting). Only take
mutating actions after the user agrees.

## Inputs

- **Target branch** (optional): the branch the PR will merge into. If the user
  named one, use it. Otherwise it is auto-detected (see step 1).
- **Thresholds** (defaults, overridable by the user — these are *to-be-refined*,
  TBR):
  - `WARN_LINES=300` — at or above this, note the size and suggest a split *if*
    the commits/topics look separable; caution in any case.
  - `STRONG_LINES=750` — at or above this, actively encourage splitting.
  - Line count uses **code lines** (added + deleted) on the branch, *excluding*
    generated/vendored files (lockfiles, `dist/`, `vendor/`, minified, etc.).
    The helper reports both the code total and the all-files total.

## Permissions contract (read this first)

To avoid a wall of per-command approval prompts, **all data gathering goes
through the two bundled scripts below, invoked by their absolute path**:

- `/home/user0/.claude/skills/pre-pr-check/scripts/collect.sh [TARGET]`
- `/home/user0/.claude/skills/pre-pr-check/scripts/run-precommit.sh [TARGET]`

Do **not** hand-roll `git diff … | grep …`, `$(git merge-base …)`, or other
ad-hoc pipelines for the checks below — the permission engine can't statically
analyze those, so each one prompts the user *and* can't be allowlisted. The
scripts encapsulate every dynamic pipeline so the invocation stays a single,
static, pre-approved command. These two commands are allowlisted in
`rc/claude-settings.json`; keep them in sync if you rename or add scripts.

Run from the repo root being reviewed (the scripts operate on the current
directory's repo, so they work in any repo, not just this one).

## Procedure

### 0. Preconditions

- Confirm you're in a git repo and on a feature branch (not the target branch
  itself, and ideally not a detached HEAD). If HEAD *is* the likely target
  (e.g. `main`/`master`/`develop`), stop and ask which branch to review.
- Note any **uncommitted changes** in the working tree (`git status --short`).
  Decide with the user whether to include them; the merge and line-count checks
  below operate on **committed** branch history (merge-base..HEAD), so dirty
  state is reported but not reviewed unless the user asks.

### 1. Fetch and resolve the target, then gather facts

Fetch so comparisons aren't stale, then run the collector (one command, one
approval — it does every read-only check in a single pass):

```bash
git fetch --quiet origin    # skip/adjust if no 'origin' remote
/home/user0/.claude/skills/pre-pr-check/scripts/collect.sh [TARGET]
```

If `TARGET` is omitted the collector resolves it as: `origin/develop` if it
exists, else `origin`'s default branch (`origin/HEAD`). If neither resolves it
errors — ask the user for the target. The collector prints labelled sections:
`TARGET`, `MERGE`, `LINES`, `FILES`, `NUMSTAT`, `COMMITS`, `MERGE_COMMITS`,
`MARKERS`, `COMMENTED_CODE`, `SUMMARY`. Parse these; do not recompute them by
hand (recomputing means ad-hoc pipelines, which re-introduce the prompts).

### 2. Clean-merge check (requirement 1)

From the `MERGE` section:

- `clean=yes` → state that the branch merges cleanly into the target.
- `clean=no` → **warn** the user that the target does not merge cleanly, list
  the conflicted files, and **offer to help** merge and resolve conflicts. Do
  not start a merge unless the user agrees. When they do, prefer the project's
  convention (merge vs. rebase — check recent history / project CLAUDE.md) and
  resolve conflicts file by file with the user.

Also surface from `TARGET`: if `behind_count` is large, mention the branch is
well behind the target (a merge/rebase may be advisable even if currently clean).

### 3. Run pre-commit on the branch's changed files (requirement 2)

Run the wrapper, which scopes pre-commit to the branch's changed range
(merge-base..HEAD) and computes the range internally so the invocation stays
static and pre-approved:

```bash
/home/user0/.claude/skills/pre-pr-check/scripts/run-precommit.sh [TARGET]
```

Notes:
- If pre-commit isn't installed or there's no `.pre-commit-config.yaml`, the
  wrapper prints a skip notice and exits 0 — report that and move on.
- Report failures grouped by hook. Hooks that auto-fix (formatters) will modify
  the working tree — show the resulting diff and let the user decide whether to
  amend/commit. Re-run the wrapper after fixes to confirm green.

### 4. Cursory review (requirement 3)

This is a **limited, heuristic** pass — not a full code review. Point the user to
the `/code-review` and `/security-review` skills for depth. Cover:

**i. Should this branch be split into separate PRs?**
- **(a) Conceptual cohesion:** read the `COMMITS` list and the `NUMSTAT`
  per-file spread. Do the commits/topics tell one story, or several unrelated
  ones (e.g. a feature + an unrelated refactor + a dependency bump)? If they
  separate cleanly along file/topic lines, suggest the split and sketch it.
- **(b) `code_total >= STRONG_LINES` (750 TBR):** actively encourage splitting.
- **(c) `code_total >= WARN_LINES` (300 TBR):** note the large diff; suggest a
  split *only if* (a) shows a clean seam; caution either way. (If both b and c
  trigger, b governs.)
- Mention the all-files total separately when generated files inflate the diff,
  so the user knows the code change is smaller than the raw number.

**ii. Unfinished-work markers.**
- Read the collector's `MARKERS` section — it lists `path:line: text` for
  `TODO`/`FIXME`/`XXX`/`HACK`/`WIP`/`debugger`/`console.log`/`dbg!` **added by
  this branch** (not pre-existing ones), and `SUMMARY` gives `marker_count`.
- For each marker, decide whether it signals the feature is **not ready**
  (blocking) vs. a tracked future item (acceptable). Flag blocking ones.
- For markers that should stay, suggest rewriting them to a **Google-style**
  `TODO` referencing a tracked owner/issue, e.g. `# TODO(user): reason.` or
  `# TODO(b/123456): reason.` — propose concrete replacements.

**iii. Commented-out source code.**
- Read the collector's `COMMENTED_CODE` section — added lines that look like
  commented-out code (a comment leader followed by code-ish content), with
  prose/explanatory comments and TODO markers filtered out. It's heuristic, so
  eyeball the entries before reporting.
- For each, suggest either deleting it (git history preserves it) or, if
  intentionally retained, flagging it with a Google-style `TODO` explaining why
  it's kept and when it'll be removed.

**Also worth checking (recommended additions — call out when present):**
- **WIP/fixup/temp commits** in `COMMITS` (e.g. "WIP", "fixup!", "temp",
  "DONT_COMMIT") → suggest squashing/rewording before the PR.
- **Merge commits** on the branch (`MERGE_COMMITS` non-empty) → note them; the
  user may prefer a rebase for a linear PR history.
- **Commit-message quality** vs. the project's commit style (imperative subject
  ≤72 chars, etc.) — flag egregious cases, don't nitpick.
- **Large/binary files** newly added (check `NUMSTAT` for `-` binary markers or
  unusually large files) → confirm they belong in the PR.
- **Tests:** if the diff adds non-trivial code but no tests, gently ask whether
  tests should accompany it.
- **PR description:** offer to draft a PR title/body from the commits and diff.

## Output

Produce a compact report with a clear top-line verdict (**Ready** /
**Ready with nits** / **Not ready**), then sections mirroring the steps above.
Lead with blockers (won't-merge, failing pre-commit, not-ready markers), then
suggestions (splitting, TODO rewording, commented code), then optional nits.
End by listing the concrete fixes you can apply and asking which to proceed with
— don't mutate the repo until the user picks.
