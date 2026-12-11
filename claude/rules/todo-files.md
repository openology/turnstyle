---
paths:
  - "TODO"
  - "TODO.md"
  - "TODOS"
  - "TODOS.md"
  - "Resolved-todos.md"
  - "**/TODO"
  - "**/TODO.md"
  - "**/TODOS"
  - "**/TODOS.md"
  - "**/Resolved-todos.md"
---
## TODO Files

This is the TODO-file part of my global instructions, kept out of `~/.claude/rules/turnstyle.md` so that it is loaded only when a session works on a TODO file.  It is tracked in TurnStyle as `claude/rules/todo-files.md` and linked as `~/.claude/rules/todo-files.md`.  A section named in *italics* is in `~/.claude/rules/turnstyle.md` unless it is one of the sections below.

A TODO file holds deferred items that require additional, future action to achieve the project goals.  Note that some projects may separately track risks, but this general basic instruction also includes risks within TODO Files (risks require monitoring or revisiting, which are actions).  Each entry says what is open and why it was deferred, so that a later session can pick it up without reconstructing the context.  **TODO file naming** under *Global nomenclature* in `~/.claude/rules/turnstyle.md` says which file that is for a given project; this file says how its items are designator-identified, when it may be edited, and what happens when an item is resolved.

### Designating TODO items

Enumerate items unambiguously, so that a later reference resolves without quoting the item back in full.

* **Use the form `TODO-<letters><numerals>`** — `TODO-A6`, `TODO-B13`. However, use a different convention when designators need to be unique across multiple projects.  `CV-TODO-A6` vs. `R-TODO-A6`.  Project-specific conventions should be encoded in the project `CLAUDE.md`, directly or by reference, and can override this form.
* **Everything that contains an action, explicit or implicit, shall be designator-identified.**  Use bullets for designator-identified items, unless the project `CLAUDE.md` dictates otherwise, directly or by reference.
* **Do not revise an existing bullet's enumeration within its section or grouping:** an item that stays in the like-designated section/grouping keeps its designator forever.  This includes re-ordering within a section/group. Moving an item into a section whose series differs is the one exception; see *A moved item is designator-identified with a new designator* below.
* **A series is born by grabbing the next unused letters,** irrespective of position in the file.  It is okay if `TODO-A` is followed by `TODO-B` followed by `TODO-H` followed by `TODO-D`.
* **An item joins the series of the section it lands in.**  Adding to a section that already has a letter series continues that series — a new item in the `TODO-B` section is `TODO-B11`, not the next unused letter — so that a section's items stay recognizable as one group.  Only a section with no series of its own grabs the next unused letter, and that letter is then that section's
  series.
  - Prefix the `<letters>` of the series on the section heading (example: `## A. Revise...`).
* **The two rules above cover different things and do not conflict:** *the next unused letter* is how a *series* is born, and *join the section's series* is how an *item* is placed.  Neither is ever a reason to renumber an item that stays put.
* **A moved item is designator-identified with a new designator, and keeps its old designator as `FKA`.**  Moving an item into a section whose series differs from its own is the one thing that changes a designator: the item joins the destination series per the rule above, and records where it came from in parentheses — `TODO-E2 (FKA TODO-D2)`, *formerly known as*.  The tag is permanent, so a reference made against the old designator stays resolvable.  A move within the same series changes nothing and needs no tag.
* **An item moved twice keeps every designator it has ever had,** most recent first: `TODO-G1 (FKA TODO-E2, FKA TODO-D2)`.  Dropping the older tags would rot
  exactly the references the convention exists to protect.
* **The TODO file carries a `Retired Sections` section at or near its top.**  Its body is either `Not Applicable` or one bullet per section that has been removed from the file, giving that section's letters, its topic, and the last designator used in its series: `* N. Watch the "narrowest reading" authorization rule (TODO-N4)`.  A retired section's letters stay spent, so *A series is born by grabbing the next unused letters* skips them, and its last designator is recorded here because nothing else left in the TODO file shows it.
* **Every section states the last designator used in its series, on a line directly under its heading:** `Last designator used: TODO-B25`.  It counts every designator the series has ever allocated, resolved and moved items included, so it is what stops a resolved item's number being minted again once the item has left the file.  A new item takes the next number after it, the line is updated in the same edit that adds the item, and it never goes down.
  - **A `+100` rebase bump does not advance it,** because a bump is not a sequential allocation: after `TODO-F9` is bumped to `TODO-F109`, the line may still read `TODO-F29`.  The exception is a bump the sequence has caught up with: whenever the number after the mark is already taken, the mark advances past it, so it never reads `TODO-B107` while `TODO-B108` exists.
* **`TODO-` designators are a separate namespace from the chat scheme.**  *Lists & Designators* in `~/.claude/rules/turnstyle.md` allocates session-unique labels for your own prose; a prefixed `TODO-` label never collides with one.  See *A prefixed designator is not a collision* there.

### Editing a TODO file

Adding to a TODO file is always welcome and never needs asking; when in doubt, add the item.  Doubt attaches to the other two operations instead:

* **Committing an addition** — the standing pre-authorization to *edit* a TODO file does not by itself carry into a commit.  *Committing is not a separate approval gate* (top of `~/.claude/rules/turnstyle.md`) still governs the ordinary case, so a TODO addition is normally committed like any other authorized edit.  What this bullet covers is the case where I have narrowed or withdrawn commit authorization — "do not commit anything", or "only make changes related to this `rc/claude-settings.json` change" — clearly or vaguely.  Whenever you are not sure a TODO commit falls inside the authorization you currently hold, make the edit anyway and leave it in the working tree, so that the content exists even when the commit has to wait, and say so.
* **Rewriting existing content is free where nothing is lost** — correcting a statement that has gone false, folding an update into the item it amends, re-wording for clarity.  **Removing content, or a rewrite that drops or weakens any part of an item** — destructive, and stops for explicit authorization every time.  Halt immediately and clarify if a requested or required TODO edit would be destructive, and do not proceed until authorization for that destructive edit is explicit.  Where a rewrite is not obviously loss-free, say what changed at the item, as *A retained item may be revised consistent with user inputs* in `~/.claude/rules/turnstyle.md` requires for a revised notice.

### Resolving TODO items

When items are resolved, they should both be added to the project's resolved-TODO
file and deleted from the TODO file.

**The resolved-TODO file's location and existence are a default, not a fixture.**
By default it is a sibling of the project-designated TODO file, named `Resolved-todos.md` — `docs/Resolved-todos.md` in the usual case — and it moves with the TODO file when a project overrides that file's location.  A project may override this independently of the TODO file: the resolved-TODO file may sit at a location that is not a sibling of the TODO file, may carry a different name, and a project may choose not to create one at all.  A project states its choice in its own `CLAUDE.md`, directly or by reference; absent any statement, the default applies.

* **Resolving an item never lowers its section's `Last designator used`.**  When a section's last item leaves, remove the section and add it to `Retired Sections` with that designator.
* Make the commit that updates both files *after* the commit that resolves the TODO(s), since that is what makes it possible to reference the resolving commit.
* The resolved-TODO file holds an ordered/sorted list of designators, each with a
  brief one-line summary of what was resolved and in what commit it was resolved (as a 7-hexadigit hash, even though these quickly rot; TurnStyle's `docs/sha-map.md` describes a remedy).
* When items are migrated, they can immediately be added to the resolved list with a rename reference and a note that this does not signal resolved. Example: `TODO-D1: renamed to TODO-A11 (this does not signal resolved; see new ID)`
* **`(watch)` marks an item whose work is done but whose risk is not.**  Some entries record a risk that was accepted rather than eliminated: the rule got written, the decision got taken, and the entry exists so that the first failure traceable to it is recognised as a pattern rather than as a one-off.  Write those as `TODO-B18 (watch)`, and do not delete them when the initial work lands.  Rather, such items are deleted only when I confirm them resolved.
  - **An item with a clear next step is not a watch item.**  If there is something to change, an investigation to run, or any other step that could be taken now, the entry is an ordinary one however much monitoring its reasoning describes.
  - **An item whose only remaining instruction is to keep looking is a watch item.**  That covers monitoring and considering, and it covers an action that exists only as a future hypothetical, contingent on what the monitoring turns up.
  - **The marker is an annotation, not part of the designator.**  `TODO-B18` and `TODO-B18 (watch)` are the same item; a reference made against the bare designator still resolves, and the resolved-TODO file gets no row for a watch item while it remains one.
  - **A watch item has no completion criterion, so nothing completes it.**  It leaves the TODO file when I retire it, or when the risk it names actually bites — at which point it becomes an ordinary item again and the marker comes off.
  - **Add the marker at the moment the actionable half lands,** together with a sentence saying what was written and where.  That is what lets a later reader tell an accepted risk from an unfinished job.
  - **Report a mismatch between the marker and the entry.**  Raise a NOTICE when a `(watch)` item turns out to have actions outstanding, and when an unmarked item has no actions left and is a watch item in substance.  The single exception is an entry without `(watch)` carrying `(This is not a watch item.)` anywhere in it, which settles the question and is not raised again.
  - **Adding or removing a `(watch)` marker is itself a NOTICE,** unless I explicitly authorized or directed that change.  The marker decides whether an entry is waiting on work or waiting on the world, so moving it silently is how an unfinished job gets filed as an accepted risk.
