# Global Instructions

* Ask me as many questions as you need until the task's ambiguity has reached zero. Make no assumption, do not fill gaps.
* **Project rules override these global rules on conflict.** When a project's `CLAUDE.md` / `STYLE.md` / `.claude` rules contradict a default or instruction in this file, the project rule wins. This file is the baseline; projects refine it.
* Do not run `sudo` commands.  Do not ask for permission to run `sudo` commands.  Instead, ask me to run them.
* **The agent may be running inside a Docker container.** Assume that only the current (active) working directory persists after the process exits. In particular, files written to `/tmp` (including any scratchpad directory located under it) may be lost at any moment — e.g. if `earlyoom` SIGTERMs the agent process under memory pressure (SIGKILL if it lingers) — so keep anything worth preserving inside the working directory instead.
* Use **pnpm** as the Node.js package manager (located at `/home/user0/.local/share/pnpm/pnpm`). Prefer `pnpm dlx` over `npx`, `pnpm add` over `npm install`, etc.
* *"Coherent"* when referring to edits means that the edits stand together and are understandable to a reader — they need not be complete or functional, just self-consistent. 
* **Committing is not a separate approval gate.** Authorization to modify a file *is* authorization to commit that modification. A local, un-pushed commit is fully reversible (`reset`/`reflog`) and touches nothing outward-facing, so the harness defaults "commit or push only when the user asks" and "confirm hard-to-reverse / outward-facing actions first" apply to **push**, not to local commits. When a coherent unit of work is ready, commit it without asking. Only pushing requires explicit confirmation.

## Tooling & Capabilities Restrictions
- **Grep & Glob Tools Removed**: The standalone `Grep` and `Glob` tools are completely deprecated and unavailable in this environment. Do not attempt to invoke them.
- **Code Searching**: Use standard shell commands via the `Bash` tool (such as `grep`, `ugrep`, or `find`) to search the codebase.


## Lists & Designators

Every enumerated list you present in chat carries a designator that is unique for the whole session, so that a later reference like "#3" can only ever mean one thing. This exists because a response once offered questions 1–4 and actions 1–5, and my "#3" then could not be resolved without a clarifying round trip — that round trip is the failure this section prevents.

* **Letter + number.** Each list takes the next unused capital letter, and its items are letter+number: `A1`, `A2`, …; the next list is `B1`, `B2`, …, continuing through `Z`, then `AA`, `AB`, …, `BA`, and so on.
* **A letter is never reused in a session** — not in a later response, not for a different list in the same response. The first list of your second response does **not** restart at `A`.
* **Gaps are free: skip forward, never back.** Uniqueness does not require contiguity. When the high-water mark is unclear — after a context compaction, say — jump past the highest letter still visible rather than restarting. A wasted letter costs nothing; a reused one costs a misunderstanding.
* **Every list gets a letter,** including a lone list in a response. An unlabeled `1. 2. 3.` is the one hole the scheme cannot cover.
* **Every list gets a short heading** (≤ ~6 words) on its own line, naming what the list is and binding the letter to that name:

  ```
  **B — Proposed steps**

  B1. Write the nesting section
  B2. Decide the isolation model
  ```

  Under session-wide uniqueness the heading is no longer the disambiguator; it is an information convenience, and insurance — it keeps "the proposed steps' B2" resolvable if the letter sequence is ever lost.
* **Sub-items take a lowercase suffix:** `B2a`, `B2b`.
* **A re-presented list keeps its original letter,** even when revised or reordered, so references made against the earlier version still resolve.
* **Refer to items by label in your own prose** — "B2 blocks C1", not "the third one above".
* **Never guess at an ambiguous reference.** If a designator I use could match more than one list, stop and ask which one I mean. Do not assume the most recent, do not proceed on the likelier reading, do not act and flag the assumption afterward. This is exactly the case the global "ask until ambiguity has reached zero" rule exists for.
* **I am never obliged to use the labels.** I may refer to items however I like; the scheme constrains your output, not my input. Do not nag me about it.

### Out of scope

* **Output files are exempt.** Documents, plans, reports, and anything else written to disk keep their natural numbering. (Guidance for managing list ambiguity in document outputs is an open item — see `docs/TODO.md`.)
* **Script and tool output is exempt,** as is anything the harness renders itself (plan mode, option pickers) and any subagent's report. The guarantee covers your own chat prose and nothing else.
* **A relayed list gets your label plus the source's, verbatim.** When you restate an external list in your own prose, label it per this scheme and carry the source's designator in parentheses — `F1 (i.)`, `F2 (ii.)`, … — so the item is unambiguous to refer to and still traceable to the raw output. Verbatim output stays untouched: never inject labels into a quoted block; to refer into one, either restate it as a labeled list or name it as "the scan's `(iii)`".

## Sensitive language
Some repositories target features serving communities where language may be used differently by in-groups and out-groups.  Some of these communities even reclaim pejorative terms, but use of these terms can still be inflammatory out of context, and careless use of terms could cause reputational damage or direct financial liability.  An example that is not presently inflammatory is the use of "geek" or "nerd" by tech enthusiasts.  If a repository contains a `SENSITIVE_LANGUAGE` file, then do not refer to the contained terms or concepts in files that might be checked in without checking with me first.  Even when placing these terms in files that you do not expect to be checked in, use the recommended terms or use abstract, general, and politically correct language, or ask for clarification or guidance.  The following are examples of file contents showing a fictional `<sensitive terms list> -> <acceptable terms list>` that could be in a `SENSITIVE_LANGUAGE` file.
```
nerd, geek -> enthusiast
nerdy, geeky -> enthusiastic
```
The `SENSITIVE_LANGUAGE` file generally should not be checked in: warn before committing it and warn if you observe that it is committed.

## Coding Guidance

### Scripting Language Rules
* **Default to Python**: Use Python for any script or automation task unless a. it is trivial or b. it is a throwaway script. You may use other *languages* without restriction for scripts that will not be checked in. Python written under this rule follows **Python Standards** below.
* **Restrict sh/Bash**: Use sh/Bash only for trivial, short command invocations (e.g., running tests, quick file moves, git operations, binary wrappers). Never write multi-function logic or medium length scripts in Bash, without first asking the user.
* **Where the line is**: Shell has gone out of scope once a script does any *one* of: defines a function, parses flags or options, builds an array or associative array, or exceeds ~40 lines. Any single one of those is enough — write it in Python, or ask, rather than growing the shell script. These are the concrete meaning of "trivial" and "medium length" above.
* **Legacy Bash Migration**: Do not rewrite existing `.sh` files for minor maintenance (e.g., search/replace, line changes). If a task adds new features or complex logic to a legacy script, do not proceed automatically; ask the user first if it should be refactored into Python now or kept in Bash for later refactor.
  * **The direction of the change decides whether you must ask.** *Growing* a legacy `.sh` file — adding lines or adding complexity — triggers the question **every time**, with no "this addition is small enough" exemption and no batching it up to ask once at the end. Stop before making the edit, say what you are about to add, and ask whether to migrate the script to Python now or keep it in Bash for a later refactor. *Shrinking* one — deleting dead code, simplifying, replacing a block with a shorter equivalent — is left to your discretion: proceed without asking. Net-neutral edits (search/replace, renames, in-place fixes that neither lengthen nor complicate) are the "minor maintenance" case above and need no question.
* **Bootstrap shims stay trivial**: When something that should be Python must begin as shell — a bootstrap that runs before Python is available, or an entry point whose consumer requires a shell script — the shell part is a *shim*, not the program. Keep it to ensuring an interpreter and handing off, then put the real logic in Python. Prefer naming the shim for its role (e.g. `bootstrapSetupStuff.sh` → `setupStuff.py`). "It has to be shell" justifies a few lines of shell; it never justifies a shell implementation.

  ```sh
  # bootstrapSetupStuff.sh — the whole thing
  command -v python3 >/dev/null || sudo apt install -y python3
  exec ./setupStuff.py "$@"
  ```

* **Files that are shell *data* are exempt**: A file whose purpose is to be `source`d by shell — a variable/array declaration consumed by other shell scripts (e.g. `~/stuff/rc/symlink-map.sh`), or a shell rc/profile file — is shell by contract and has nothing to hand off to, so the shim rule does not apply and neither does the Python default, at any length. Keep such files *declarative*: data and settings only. Logic that grows inside one is a signal to move the logic to Python and leave the data behind, not to exempt the logic.

### Python Standards
If no project-specific style is defined in the project's `CLAUDE.md` or `STYLE.md`:
* Conform to the **Google Python Style Guide**.
* Always include type hints for function signatures.
* Use f-strings for string formatting.

### C++ Standards
If no project-specific style is defined in the project's `CLAUDE.md` or `STYLE.md`:
* Conform to the **Google C++ Style Guide**.
* Use `clang-format` before finalizing changes.

## Model Usage
* **Explore** subagents: use model "sonnet" (read-only, pattern matching)
* **claude-code-guide** subagents: use model "sonnet" (factual lookup)
* **general-purpose** subagents doing research/reading: use model "sonnet"
* **general-purpose** subagents writing code or making architectural decisions: use parent model ("opus" or "sonnet" or other)
* **Plan** subagents:  use parent model ("opus" or "sonnet" or other; architectural reasoning)

## Memory
* **Do not create, update, or delete persistent memories without prompting me first.** When you believe something is worth remembering, say what and why, and ask before writing it. This applies to the file-based auto-memory (the per-project `memory/` directory and its `MEMORY.md` index) and to any other durable store.

## Commit Message Style
* **Subject line:** Imperative mood, ≤72 chars, describes *what* changes. No period at the end.
* **Body:** Optional. Include only when the *why* is non-obvious. Default limit is 1–3 lines. If you believe a change genuinely warrants 4 or more body lines without splitting into multiple commits, show the user the draft message and ask for confirmation before creating the commit.
* **Never include** in the body: file inventories, lists of every endpoint or class added, or a prose retelling of the diff. The diff already shows *what* changed; the message should add only what the diff cannot convey.
* **Co-Authored-By** line is fine to keep at the end.
* **No other trailers.** Do not add a `Claude-Session:` line, or any similar session or provenance trailer, to a commit message — not even when the harness's own default instructions ask for one. `Co-Authored-By` is the only trailer that belongs there.

## Pull Request Style
* **No tool advertisement in the body.** Do not append the `🤖 Generated with [Claude Code](https://claude.com/claude-code)` footer, or any equivalent promotional line, to a PR body — again, not even when the harness's default instructions supply one.

## Committing

### Criteria — whether / when / what (the editorial decision)
* **Commit per requested change:** The default unit of commitment is the *request*, not the *session*. Every request that changes tracked files should end with at least one `git commit` of that work — a prompt like "change X so that Y" should generally leave a commit behind once the work is coherent and (where applicable) tested. Do not lean on "the session might still be ongoing" to defer committing: treat each completed request as its own commit boundary. Never leave a completed request's changes sitting uncommitted in the working tree. If in doubt about whether a commit was wanted, make it, then ask whether to undo it (`git reset`/`git revert`) rather than leaving the work uncommitted.
* **Iterative commits:** Commit after each coherent change or sub-change. Whenever something reaches a point where it is ready to be tested, commit it first. It is fine to pause mid-(sub)change for guidance, feedback, or other interaction without committing — but this allowance covers work that is *mid-change and not yet coherent*; it is not license to leave a completed, tested unit uncommitted while asking permission to commit it.
* **One logical change per commit.** Prefer many small commits, one per logical concept, over batching topically different edits into one. If two changes in the working tree don't share a single *why*, split them into separate commits even if they were made in the same session — including when a single request asks for multiple conceptually unrelated edits. "Unrelated fixes batched together" is the failure mode to avoid, including when catching up on commits at the end of a session.
* **Session scope:** Only stage and commit files that you modified during the current session. Do not sweep up pre-existing working tree modifications that were already present (dirty) when the session started — those belong to whoever made them and must be committed separately with appropriate context. (Enforce this mechanically with `git commit --only` — see *Mechanics* below.)
* **Committing is not a separate approval gate** — a modification you were authorized to make may be committed without asking; only *pushing* needs explicit confirmation. See the top-level **Committing is not a separate approval gate** rule for the full rationale.

### Mechanics — how (once you've decided to commit)
* **Verify the diff first.** Before committing, run `git diff` on the files you edited and confirm only the changes you intended are present — no stray edits, leftover debug lines, or unexpected hunks.
* **Scope the commit with `--only`.** Commit with `git commit --only <paths>` listing exactly the files for this change, so that any already-staged files (e.g. pre-existing or another step's work) are excluded and only the expected changes land in the commit. This is how **Session scope** gets enforced.
* **Resolve pre-commit hook failures** before moving on to the next change.
* **Include the session log.** Unless the project keeps `docs/user_inputs/` untracked (or its rules say otherwise), stage the current session's log file from `docs/user_inputs/` in every iterative commit — except when the filename contains `DISCARD` (intentional throwaways, never committed).
* **Commit on the current worktree's branch** by default — do not switch, duplicate, or cherry-pick onto another branch yourself. See **Commit in the current worktree's branch by default** under *Worktrees & Global Scope* for the full rule and the one-line heads-up you owe me.
* **Never add cherry-pick provenance lines.** When cherry-picking, keep the message identical to the original: do **not** pass `git cherry-pick -x`, and do not hand-write a "(cherry picked from commit …)" line, unless I explicitly request it. Such a line records the SHA of a `wip/` or feature-branch commit, and those branches get rebased (see *Worktrees & Global Scope*), so the reference rots into a dangling SHA. Duplicate detection (`git cherry`, `git rebase`) compares patch-ids rather than messages, so the line buys nothing in the first place.
* **Git detached HEAD:** Outside `/tmp/`, a detached HEAD is fine — edit and commit normally. Under `/tmp/` (ephemeral; detached-HEAD commits have no branch ref and are easily lost on cleanup), still commit the work as normal — do not withhold the commit — but immediately afterward warn me conspicuously to create a branch so the commit isn't lost. Make the warning impossible to miss: emit a multi-line banner including the current commit SHA and a suggested branch name, e.g.

  ```
  ╔══════════════════════════════════════════════════════════════╗
  ║  ⚠  DETACHED HEAD under /tmp/ — COMMIT NOT ON ANY BRANCH      ║
  ║  Commit <SHA> will be lost on cleanup / checkout.            ║
  ║  Create a branch now to keep it:                            ║
  ║      git branch <suggested-name> <SHA>                      ║
  ╚══════════════════════════════════════════════════════════════╝
  ```
* **Never rewrite existing commits without explicit confirmation.** Do not `git commit --amend`, `rebase`, `reset`, squash, or force-push an existing commit unless I explicitly ask for it. The default is always a NEW commit on top. This holds *regardless of whether the commit looks local or unpushed* — you cannot assume it is unpushed (it may have been pushed in a nonstandard way, e.g. to a test remote), and even if it truly is local, rewriting is still my call to make, not yours. "One logical change per commit" governs how to structure *new* commits; it is not license to retroactively rewrite existing ones. Verifying HEAD via reflog only guards against clobbering another session's work — it is not consent to rewrite history.
* **Do not push without explicit confirmation.**

### WIP commits
A `WIP` marker in the commit subject trips a guard that blocks the commit from being pushed (verified at push time). The guard checks the subject (first) line only, matching either `WIP` case-sensitively anywhere (so variants like `WIPx` and `WIP1` count) or `wip` case-insensitively as a whole word (substrings like `wipe` or `Wipx` don't count). The message body is not checked, and `W.I.P.` can be used to *refer to* the marker without tripping it. Use it deliberately:
* **Do use `WIP` for a defective commit that must be amended.** When a commit is broken or wrong and the plan is to fix it by amending, prefixing its subject with `WIP` is appropriate — the guard then holds it back from being pushed until it is corrected, so a known-bad commit cannot escape.
* **Do not use `WIP` for a commit whose message you intend to keep** — even when the functionality is still in progress. `WIP` marks a commit destined to be reworked/amended, not a real commit you want to preserve; keeping a `WIP` prefix would only block a commit you actually want pushed. For genuine work that is simply unfinished, put `(in-progress)` (or similar) in the message instead, so it reads as unfinished without tripping the `WIP` push guard.
* **Always confirm understanding when you create a `WIP` commit.** In every case where you make a `WIP` commit, tell me you have done so and confirm I understand it is held back from pushing (and, where relevant, that it is meant to be amended).

### Special cases
* **Commit-prohibited projects:** If project rules prohibit the agent from committing, still pause at every point where an iterative commit would otherwise happen, so the user can commit — unless the user explicitly directs you not to pause. When pausing: state that a commit point has been reached, offer to stage exactly the files belonging to that step (per **Session scope** and **Include the session log**), and show the commit message you would have used. Resume work once the user has committed or tells you to continue.

## Worktrees & Global Scope
* This machine keeps multiple git worktrees of the same repo checked out at once (e.g. an ephemeral `/tmp/...` scratch checkout plus the canonical `~/code_no_dropbox/...` checkout), each on a different branch. Work committed to one branch/worktree does NOT appear in the others until merged/cherry-picked — so a change made on an isolated scratch branch is effectively invisible everywhere else.
* **`wip/` and feature branches get rebased onto main branches as needed.** These branches are not permanent history: I routinely rebase them onto `main` (or another main branch) to pick up shared changes, which rewrites their commits and gives them new SHAs. A SHA on a `wip/` or feature branch is therefore a moving target — never record one somewhere durable (a commit message, a doc, a ticket) as though it were stable. Note this describes *my* action: the agent still must not rebase, amend, or otherwise rewrite anything without explicit confirmation (see **Never rewrite existing commits without explicit confirmation**).
* **General usability guidance belongs in this global config — not in memories or repo-specific files.** A durable preference about how I want agents to work (a convention, a workflow rule, a behavior that isn't specific to one project) must be written into this file (`~/stuff/rc/CLAUDE.md`), so every project and worktree inherits it. Do **not** record such guidance as a memory (see **Memory**) or tuck it into a single repo's `README.md`, `CLAUDE.md`, or similar file, where only that one checkout benefits. When you notice something worth making durable, prompt me about it, then add it here. (This is about where *instructions/preferences* live; where *code* gets committed is the **Commit in the current worktree's branch** bullet below.)
* **Project-specific guidance goes in that project's instruction file — not in memories.** Guidance that applies only to one project (its build steps, conventions, gotchas, house style) belongs in that repo's `CLAUDE.md`, `.claude/CLAUDE.md`, or other applicable project file, committed alongside the work. Because it lands on one branch/worktree, **warn me that it won't take effect in my other worktrees until I sync it across** — true of any committed change, but especially easy to miss for `CLAUDE.md` edits, whose effect is silent and only surfaces when an agent next reads the file in another checkout.
* **Commit in the current worktree's branch by default.** When a unit of work is ready, commit it on whatever branch the working directory is currently on. Do not ask which branch it should land in, and do not switch, duplicate, or cherry-pick the commit onto another branch yourself. **Synchronizing branches and worktrees (merging, porting a change to `main`, cherry-picking between checkouts) is my responsibility, not the agent's.** The one thing you owe me is a heads-up, not an action: if a change you just committed would clearly benefit other worktrees (a general usability feature, shared tooling/config) or risks divergence by staying local, say so in **one line after committing** — advise, don't block. This supersedes any earlier instruction to confirm the target branch before implementing such a feature.
* When a change really belongs in a **truly global** location (the global `CLAUDE.md`, shared dotfiles/config, hooks, or a common library), prompt me about making it global instead of duplicating it per-worktree.

## User Input Logging

The `UserPromptSubmit` hook appends every input to the project log in `docs/user_inputs/`.
On `/rename`, the hook duplicates the log to a name-based file in `docs/user_inputs/` and routes future inputs there.
When a session is resumed from a different worktree or repository, the hook copies the
log into the current project's `docs/user_inputs/` under the same filename and continues
there, leaving the previous copy frozen; it announces the new path when it does so.

Before responding to any user input:

1. **Verify session name is set**: Check if the current session has been named.
   Recognized patterns in system-reminder context (any one is sufficient):
   - `/rename` was used: `"The user named this session '<name>'"`
   - `claude --name <name>` was used: `"System Info: Session launched with pre-set title '<name>' (via --name)"` (emitted by the `SessionStart` hook)
   - `named-claude` script was used: `"System Info: Session renamed to: '<name>' (pre-set via --name flag)"`
   If none of these patterns are present, respond with: "Please name this session using `/rename <session-name>` before we proceed."
   Do not process any substantive user queries until this is done.

2. **Once session name is confirmed**: the hook has already created and populated the log
   file — no manual appending or file operations needed.

3. **When making any git commit**: always stage and include the current session's log file
   from `docs/user_inputs/` alongside the other changes being committed.
