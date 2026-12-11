# desig — design, interpretation rules and maintenance

`desig` does the mechanical half of the designator rules in `claude/rules/turnstyle.md`, so that an agent session makes one short call instead of re-deriving a format from prose.  This document is the reference for anyone changing it, the agent or the owner.  **Change it in the same commit as the code it describes.**

**Status.**  Phase 1 (session records) is built, and since 2026-10-09 it is the default way every session keeps its record: `claude/rules/designator-records.md` says to use it, and to write the record by hand only when the owner asks.  Later phases are planned for TODO files, a collision scanner, hooks, and slimming the global rules; the risks of the interpretation rules below are an open item.

## Where things are

| Path | What it is |
|---|---|
| `bin/desig` | The command.  On `PATH` through this repository's `bin/`; a thin entry point. |
| `bin/internal/designators/` | The package: `designator.py` (series, sub-markers, parsing, ranges), `session.py` (finding the session and turn), `inputs.py` (keeping the user-inputs log from the transcript), `gitutil.py` (read-only git), `record.py` (the record model, allocation, lifecycle, checks, locking), `report.py` (the end-of-response report), `cli.py` (commands). |
| `bin/tests/test_desig.py` | Tests, one class per rule.  `python3 bin/tests/test_desig.py`. |
| `docs/tool-spec-for-desig.md` | This document. |
| `.claude/rules/desig-spec.md` | A path-scoped Claude rule that sends a session here before it changes any file above. |

## What governs it

1. **`claude/rules/turnstyle.md` is the specification.**  The relevant parts are *Notices & Questions* (lifecycles, reporting tiers), with the record's duties and format in `claude/rules/designator-records.md` and `claude/rules/designator-record-format.md`, *Lists & Designators* (series, sub-markers, ranges), and the commit-citation rules it points to in `claude/rules/citing-commits.md`.
2. **The interpretation rules below fill the gaps it leaves.**  The repository owner approved them in session <session-id>: M1–M12 at turn 6.20260926T141305, M14 at turn 11.20261009T214746, and M13 and M15, with the revised texts of M3, M10 and M12, at turn 15.20261009T221306.
3. **The code binds; these documents guide** (M12).  At run time a session uses what `desig` does as given.  A disagreement between the code and the rules is raised as a notice for the owner to settle, and a session stops and asks only where following the code would lose content or act outward-facing.

A new interpretation rule needs the owner's approval of its exact text before it is written, per *Never write an assume-and-proceed policy without high-profile confirmation* in `claude/rules/turnstyle.md`, and a TODO entry for its risks.

## Interpretation rules

Each rule is quoted as approved, followed by what it decides and where it lives in the code.

**M1 — One fresh letter per kind per turn.**  "New items of one kind (decision, notice, question) first aired in a turn form one list under a fresh letter; later items of that kind in the same turn continue it."  Decides whether a turn's new notices open a series or continue an older one.  `record.Record._allocate`.

**M2 — The record is the list-letter ledger.**  "Every chat list gets a row of kind `L` in the session record, carrying its heading; a letter spoken for by a quoted foreign label gets one too.  The next letter follows the highest letter of any row."  A fourth kind in the record format.  `add_list`, `reserve`, `used_series`; `_allocate` writes the `L` row for a notice, question or decision list, with the heading `Notices`, `Questions` or `Decisions taken`.

**M3 — `-ext` stays once added.**  "Once an item has been extended, every later report shows it as `<id>-ext` for as long as it is live.  The record's designator column keeps the bare `<id>`; the `EXT <turn>:` markers in the summary are what mark it extended and when."  Discarded: showing `-ext` only in the turn that extends the item (the first approved text), and writing `-ext` into the designator column.  An older row with `-ext` in that column, or with an `EXT <turn>` marker in a later rewording of its summary, counts as extended too.  `Row.extended`, `report._label`.

**M4 — The one-line summary.**  "In the one-line tier, an item is shown by its opening bold sentence if it has one, else its first sentence cut at 150 characters."  Write a summary's first sentence in bold when it should be the one-liner.  `report.one_line`.

**M5 — What makes a TODO series letter used.**  "A TODO series letter is used if it heads a section, is listed in `Retired Sections`, or is the series of a resolved-file row or an `FKA` tag; a mention anywhere else is not."  M5.a: "Letters containing `Q` are skipped for TODO series."  Phase 2.

**M6 — Allocation versus mention.**  "An allocation is a TODO-file line beginning `* TODO-X<n>`, a resolved-file line beginning `TODO-X<n>:`, a designator inside `(FKA …)`, or the first field of a record row; every other occurrence is a mention."  Phases 2 and 3.

**M7 — Retiring an emptied section.**  "When a section's last item leaves but prose remains, stop and ask instead of removing the section."  Phase 2.

**M8 — Moves write the rename row.**  "Moving an item always adds `TODO-<old>: renamed to TODO-<new> (this does not signal resolved; see new ID)` to the resolved-TODO file."  Phase 2.

**M9 — A stale mark is refused.**  "If an allocation above a section's `Last designator used` exists, `next` and `add` refuse; `--repair-mark` raises the mark and records a notice."  Phase 2.

**M10 — The resolved file is never re-sorted.**  "A new resolved row goes immediately after the last row of its series with a lower number, or before the series' first row if none is lower.  Existing rows are never moved.  Rows already out of order do not stop `desig`: it names them in a warning and carries on."  Discarded: refusing to work until the file is sorted, and re-sorting it.  Phase 2.

**M11 — The revision guard.**  "`revise` refuses when any word of the old text is missing from the new, unless `--dropped` and `--authority` are given, and both are appended to the row."  Stricter than the prose rule: a pure rewording trips it.  A word is a run of letters, digits and underscores, and an encoded `\n` separates words like a space.  `record.Record.revise`.

**M12 — The code binds; the written rules guide.**  "What `desig` does is binding: the agent uses its output as given, and does not reinterpret it, work around it by hand, or override it from the written rules.  The global rules and the approved M rules are the design the code is meant to implement.  When the agent finds the two disagree, it raises a notice naming both, and the owner decides whether the code or the text changes.  The exception is a disagreement where following the code would lose content or take an outward-facing action: there the agent stops and asks before acting."  Discarded: the written spec outranking the script at run time (the first approved text), which put the agent's reading of the prose back in charge; and a binding code with no duty to report a disagreement.

**M13 — Where a re-designated item's new label comes from.**  "When the user names the new label, it is used as given, in the user's form: `ZA6 (FKA ZA5)`.  Otherwise the item is labelled as a new item of its kind would be in the turn the user asks for the re-designation: the next number in that turn's list of that kind if the turn has one, else the first number under a fresh letter, which later new items of that kind in the same turn then continue (M1).  Either way the old label follows the new one in parentheses, permanently: `S8 (H4)`."  Discarded: the highest letter's next number, the rules' `S7` → `S8` example read literally, which can collide with an item of an unrecorded list.  `record.Record.redesignate`, `--as` and `--fka`.

**M14 — Sub-items count toward the tiers.**  "Every live notice or question row counts toward the reporting tiers, sub-items included."  Discarded: counting top-level items only.  `report.render`.

**M15 — `<id>` and `<id>-ext` are one item.**  "`<id>` and `<id>-ext` always name the same item, wherever either is written: in a report, in a command, in the user's reply, or in the designator column of an older record (`H2-ext` is read as `H2`).  A record holding rows for both `V1` and `V1-ext` holds one item twice, and `check` reports it."  Discarded: treating `-ext` rows as separate items, and rejecting such records.  `designator.parse`, `record._LABEL`.

### Pending approval

None.

## Principles

- **Mechanics in code, judgment in prose.**  The script never decides what the rules leave to judgment or to the user: whether two items are the same, whether to promote a finding, whether a message answers a question.  Where a mechanical rule runs out it raises `DecisionNeededError` (exit 3) with a message the agent can put to the user.
- **The files stay the source of truth.**  Plain text, readable and editable by hand, with no hidden state.  Every call re-reads them, so edits made meanwhile by the owner or another session are seen.
- **No git writes.**  The script only reads from git.  `desig paths` prints what to name in `git commit --only`; committing stays with the agent under the commit rules.
- **Nothing is reconstructed.**  The session comes from `$CLAUDE_CODE_SESSION_ID`, the turn from the log, and citations from `git log`.
- **All or nothing.**  Each command, and each `apply` batch, runs in one transaction: lock, read, change in memory, write atomically, or write nothing.
- **Standard library only.**  Python 3.10+, Google style, single quotes; ruff runs from pre-commit.

## Architecture

**Finding the session** (`session.py`).  The id is `--session` (a full id or a unique prefix of one in `~/.claude/sessions/`) or `$CLAUDE_CODE_SESSION_ID`.  The log is the newest of the copies it may have: the one named in `~/.claude/sessions/<id>`, which `desig` points at the log where it can write that file, and every `*__<id>.md` beside it or in `<git root>/docs/user_inputs/`.  The newest turn wins, because a `/rename` leaves the old copy behind and the sessions file may be stale where it could not be written.  Copies tied on the newest turn are the same log if their entries are identical, and the one written last is taken; otherwise `desig` refuses.

**Keeping the log** (`inputs.py`).  `desig` is the only writer of the session's user-inputs log, and the only source of turn ids; no prompt hook writes the log, numbers turns or injects a turn id, so the two cannot disagree.  (The owner approved this at turn 22.20261202T200116 of session <session-id>, list AK.)  Every command first copies into the log, under `.<log name>.lock` beside it, each user input in Claude Code's transcript (`~/.claude/projects/*/<id>.jsonl`) that is later than the log's last stamp, numbered one more than the highest in the log, so a session already in progress keeps its numbers.  A turn is every user-side entry except tool results, harness-injected context, compaction summaries and subagent traffic; `!` commands and slash commands count.  The sync creates the log when there is none.  It follows a `/rename` by writing a copy under the new title, adding new entries there, and leaving the old log where it is, frozen, so that a copy already committed is not disturbed.  `turn` and `input --text` do not write the synced entries.  A transcript that cannot be read makes every write command refuse, unless `--turn` is given; `input --text -` then records a prompt the agent transcribes, marked `(agent-transcribed)`.  A global git ignore file should ignore `docs/user_inputs/.*.lock`.

**Using the turn.**  The agent runs `desig turn` once at the start of each response and passes the id it prints as `--turn` to every `desig` call in that response, so that input arriving while it works -- a `!` command, a queued prompt -- does not move the turn its items are recorded under.  Every command that writes the record, and `report`, refuses without `--turn`.  `--turn` may name any turn in the log, not only the newest; one the log does not hold is refused.  Without `--turn`, the read-only commands use the newest turn in the log.

**Following the session to another project.**  A session resumed in another worktree or repository keeps its id.  Unless `--root` is given, every command except `turn` and `input --text` takes the git root of the session's working directory, as the transcript's latest user entry records it, and when that is not the project holding the log, copies the log into that project's `docs/user_inputs/` under the same name and the record beside it, leaving the old copies where they are, frozen.  `desig` says so on standard error, and points `~/.claude/sessions/<id>` at the new log where it can.  The working directory is the session's, not `desig`'s own, so a `cd` moves nothing.  A log already there is kept when it is this session's and at least as far along, and replaced when it is behind; one belonging to another session, and a record already there with different contents, raise `DecisionNeededError`.

The project root is the directory that holds the log's `docs/`, else the git root of the working directory, else `--root`.  The record is `<root>/docs/designators/<id>.tsv`, or `<root>/docs/designators/discard/<id>.tsv` for a `DISCARD` session, whose name the log's filename carries; A global git ignore file should ignore that directory.

**Moving the record on a rename** (`record.relocate`).  A rename keeps the session id, so it leaves the record where it is unless it adds or drops `DISCARD`, which changes the directory.  Every command that looks up the session first checks the other directory, except `turn` and `input --text`, which write no synced entries and leave the record alone: if the record is there it is moved with `os.replace`, under the locks of both paths, and a `# moved from <old path> at turn <turn>: session renamed to '<name>'` comment is added above the header row.  `desig` says so on standard error.  It never merges: with a record in both places it refuses.  It never deletes a committed file: a tracked source raises `DecisionNeededError`, so the user decides whether to move it by hand.

**The record** (`record.py`).  A `Record` holds every line of the file: comment and blank lines as text, rows as `Row` objects, and damaged lines as text that is reported by `check`.  A `Row` keeps its original line in `raw` until it changes, so unchanged rows are written back byte for byte.  A damaged row still reserves its series, so allocation never reuses it.  A record with format problems is never written to; repairing it is a hand edit.

**Allocation.**  Series order is length, then alphabetical, skipping everything that contains `Q` and the two-letter `Z_` block.  A new series is the successor of the highest series in use (`designator.next_series`), so gaps are never refilled.  Sub-markers are letters at the first level (skipping `q`) and roman numerals at the second.  The rules show nothing deeper, so a third level raises `DecisionNeededError`.

**Transactions.**  `open_record` takes an exclusive `flock` on `.<record name>.lock` beside the record, so any process allowed to write the record, a sandboxed session included, can take the lock, and two sessions sharing one record take the same one.  A read of a record whose directory does not exist yet takes no lock, rather than creating the directory to hold one.  A global git ignore file should ignore `docs/designators/.*.lock`.  It then reads, yields, and writes the record through a temporary file and `os.replace` only if the body returned normally.

**The report** (`report.py`).  Blocks come in the fixed order DECISIONS TAKEN, LIKELY RESOLVED, NOTICES, QUESTIONS, WARNINGS, and a block with nothing in it is omitted.  DECISIONS TAKEN holds the decisions born this turn.  The tiers follow *How much to report in chat*:
- 8 or fewer live items: every item in full.
- 9 or 10: one line each, with a line naming the record.
- 11 or more: the same, plus the heading marker and a LIKELY RESOLVED section immediately before NOTICES, filled from `--likely`, or "None judged resolved.".

Items are ordered by the born turn of their top-level item, then by designator; an item born `--` comes after every item with a turn.

**Exit status.**  0 done; 1 refused, nothing changed (`RefusedError`); 2 usage error; 3 the user must decide, nothing changed (`DecisionNeededError`).

**A failed call is never silent.**  Any call that exits non-zero, a usage error included, prints `NOTHING WAS RECORDED`, and appends the call (its arguments, its standard input for `apply`, and the error) to two failure logs.  The first is `.<session-id>.failures.log` beside the record, which a sandboxed session can write because it can write the record; a global git ignore file should ignore it, so it is never committed and the citation hooks never see it.  When the call failed before the session was found, that copy goes in `docs/designators/` under `--root` or the git root of the working directory, and is skipped outside git.  The second is `~/.claude/desig-failures/<session-id>.log`.  A copy that cannot be written does not change the exit status or hide the error.  The message names the first copy saved, and names a copy that failed only when an earlier one also failed or none was saved.  The message adds that a command chained after it with `&&` did not run either, which is how a note can be lost without `desig` ever seeing it.  Several changes are safer as one `apply` batch, whose whole text is saved if it fails.

## The record as desig writes it

A new record opens with comment lines: session id, session name, log path, worktree and branch, and a line naming the kinds.  Then comes the header row `designator kind state born closed summary`, tab-separated.

- **Kinds.**  `N` notice, `Q` question, `D` decision taken, `L` chat-list letter.
- **Born.**  The turn an item was first aired, or `--` for an item recorded with `--as`, whose turn is not known.  A `--` row never counts as a turn's list under M1, though its series still counts as used.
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
- `note --as <label> "<text>"` and `ask --as <label> "<text>"` record a live item that was already aired under `<label>` but never recorded, for instance because `desig` failed that turn.  No attempt is made to say which turn aired it: its `born` column is `--`.  It refuses a label already in the record, a bare series, a label in the `ZA`–`ZZ` block or containing `Q` (those go through `coin`), and a sub-label whose parent is missing or of the other kind.  Ending one uses the ordinary commands at the current turn.  The agent uses `--as` only when the user asks for it in that turn.  `decide` takes no `--as`, since a decision is never tracked.  In `apply`: `note --as <label> <text>`.
- `sub <id> "<text>"`, `extend <id> "<text>"`, `revise <id> "<text>" [--dropped … --authority …]` change live items.
- `ack`, `retire`, `close`, `dismiss <ids or ranges> [--why …]`, and `answer <id> "<text>"`, end items.  `ack` on a question is a read-receipt and changes nothing.  A range such as `KK1-KK7` covers the live top-level items in it.
- `coin <label> "<text>" [--fka <old>] [--outside-block]` records a designator the user coined as a live notice under their label, born this turn.  It refuses a label already in the record, a sub-label, and a label in the agent's own series unless `--outside-block` says the user wrote it; `--fka` carries an old label the user gave, written `ZA6 (FKA ZA5)`.  With `--outside-block` it also writes an `L` row headed `Coined by the user` for that series, the first time the series appears.  In `apply`, `coin <label> <text>` takes no flags.
- `redesignate <id> [--as <label> [--fka]]` gives an item a new label, keeping the old one (M13).  `--as` takes a label the user named; `--fka` writes the old one as `(FKA <old>)`, for a user who wrote it that way.
- `list new "<heading>"` prints the next series for a chat list.  `list reserve <series> "<heading>"` records one already spoken for: a quoted foreign label, or a list aired before this ledger existed.  For the latter, `--turn` may name the earlier turn that aired it.
- `report [--likely ID=WHY]... [--warn ID=TEXT]...` prints the report to paste verbatim as the last thing in the response.
- `status` shows the session, turn, live counts, tier and next series.  `paths` lists the files to commit, and nothing for a `DISCARD` session.  `check [--file PATH]` validates a record.  `cite <rev>...` prints `<sha7> @<author date>`.
- `apply` reads a batch of one-line operations from standard input and applies them all or none.  It accepts every command above except `revise`, `report` and the read-only ones.

A typical turn:

```sh
T=$(desig turn)                              # once, at the start of the response
desig --turn "$T" apply <<'EOF'
ack B2 B3
answer C2 (c) plus (d)
decide Filed TODO-B26 in section B
note **The design settles twelve open points.** ...
EOF
desig --turn "$T" report --likely B4='done in 609a32d'   # paste verbatim at the end
git commit --only <files> $(desig paths) -m '...'
```

## Behaviours the rules do not spell out

These are contained choices made while building, listed so that they can be revisited.  None of them decides anything the rules leave to the user.

- `ack` on a question exits 0 with a read-receipt message, so a batch that mirrors an `ACK` naming both kinds still succeeds.
- A range that covers no live item, and a designator that names nothing, raise `DecisionNeededError`, as *Lifecycles* asks ("names an item you cannot resolve — ask").
- A row in the user's `ZA`–`ZZ` block, or any series containing `Q`, never counts as the turn's list under M1, so a label the user coins this turn does not pull the agent's new items into the user's block.
- A series marked `Coined by the user` is the user's however it is spelled: it never counts as the turn's list under M1, it does not raise the high-water mark that the next fresh series follows, and it is never handed out.
- An old label shared by several rows names none of them on its own: it raises `DecisionNeededError` and lists the rows, so that the user says which.
- `paths` leaves out a file outside the project root and a git-ignored file, and says so on standard error.
- `one_line` marks a cut with `…`.

## Maintaining desig

- **Code, tests and this document change together, in one commit.**  A behaviour change without its paragraph here is a defect.
- **The rules come first.**  When `claude/rules/turnstyle.md` changes a rule this script implements, change the script and this document to match.  When they already disagree, raise it as a notice and let the owner decide whether the script or the text changes (M12).
- **New interpretation rules need approval first.**  Surface the exact text to the owner, file its risks in `docs/TODO.md`, and write it here as the next M number only once it is approved.  Until then, list it under *Pending approval*.
- **Every rule has a test class.**  Name the class for the rule, and run `python3 bin/tests/test_desig.py` before committing.
- **Keep the record format additive.**  Older records must keep parsing.  Never rewrite another session's record; `check` on one is informational.
- **No new dependencies and no git writes.**
- **Keep `.claude/rules/desig-spec.md` in step with *Where things are*.**  Its `paths:` list is what makes Claude Code load it when a session reads or edits one of these files with a tool, or views one with a single-file `cat`, `head`, `grep` or similar.  The documented triggers do not include `sed -i`, a piped command, or an `@` mention.

## Trying it in a worktree

`desig` on `PATH` is the copy in the checkout whose `bin/` is on `PATH`.  To try another worktree's version, call it by path, for example `<worktree>/bin/desig status`.  To try a change without touching a real record, copy the record into a scratch directory and pass `--root <dir>`: the record is then `<dir>/docs/designators/<id>.tsv` (under `discard/` for a `DISCARD` session), while the session and turn still come from the live session.
