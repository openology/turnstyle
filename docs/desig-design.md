# desig — design, interpretation rules and maintenance

`desig` does the mechanical half of the designator rules in `rc/global_CLAUDE.md`, so that an agent session makes one short call instead of re-deriving a format from prose.  This document is the reference for anyone changing it, the agent or the owner.  **Change it in the same commit as the code it describes.**

**Status.**  Phase 1 (session records) is built and under selective testing in worktrees.  No rule in `rc/global_CLAUDE.md` requires it yet, so a session uses it only when asked to.  Later phases are TODO-B27 (TODO files), TODO-B21 (the collision scanner), TODO-B28 (hooks) and TODO-B29 (slimming the global rules); TODO-B26 tracks the risks of the interpretation rules below.

## Where things are

| Path | What it is |
|---|---|
| `bin/desig` | The command.  On `PATH` through `~/stuff/bin`; a thin entry point. |
| `bin/internal/designators/` | The package: `designator.py` (series, sub-markers, parsing, ranges), `session.py` (finding the session and turn), `gitutil.py` (read-only git), `record.py` (the record model, allocation, lifecycle, checks, locking), `report.py` (the end-of-response report), `cli.py` (commands). |
| `bin/tests/test_desig.py` | Tests, one class per rule.  `python3 bin/tests/test_desig.py`. |
| `docs/desig-design.md` | This document. |
| `.claude/rules/desig-spec.md` | A path-scoped Claude rule that sends a session here before it changes any file above. |

## What governs it

1. **`rc/global_CLAUDE.md` is the specification.**  The relevant parts are *Notices & Questions* (lifecycles, reporting tiers, the `docs/designators/` format), *Lists & Designators* (series, sub-markers, ranges) and *Citing commits*.
2. **The interpretation rules below fill the gaps it leaves.**  M1–M12 were approved by the repository owner in session <session-id> at turn 6.20260926T141305, and M14 at turn 11.20261009T214746.  M13 and M15 came out of building phase 1; the owner approved them in principle at turn 11, and their wording awaits approval.  The code implements them provisionally.
3. **Where the code disagrees with either, the code is wrong** (M12).  A session that meets such a disagreement stops and reports it; it does not hand-edit around the script, and it does not follow the script against the rules.

A new interpretation rule needs the owner's approval of its exact text before it is written, per *Never write an assume-and-proceed policy without high-profile confirmation* in `rc/global_CLAUDE.md`, and a TODO entry for its risks.

## Interpretation rules

Each rule is quoted as approved, followed by what it decides and where it lives in the code.

**M1 — One fresh letter per kind per turn.**  "New items of one kind (decision, notice, question) first aired in a turn form one list under a fresh letter; later items of that kind in the same turn continue it."  Decides whether a turn's new notices open a series or continue an older one.  `record.Record._allocate`.

**M2 — The record is the list-letter ledger.**  "Every chat list gets a row of kind `L` in the session record, carrying its heading; a letter spoken for by a quoted foreign label gets one too.  The next letter follows the highest letter of any row."  A fourth kind in the record format.  `add_list`, `reserve`, `used_series`; `_allocate` writes the `L` row for a notice, question or decision list, with the heading `Notices`, `Questions` or `Decisions taken`.

**M3 — `-ext` only in the extending turn.**  "An extended item shows as `<id>-ext` only in the turn it is extended; later re-airs use the bare designator."  The row's `EXT <turn>:` markers keep the history.  `report._label`.

**M4 — The one-line summary.**  "In the one-line tier, an item is shown by its opening bold sentence if it has one, else its first sentence cut at 150 characters."  Write a summary's first sentence in bold when it should be the one-liner.  `report.one_line`.

**M5 — What makes a TODO series letter used.**  "A TODO series letter is used if it heads a section, is listed in `Retired Sections`, or is the series of a resolved-file row or an `FKA` tag; a mention anywhere else is not."  M5.a: `stuff`'s next new section is therefore G.  M5.b: "Letters containing `Q` are skipped for TODO series too."  Phase 2.

**M6 — Allocation versus mention.**  "An allocation is a TODO-file line beginning `* TODO-X<n>`, a resolved-file line beginning `TODO-X<n>:`, a designator inside `(FKA …)`, or the first field of a record row; every other occurrence is a mention."  Phases 2 and 3.

**M7 — Retiring an emptied section.**  "When a section's last item leaves but prose remains, stop and ask instead of removing the section."  Phase 2.

**M8 — Moves write the rename row.**  "Moving an item always adds `TODO-<old>: renamed to TODO-<new> (this does not signal resolved; see new ID)` to the resolved-TODO file."  Phase 2.

**M9 — A stale mark is refused.**  "If an allocation above a section's `Last designator used` exists, `next` and `add` refuse; `--repair-mark` raises the mark and records a notice."  Phase 2.

**M10 — The resolved file is never re-sorted.**  "A new resolved row is inserted at its numeric place within its series; existing rows are never re-sorted; disorder is a warning, not a failure."  Phase 2.

**M11 — The revision guard.**  "`revise` refuses when any word of the old text is missing from the new, unless `--dropped` and `--authority` are given, and both are appended to the row."  Stricter than the prose rule: a pure rewording trips it.  A word is a run of letters, digits and underscores, and an encoded `\n` separates words like a space.  `record.Record.revise`.

**M12 — The written spec outranks the script.**  "When `desig` and the written spec disagree, the script is wrong: the agent stops and reports it, and neither edits files by hand around the script nor follows the script against the spec."

**M14 — Sub-items count toward the tiers.**  "Every live notice or question row counts toward the reporting tiers, sub-items included."  Discarded: counting top-level items only.  `report.render`.

### Pending approval

Revised texts for M3, M10, M12, M13 and M15 were put to the owner in session <session-id> at turn 13.20261009T215029.  The texts below stand until a revision is approved.

**M13 — Re-designation allocates as a new item would.**  "Re-designating an item allocates its new designator exactly as a new item of the same kind in the current turn would get it (M1), and carries the old label after it: `S8 (H4)`."  Decides what "take the next unused designator as normal" means.  Discarded: the highest letter's next number, the rules' `S7` → `S8` example read literally, which collides with an item of an unrecorded body list when that list holds the highest letter.  `record.Record.redesignate`.

**M15 — Older `-ext` rows are the item itself.**  "In an older record, a designator written with its `-ext` marker in the designator column (`H2-ext`) is read as the item it extends; where a record holds both `V1` and `V1-ext` rows, `check` reports them as a duplicate."  Discarded: treating `-ext` rows as separate items, or rejecting such records as malformed.  `record._LABEL`.

## Principles

- **Mechanics in code, judgment in prose.**  The script never decides what the rules leave to judgment or to the user: whether two items are the same, whether to promote a finding, whether a message answers a question.  Where a mechanical rule runs out it raises `DecisionNeededError` (exit 3) with a message the agent can put to the user.
- **The files stay the source of truth.**  Plain text, readable and editable by hand, with no hidden state.  Every call re-reads them, so edits made meanwhile by the owner or another session are seen.
- **No git writes.**  The script only reads from git.  `desig paths` prints what to name in `git commit --only`; committing stays with the agent under the commit rules.
- **Nothing is reconstructed.**  The session comes from `$CLAUDE_CODE_SESSION_ID`, the turn from the log, and citations from `git log`.
- **All or nothing.**  Each command, and each `apply` batch, runs in one transaction: lock, read, change in memory, write atomically, or write nothing.
- **Standard library only.**  Python 3.10+, Google style, single quotes; ruff runs from pre-commit.

## Architecture

**Finding the session** (`session.py`).  The id is `--session` (a full id or a unique prefix of one in `~/.claude/sessions/`) or `$CLAUDE_CODE_SESSION_ID`.  The prompt hook, `rc/claude-hooks/log_user_input.py`, writes the path of the session's log into `~/.claude/sessions/<id>`.  If that file is missing, `desig` falls back to `<git root>/docs/user_inputs/*__<id>.md`.  The turn id is the newest `## Input <turn>` heading in the log, which is what the hook injected as `System Info: Turn`; `--turn` overrides it.  The project root is the directory that holds the log's `docs/`, else the git root of the working directory, else `--root`.  The record is `<root>/docs/designators/<id>.tsv`.

**The record** (`record.py`).  A `Record` holds every line of the file: comment and blank lines as text, rows as `Row` objects, and damaged lines as text that is reported by `check`.  A `Row` keeps its original line in `raw` until it changes, so unchanged rows are written back byte for byte.  A damaged row still reserves its series, so allocation never reuses it.  A record with format problems is never written to; repairing it is a hand edit.

**Allocation.**  Series order is length, then alphabetical, skipping everything that contains `Q` and the two-letter `Z_` block.  A new series is the successor of the highest series in use (`designator.next_series`), so gaps are never refilled.  Sub-markers are letters at the first level (skipping `q`) and roman numerals at the second.  The rules show nothing deeper, so a third level raises `DecisionNeededError`.

**Transactions.**  `open_record` takes an exclusive `flock` on `$XDG_RUNTIME_DIR/desig-<uid>/<hash of path>.lock` (the temp directory when that variable is unset).  It then reads, yields, and writes the record through a temporary file and `os.replace` only if the body returned normally.

**The report** (`report.py`).  Blocks come in the fixed order DECISIONS TAKEN, LIKELY RESOLVED, NOTICES, QUESTIONS, WARNINGS, and a block with nothing in it is omitted.  DECISIONS TAKEN holds the decisions born this turn.  The tiers follow *How much to report in chat*:
- 8 or fewer live items: every item in full.
- 9 or 10: one line each, with a line naming the record.
- 11 or more: the same, plus the heading marker and a LIKELY RESOLVED section immediately before NOTICES, filled from `--likely`, or "None judged resolved.".

Items are ordered by the born turn of their top-level item, then by designator.

**Exit status.**  0 done; 1 refused, nothing changed (`RefusedError`); 2 usage error; 3 the user must decide, nothing changed (`DecisionNeededError`).

## The record as desig writes it

A new record opens with comment lines: session id, session name, log path, worktree and branch, and a line naming the kinds.  Then comes the header row `designator kind state born closed summary`, tab-separated.

- **Kinds.**  `N` notice, `Q` question, `D` decision taken, `L` chat-list letter.
- **States.**  A notice or question is `LIVE`, or ended as `ACKED`, `RETIRED`, `CLOSED`, `ANSWERED` or `DISMISSED`, with the turn it ended in `closed`.  `D` and `L` rows have `--` in both columns.
- **Summaries.**  Real line breaks and tabs are written as `\n` and `\t`.  Annotations are appended, never substituted:
  - `ORIGINAL <turn>: …  EXT <turn>: …` for an extension;
  - `Answered <turn>: …`, `Retired <turn>: …` and so on for a closing note;
  - `Revised <turn>: dropped … -- …` for a guarded revision.
- **A re-designated row** is written `S8 (H4)`: the new label, then the old one in parentheses.  Where the user re-designates their own label and writes it with `FKA`, the row keeps that form: `ZA6 (FKA ZA5)`.
- **An old label may be shared.**  The user may split one label into two items, as with `ZA6 (FKA ZA5)` and `ZA7 (FKA ZA5)`.  `check` accepts that, but refuses an old label that is also some row's current one.

Reading is more lenient than writing, because older records are historical artifacts: blank lines, rows tracking the user's own `ZA` items, sub-items with no intermediate row, and M15's `-ext` labels are all accepted.

## Commands (phase 1)

`desig --help` and `desig <command> --help` are the full reference.

- `note`, `ask`, `decide "<text>"` record a new notice, question or decision and print its designator (M1).
- `sub <id> "<text>"`, `extend <id> "<text>"`, `revise <id> "<text>" [--dropped … --authority …]` change live items.
- `ack`, `retire`, `close`, `dismiss <ids or ranges> [--why …]`, and `answer <id> "<text>"`, end items.  `ack` on a question is a read-receipt and changes nothing.  A range such as `KK1-KK7` covers the live top-level items in it.
- `redesignate <id>` gives an item a new label, keeping the old one (M13).
- `list new "<heading>"` prints the next series for a chat list.  `list reserve <series> "<heading>"` records one already spoken for: a quoted foreign label, or a list aired before this ledger existed.  Use `--turn` for the latter.
- `report [--likely ID=WHY]... [--warn ID=TEXT]...` prints the report to paste verbatim as the last thing in the response.
- `status` shows the session, turn, live counts, tier and next series.  `paths` lists the files to commit, and nothing for a `DISCARD` session.  `check [--file PATH]` validates a record.  `cite <rev>...` prints `<sha7> @<author date>`.
- `apply` reads a batch of one-line operations from standard input and applies them all or none.  It accepts every command above except `revise`, `report` and the read-only ones.

A typical turn:

```sh
desig apply <<'EOF'
ack B2 B3
answer C2 (c) plus (d)
decide Filed TODO-B26 in section B
note **The design settles twelve open points.** ...
EOF
desig report --likely B4='done in 609a32d'   # paste verbatim at the end
git commit --only <files> $(desig paths) -m '...'
```

## Behaviours the rules do not spell out

These are contained choices made while building, listed so that they can be revisited.  None of them decides anything the rules leave to the user.

- `ack` on a question exits 0 with a read-receipt message, so a batch that mirrors an `ACK` naming both kinds still succeeds.
- A range that covers no live item, and a designator that names nothing, raise `DecisionNeededError`, as *Lifecycles* asks ("names an item you cannot resolve — ask").
- An old label shared by several rows names none of them on its own: it raises `DecisionNeededError` and lists the rows, so that the user says which.
- `paths` leaves out a file outside the project root and a git-ignored file, and says so on standard error.
- `one_line` marks a cut with `…`.

## Maintaining desig

- **Code, tests and this document change together, in one commit.**  A behaviour change without its paragraph here is a defect.
- **The rules come first.**  When `rc/global_CLAUDE.md` changes a rule this script implements, change the script and this document to match.  When they already disagree, fix the script (M12).
- **New interpretation rules need approval first.**  Surface the exact text to the owner, file its risks in `docs/TODO.md`, and write it here as the next M number only once it is approved.  Until then, list it under *Pending approval*.
- **Every rule has a test class.**  Name the class for the rule, and run `python3 bin/tests/test_desig.py` before committing.
- **Keep the record format additive.**  Older records must keep parsing.  Never rewrite another session's record; `check` on one is informational.
- **No new dependencies and no git writes.**
- **Keep `.claude/rules/desig-spec.md` in step with *Where things are*.**  Its `paths:` list is what makes Claude Code load it when a session reads or edits one of these files with a tool, or views one with a single-file `cat`, `head`, `grep` or similar.  The documented triggers do not include `sed -i`, a piped command, or an `@` mention.

## Trying it in a worktree

`desig` on `PATH` is the copy in `~/stuff`.  To try another worktree's version, call it by path, for example `/git/more-stuff/bin/desig status`.  To try a change without touching a real record, copy the record into a scratch directory and pass `--root <dir>`: the record is then `<dir>/docs/designators/<id>.tsv`, while the session and turn still come from the live session.
