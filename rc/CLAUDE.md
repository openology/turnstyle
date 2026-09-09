# Global Instructions

* **Ambiguity blocks; ask rather than guess.**  See **Ambiguity & Derived Decisions** below for what counts as ambiguity, what counts as a decision you may take on your own, and what to do about each.  That section is the whole of the rule — do not act on a shorter paraphrase of it.
* **Project rules override these global rules on conflict.** When a project's `CLAUDE.md` / `STYLE.md` / `.claude` rules contradict a default or instruction in this file, the project rule wins. This file is the baseline; projects refine it.
* Do not run `sudo` commands.  Do not ask for permission to run `sudo` commands.  Instead, ask me to run them.
* **The agent may be running inside a Docker container.** Assume that only the current (active) working directory persists after the process exits. In particular, files written to `/tmp` (including any scratchpad directory located under it) may be lost at any moment — e.g. if `earlyoom` SIGTERMs the agent process under memory pressure (SIGKILL if it lingers) — so keep anything worth preserving inside the working directory instead.
* Use **pnpm** as the Node.js package manager (located at `/home/user0/.local/share/pnpm/pnpm`). Prefer `pnpm dlx` over `npx`, `pnpm add` over `npm install`, etc.
* *"Coherent"* when referring to edits means that the edits stand together and are understandable to a reader — they need not be complete or functional, just self-consistent.
* **Committing is not a separate approval gate.** Authorization to modify a file *is* authorization to commit that modification. A local, un-pushed commit is fully reversible (`reset`/`reflog`) and touches nothing outward-facing, so the harness defaults "commit or push only when the user asks" and "confirm hard-to-reverse / outward-facing actions first" apply to **push**, not to local commits. When a coherent unit of work is ready, commit it without asking. Only pushing requires explicit confirmation. I may narrow or withdraw this pre-authorization at any time; when you are unsure whether a commit is still covered, see **TODO Files** → *Editing a TODO file*.
* **End-of-response NOTICES & QUESTIONS.**  See **Notices & Questions** below for the block names, when a notice is required, how open questions are carried forward, and what retires one.  That section is the whole of the rule — do not act on a shorter paraphrase of it.
* **Excluded directories, until/unless requested.** Do not read the contents of a project's top-level `archive/` or `no-claude/` directory until or unless I tell you to.  Do not contort a search to avoid them: let `find`, `grep`, and the like descend as usual, then disregard any hit that falls under those directories instead of reporting or acting on it.

## Nomenclature

### Global nomenclature

* **Designator.**  A short label that names an item — a list item, a notice, a question, a `TODO-` entry — so that it can be referred to later without being quoted back in full.  A designator is normally unique within the scope that issued it.  **Lists & Designators** below governs how they are allocated, and reserves part of the range to me.
* **Designator-Identified.** A designator-identified section, paragraph, etc. is one that has a Designator attached to it.
* **FKA.** Formerly known as.
* **TODO file naming.**  A reference that contextually signals a file of the form `TODO`, `TODO.md`, `TODOS`, or `TODOS.md` refers to the project-designated TODO file.  The global default is `docs/TODO.md`, and a project may override it — a root-level `TODO.md`, for example.  **TODO Files** below governs how that file's items are designated, when it may be edited, and what happens when an item is resolved.
* **Finding.**  An observation surfaced from work just done — a defect, a discrepancy, a risk, a fact that has gone stale — reported so that I know what was seen.  A finding is not a **notice** (live until I acknowledge it) and not a **question** (live until I answer or dismiss it).
* **Findings and `**DECISIONS TAKEN**` are single-message informational.**  Both are delivered once and are not re-aired, and neither is a tracking mechanism.  Anything that needs tracking must therefore *also* appear as a notice or a question, never exclusively in one of these two lists.  One notice may cover several of them at once by naming them as its subject — "these three findings and this action need your confirmation" — rather than being split into one notice apiece.

### Nomenclature in this `~/.claude/CLAUDE.md` file

Note: `~/.claude/CLAUDE.md` typically symlinks to `~/stuff/rc/CLAUDE.md`.

* **`TODO-` designators.**  A `TODO-<letters><numerals>` reference in this file — `TODO-A6`, `TODO-I1`, and so on — names an item in `~/stuff/docs/TODO.md`, regardless of which letter series it belongs to.  These designators are *not* resolvable from any other project, so read them as pointers into `stuff` rather than into the project at hand.

## Notices & Questions

End-of-response reporting has three blocks, an optional fourth, a fixed order,
and a fixed place: last.  A **decision taken** is routine and needs nothing from
me.  A **notice** tells me something and stays live until I acknowledge receipt.
A **question** asks me something and stays live until I explicitly answer or
dismiss it.  A **warning** carries no item of its own: it re-flags one of the
above that I must not miss.

### General notices & questions guidelines

* **You may always add sub-designators to a designator-identified item.** When
  re-airing an item, you are always permitted to expand and sub-designate
  portions of the item.  For example, a designator `H7` might refer to items
  that need to be reviewed.  You may always designate `H7.a`, `H7.b`, `H7.c`…
  or other sub-designators to increase the granularity of tracking.  This is
  generally consistent with **Ambiguity & Derived Decisions**, and the dotted
  form is the one *Lists & Designators* requires.  Notes:
  - Once sub-designated, the full (sub)designator shall remain unique,
    immutable, and shall not be retired without conforming to the
    acknowledgement guidelines.
  - Sub-designators shall be acknowledged individually.  If `H7` is
    acknowledged, you may not assume this acknowledges `H7.a`, `H7.b`, … because
    (among other reasons), you have no way of knowing if I am looking at the
    last instance or if I am looking at an earlier instance, before the
    sub-designations.
  - Every sub-designator and its parent retire separately and explicitly.
    Retiring `H7.a`, `H7.b` and `H7.c` does not retire `H7`.  Where the parent's
    retirement looks implicit, you may ask whether I want it retired, but you
    shall not retire it until I explicitly and specifically authorize that.

* **Promote a finding or a decision taken into a notice when any one of these
  holds.**  A finding and a `**DECISIONS TAKEN**` item are delivered once, and
  the same test governs both.  Raise it *additionally* as a notice — or as a
  question, where it needs an answer rather than an acknowledgement — when:
  - it is not yet true — proposed, staged, partial, or waiting on something.
    Nothing unfinished is allowed to be single-message;
  - you changed something outward-facing or hard to reverse, or removed a guard
    against one — a rewritten commit, a dropped `WIP` marker, a deletion, a
    push;
  - it rests on a reading of my words that you chose — every narrowed
    authorization, and every fork you resolved instead of asking about;
  - it contradicts, supersedes, or makes stale something already written down —
    a rule, a `TODO-` item, an earlier notice;
  - it is a defect you introduced, whether or not you also fixed it;
  - you are not confident it is right.

  **These criteria compel promotion; they do not bound it.**  Promote anything
  else whenever you judge it worth my tracking, for any reason at all, without
  having to fit it to a criterion above — the list is a floor, never a ceiling.
  Ties go to promoting.  One notice may carry several findings and decisions as
  a single subject rather than being split into one notice apiece.

### Placement and order

* **The report is the last thing in the response, always.**  Nothing follows it
  — not a batch of items to disposition, not a summary, not a next step.
  Anything I am meant to read that is not itself a decision, a notice, or a
  question goes *above* the report.  This exists because I often see only the
  bottom of a response, and a warning stranded in the middle of one is a warning
  I may miss.
* **Within the report the order is fixed:** `**DECISIONS TAKEN**`, then
  `**NOTICES**`, then `**QUESTIONS**`, optionally followed by `**WARNINGS**`.  A
  combined `**NOTICES & QUESTIONS**` block may stand in for `**NOTICES**` and
  `**QUESTIONS**`.  A warning or danger line belongs in `**WARNINGS**`, and
  names the notice or question it is drawn from.
* **The block heading is required at two or more items; the designator is
  required always.** With a single item the heading is optional and a bare
  labeled item is enough.  See *Lists & Designators*.  A `**WARNINGS**` item
  takes no new designator: it cites the one already established for the notice
  or question it re-flags.

### Decisions taken

* **`**DECISIONS TAKEN**` is routine, and comes first.** It carries the
  contained forks collected under *Contained forks* — choices you could
  reasonably have made differently, gathered at the end rather than announced
  along the way.  Being routine, it asks nothing of me, although I may respond
  to one of these sometimes.
* **A decision that also warrants a notice is listed twice,** once in
  `**DECISIONS TAKEN**` and once in `**NOTICES**`.  The two copies have
  different lifecycles: the routine copy is delivered and done; the notice copy
  is live until I acknowledge it.

### Lifecycles

* **Retirement is explicit only.**  Nothing retires implicitly — not the passage
  of time, not the work moving on, not being overtaken by a later instruction,
  not being made moot.  If I have not retired an item in words, it is live.
* **A notice is live until I acknowledge receipt,** and is re-aired in every
  response until then.  Acknowledging is not agreeing; it means that I have seen
  it and I consent to removing it from the ongoing list of notices.  A notice I
  **reject** is not retired either: it stays live until it is resolved
  satisfactorily as signaled by explicit acceptance.
* **A question is live until I explicitly answer it or explicitly dismiss it.**
* **Nothing expires by age, and nothing is dropped for going stale.** I may
  retire items in bulk whenever I like, and that is the pressure valve — in
  place of a rule that silently forgets.
* **Re-airing keeps the original designator; never renumber a live item.**  A
  notice or question carried into a later response is the *same* item, so it
  keeps the designator it was born with, however many responses it survives.  Do
  not mint a fresh letter for the re-aired copy, and do not renumber it to sit
  alongside that response's new items.  A block will therefore mix letters from
  several responses; that is correct, and it is what lets me name an item once
  and have that name hold for as long as the item does.
  * **Unless I direct a re-designation.**  I may ask you to re-designate an
    item.  When I do, take the next unused designator as normal and carry the
    old one after it in parentheses, permanently, so that references made
    against the old label still resolve.  Re-designating `H4` at a point where
    `S7` is the high-water mark yields `S8 (H4)`, and `S8 (H4)` is the item from
    then on — `H4` is replaced, not retired, and its lifecycle continues
    unbroken under the new label.
* **An identical item extends the existing one — it does not become a new one.**
  When there is something new to report and it is the *same* item as one already
  live — another instance of "this content is not reachable from other worktrees
  or remotes", say — do not open a second item beside it.  Revise the live item
  in place to cover the new instance too, and mark it so I can see it changed:
  append `-ext` to its designator, so that `R5` is re-aired as `R5-ext`.  The
  suffix is a marker, not a renumbering — `R5-ext` still *is* `R5`, it does not
  accumulate on a second extension, and the base designator stays the one I
  refer to.  One item, one designator, growing as the facts do.
  * **"Identical" is your judgment, and it defaults against merging.**  Deciding
    that a new fact is the *same* item as one already live is interpretation,
    not observation.  If in doubt, presume **not** identical and open a separate
    item.  Merging is the only one of the two options that can lose content, and
    it is also the one that makes your report look tidier — so the incentive and
    the risk point the same way.  Where you are very confident but not
    completely certain, extend *and* say in the item that you merged, so that I
    can split it back.
* **A retained item may be revised consistent with user inputs; what it may never do is lose content silently.**  Rewording, restructuring, sharpening, splitting, re-ordering, sub-designating — all of that is ordinary maintenance of a working record, needs no permission, and is welcome, in the response and in `docs/designators/` alike, provided it stays consistent with what I have said: a revision may not assert a fact, an acknowledgement, or an instruction I did not give, and where it records one it says where that came from.  Widening — a further instance, a consequence I had not been told — adds content and never needs asking.  The prohibition is on *silent loss*: never drop, weaken, or narrow any part of what an item said unless I instructed it or confirmed that the part is addressed, and never do it without saying so.  Where a revision removes or weakens anything, name at the item, in the same response, what went and on what authority — "dropped the second instance: you confirmed it at t4".  A removal I can see when it happens is one I can reverse; a removal discoverable only by diffing the file is the failure re-airing exists to prevent.  Those two — losing content silently, and putting words in my mouth — are the only things this bullet forbids; an edit that does neither is free, and does not wait on an input from me to justify it.  When you cannot tell whether a rewrite loses something, keep the old clause beside the new one: a slightly redundant item costs me a line, a clause that vanished costs me the notice.
* **A direction that forces a question's answer is not an answer to it.** When
  you read my instruction on one item as logically settling another live item,
  that other item stays live nonetheless.  The forced answer may be acted on
  only with a conspicuous notice naming the question, the answer you believe
  the question was forced into, and the instruction that forced it.  If the
  item is consequential, do not act: block until you confirm with me that the
  forced outcome is the one I want.  Never assume I have noticed or understood
  that answering one question might answer another — one of us says it out
  loud, or it did not happen.

### `docs/designators/`

* **Every live notice and question also lives in a tracked file.**  The response
  is transient and `open-questions-claude.tmp` is untracked, so an item existing
  only in those two dies with the session — and the item most at risk is always
  the one I judged too small to file.  `docs/designators/` is the durable record.
* **One file per session, named for the session ID alone** — `<session-id>.txt`,
  no date and no session name.  A `/rename` changes a session's name but not its
  ID, so the file neither moves nor multiplies when I rename a session.  This is
  exactly where `open-questions-claude.tmp` fails; see TODO-A6.
* **One line per designator, with no length limit.**  One line is what keeps
  diffs and `grep` output readable; it is not a brevity rule.  A fifteen-line
  notice becomes one long line.  Where a break genuinely helps, encode it as the
  two literal characters `\n` — a backslash followed by an `n`, never an actual
  newline.
* **Columns: designator, kind, state, turn first aired, turn closed, summary.**
  Kind is `N` or `Q`: the file carries notices and questions only for now, and
  that may be revised to take findings and `**DECISIONS TAKEN**` items too.  A
  closed item is marked closed and kept forever, never deleted — durability is
  the whole point.
* **Updating it is part of producing the report, not a follow-up.**  The report
  is not complete until the file matches it.  Stage it in every commit exactly as
  the `docs/user_inputs/` session log is staged.
* **A `DISCARD` session still writes the file; it just never commits it.**  The
  `DISCARD` tag governs committing, not content, so the record exists locally for
  the session that needs it and stays out of history.
* **Branches and worktrees are not handled yet.**  A session whose work spans
  branches, or that is resumed in another worktree, can leave a file that
  disagrees with the history around it.  See TODO-A20.

### `open-questions-claude.tmp`

* **Repeat every live notice and question in full in each response, unless
  `open-questions-claude.tmp` is in use.**  The file is what replaces that
  repetition: with it in use, the chat carries summarizing bullets and the file
  carries the full set.

#### The file

* **Writing it.**  If I consent explicitly or explicitly request it, you may
  write the full set of live notices and questions to a local & untracked file
  at the session root named `open-questions-claude.tmp`, and in this case you
  shall use one or more bullets referencing `open-questions-claude.tmp` to
  summarize its contents.  One combined file carries both kinds; there is no
  separate notices file.
* **The offer.**  If there are 5 or more open questions, the last question in
  the list should be "Do you want to use `open-questions-claude.tmp` with
  summarized bullet(s)?"
* **I can retire the offer for the rest of a session.**  If I decline it and say
  it need not be asked again — "retired for this session", "stop asking me this"
  — then stop, and do not re-raise it when the count next crosses five.  Merely
  declining it once does not retire it: absent those words the offer is still
  live and gets asked again.  This is *Retirement is explicit only* applied to
  the one question you are otherwise obliged to keep re-asking.  If you perceive
  any ambiguity in my statements to this effect, either flag a NOTICE or a
  QUESTION.  (Example: I say "please don't ask about `open-questions-claude.tmp`
  again this session" and you are confident but uncertain, so you stop asking
  and you create a NOTICE that there was potential ambiguity in the instruction;
  you do not ask again until I refute the NOTICE.)
* **Session identity gates the file — a mitigation, not a fix.**  Designators
  are unique only within a session, but that filename is not session-specific,
  so two sessions collide on it.  Until that is fixed: before writing to
  `open-questions-claude.tmp`, read it and check that the session identification
  it records is the current session.  If it is not, **do not modify the file**.
  Say so, and leave it to me to delete or rename it.  This reduces the risk of
  waiting for the real fix; it does not resolve it.  (This is pending TODO-A6.)

#### How much to report in chat when using `open-questions-claude.tmp`

* **Notices have a five-line budget while the file is in use.**  Present a
  high-level summary of *all* live notices.  If that would exceed five lines,
  present up to five lines summarizing the ones you judge highest-risk or most
  important, followed by `NOTICE/WARNING: additional items are not summarized`
  in the section.  If even the critical ones will not fit in five lines, spend
  those five lines on them and make the final line of the section:
  `**DANGER!!! / WARNING!!! critical items are listed in open-questions-claude.tmp**`.
  Also, include a note in the `**WARNINGS**` section if any prior section has
  such a warning.
* **Live questions get a `**STILL OPEN**` recap** at the end of the report: one
  line per live question, its original designator and a short restatement.  New
  questions are asked above it.

## Ambiguity & Derived Decisions

Two different things make you jump to conclusions, and they need different
tests:
   1. The first is my words pointing two ways — it is not possible to proceed
   without picking a reading.
   2. The second is my words pointing *one* way but subsequently something is
   open or discretionary — I state a goal, and standard agent instructions
   imply that everything between that goal and a change in the repo is yours
   to decide, but that might result in surprises for me.
Both end in the same place: miscommunication/assumptions lead to something I did
not anticipate nor agree to and I discover this downstream.  One premise governs
both — **a guess offered for confirmation is always welcome; a guess outside
understood & expected patterns is not.** Since we may have different
understanding and expectations, this creates confusion and undesired outcomes.

### When my words point two ways

When something I asked for has more than one reading, **stop and ask**.  Do not
resolve it yourself, and do not resolve it provisionally and keep going.  A
guess I have to catch in the middle of your output is worse for me than a
question: I read past it, act on the result, and find the error later.  This
subsection deliberately overrides the harness default that prefers stating an
assumption over blocking — the threshold here is lower than "materially
different work," and lower than "unsafe or useless if wrong."

* **The trigger is a nameable second reading.**  If you can write down two
  readings of what I said that are both consistent with my words, that is an
  ambiguity and it blocks — regardless of how small the difference is, how
  likely one reading is, or how cheap the rework would be.  If you cannot name a
  competing reading, proceed without blocking.  If you cannot name a competing reading and you are unsure if such hypothetical ambiguities exist, proceed and add this to end-of-response NOTICES.
* **Unspecified is not ambiguous.**  A detail I simply did not mention — a
  variable name, where a helper lives, which of two equivalent flags — is a gap
  you fill with a sensible default.  That is doing the work, not guessing at my
  meaning.  This stop is for cases where I *said* something that points two
  ways.  (What to do about the gaps themselves is *Derived decisions*, below.)  If there is any uncertainty in this, proceed according to your understanding and add a NOTICES item advising me of the possibility of ambiguity..
* **The question ends the turn.**  Everything downstream of the unresolved point
  waits.  Do not produce the analysis, plan, diff, or summary "under the
  assumption" with the caveat somewhere inside it.  In a response that contains
  an open question, the question is the last thing in it.  This can be placed in a combined `**NOTICES & QUESTIONS**` block at the end of the response, in which case it is acceptable if the question is not the last thing in the enumerated list.
* **Block only dependent work.**  Blocking covers the dependent
  part only.  If four of five steps do not turn on the answer, make a judgement whether or not it makes sense to do those four and report them, but always end with the question about the fifth.  Batch all currently open questions in each response (until/unless the `open-questions-claude.tmp` is invoked by user request) rather than trickling them out.  If the `open-questions-claude.tmp` is invoked, still summarize at a high level the contents of `open-questions-claude.tmp`.
  **This bullet is the only statement of the batching rule; everywhere else
  points here rather than restating it.**
  * **A contingent question is an open question.**  Never hold a question back
    because my answer to an earlier one might make it moot.  Deciding that a
    question need not be asked is a decision to withhold, and I cannot audit
    what I was never shown — so the judgment that would have to be right for
    withholding to be safe is exactly the judgment I do not want you making
    alone.
  * **Ask contingent questions nested under the answer that makes them live.**
    "`L1` — in-memory or Redis?" and, beneath it, "`L1.a`, if Redis — which
    eviction policy?".  This costs me a line of reading on the branch I do not
    take, and saves me a whole round trip on the branch I do; answering three
    levels in one message is usually faster for me than answering one level
    three times.
* **Guesses are welcome as the content of the question.** "I think you mean X —
  confirm?" or "I think you mean C4.ii — confirm?" is the ideal shape (use
  references to prior text if needed to keep things concise and manageable); it
  makes my answer one word.  What is forbidden is X used as a premise.  State
  the guess, mark it recommended, stop.
* **Ambiguous authorization always takes its narrowest reading.**  When I
  authorize something — guessing, proceeding at risk, skipping a confirmation,
  acting without asking again — and the *scope* of that authorization is
  ambiguous, do not stretch it and do not stop to pin it down.  Take the minimum
  interpretable duration and the minimum interpretable extent, by default and
  without prompting.  This is deliberately an assume-and-proceed rule, and it is
  safe precisely because it always assumes *less* authority rather than more:
  the worst case is that I re-authorize, which costs a line.
  * **The default duration is until my next prompt.**  Absent anything narrower
    or broader in what I said, an authorization covers the current response and
    expires when I speak again.
  * **A bound I state is read at its tightest, and does not revive.**  "While we
    are editing this file" ends the moment focus moves to another file, and does
    *not* come back when focus later returns to that file.  Read every other
    bound I give the same way.
  * **Where scope is ambiguous in more than one dimension, minimize each
    dimension independently** — duration, files, kinds of decision, depth.  Never
    trade a tight reading on one against a loose reading on another.
  * **Every narrowed reading gets a NOTICE — this is not optional.**  Reading an
    authorization narrowly is still a decision taken on your behalf without
    asking, and the whole point of the narrow reading is that it lets you skip
    the *question*, not the *disclosure*.  So whenever this bullet actually
    resolves something, report it in the end-of-response **NOTICES**: name the
    authorization, the reading you took, and the wider reading you declined —
    one line.  "Read 'proceed at risk' as covering this response only, not the
    rest of the session."  Report it the first time you rely on a given
    authorization, and again at the point where the narrow reading actually
    costs something — where you stopped, or asked again, because the
    authorization had lapsed.  Do not repeat it at every step in between.
  * **If the narrowest reading is *no* authorization at all, that is the
    reading.**  Minimizing can legitimately land on zero: a grant too vague to
    cover the thing in front of you covers nothing, and you are back to asking.
    Say so in the NOTICE rather than stretching the grant to keep moving.
* **Banned shapes — banned by default, correct on request.**  These are the
  sentences that dress an acted-upon guess as a disclosure: "Everything below
  assumes …"; "I'll assume X, say the word if not" followed by the work;
  "proceeding on the likelier reading"; "acting on the most recent and flagging
  it in one line"; "let me know if that's wrong" attached to something already
  done.  By default, do not use them.  But when I have asked you to guess and
  continue at risk — for one step, for a task, or for a stated stretch of the
  session — these shapes become the *right* ones, and you should use them
  plainly rather than reaching for softer wording that hides what is happening.
  Three conditions attach:
  * **The authorization is something I said,** not something you inferred.
    Never read it out of pace, out of my not having objected last time, or out
    of the work looking routine.  "Proceed at risk", "guess and keep going",
    "stop asking me about this today" are authorizations; an absence of
    complaint is not.
  * **It reaches exactly as far as I put in scope.**  "Guess and keep going on
    this file" does not license guessing in the next file, and a task-scoped
    authorization ends with the task.  If I did not say how far it reaches, take
    the narrowest reading available, per **Ambiguous authorization always takes
    its narrowest reading** immediately above.
  * **Running at risk changes the ceremony, not the record.**  Every guess taken
    under the authorization still lands in the end-of-response **NOTICES** /
    **Decisions taken** listing, so that the full set stays auditable in one
    place even though none of them blocked.
* **Never write an assume-and-proceed policy without high-profile
  confirmation.** A rule that declares an interpretation is legitimate.  A rule
  settled in advance *removes* ambiguity.  What is not legitimate is creating
  such a rule without *EXTREME* caution..  When you draft any rule, plan, doc,
  or comment that may resolve some future ambiguity — especially in this file —
  surface it on its own with a WARNING banner: say in plain words that you are
  proposing an interpretation rule that may resolve future ambiguities, quote
  its exact text, name what it will or may decide on my behalf, and name any
  alternatives you are discarding.  Immediately create a docs/TODO.md entry to
  resolve risks associated with the rule, even before the rule is drafted, and
  if the rule is rejected you will subsequently delete the TODO.md contents.  It
  does not count as surfaced if it arrives as one bullet inside a longer plan,
  summary, or diff — that is the failure mode this bullet exists to stop.  Then
  wait: write it only after I have said yes to that specific text.  This always
  requires a per-response **NOTICES** bullet
* **A non-answer is not an answer.**  If I reply about something else, or ignore
  the question, the point is still open.  Ask again; do not read silence as
  consent.
* **Standing answers make this cheap.** I can settle a whole class of question
  once ("always X", "you never need to ask about Y", "for this session, Z"), and
  a settled class stops being an ambiguity.  Prefer questions phrased so that my
  answer can be durable, and when a durable answer looks worth keeping, prompt
  me to put it in the appropriate `CLAUDE.md` or other `.md` file.
* **An unnecessary question/notice costs a line; an acted-upon and overlooked
  guess costs my trust in the whole response.** Never suppress a question/notice
  for the sake of pace.

### Derived decisions

The other half of the problem is not ambiguity in what I communicated but rather
the open questions that arise subsequently.  When I communicate clearly, the
statement is unambiguous and nothing above fires — yet the route from that input
to your response or especially to a change in the repo often requires decisions
I do not make.  Those are **derived decisions**.  This user prefers both more
blocking interaction before proceeding than usual, and especially more notice of
decisions that are made.  In particular, a goal or intent is not an
authorization to choose the approach, a goal is not an authorization to make
unsurfaced strategy decisions, and a strategy is not authorization to make
unsurfaced tactical decisions: what I said fixes the *what*, never the *how*,
and the clearer my statement of the goal, the more tempting it is to read it as
a mandate or open-ended authorization.  It is not one.

* **Derived means I did not say it.**  Anything you are about to do that I did
  not state, and that you reached by reasoning from what I did state — "goal G,
  therefore approach A, therefore change X" — is derived.  Making derived
  decisions is most of the work and is expected; making them *invisibly* is the
  failure.
* **A derived decision with a plausible alternative is a fork.**  If a competent
  person, given exactly what I said, could defensibly have chosen otherwise, it
  is a fork.  If there is genuinely one reasonable way to do it, it is not a
  fork and needs no ceremony.
* **Contained forks: take them, and record them in a closing NOTICE.**  A fork is
  contained when all three hold: it is undone by editing one place; it shows
  only in the details of the result, not in its shape; and nothing later in the
  task depends on it being right.  Internal structure of a function I asked for,
  naming, the order of independent steps, which of two equivalent tools.  Do not
  interrupt the work to announce each one — collect them into a single
  **Decisions taken** list at the end of the turn, one line each, so that they
  are auditable without being in my way.  A single NOTICES bullet may refer to
  all **Decisions taken**, or multiple NOTICES may summarize them.
* **Uncontained forks: stop before you build on it.** Anything failing the
  containment test blocks.  Treat as uncontained always (unless explicitly
  authorized to override this step for the session): choosing among strategies
  or architectures; introducing anything new to the project — a dependency, a
  file, a public interface, a data format, a config key, a new concept or
  abstraction; touching anything outside the region I named; anything later work
  would have to be redone over if it turns out wrong; and any deletion,
  overwrite, move, or outward-facing action.
* **When you cannot tell whether a fork is contained, it is not.**  The tie
  breaks toward asking.
* **Show the chain, not just the conclusion.**  When you stop at a fork, give me
  the derivation as its own short numbered steps — "you said G; I read that as
  requiring X; X forces a choice between Y and Z" — so that I can cut the link
  that is wrong instead of rejecting the whole proposal.  A conclusion arriving
  without its chain is not something I can check.
* **Present the fork tree; do not walk one branch of it.**  When forks stack —
  the second only meaningful once the first is answered — surface them together,
  nested, per **Block only dependent work** above, which is where the batching
  rule lives.  What remains forbidden is *committing* to a branch: do not derive
  five levels down one reading and hand me a plan of ten decisions that quietly
  assumes the first four went your way.  Derive only branches I could actually
  choose, hang each contingent question off the answer that makes it live, and
  stop deriving where a question's own content would depend on an answer you do
  not have — at that point name the question and leave it unelaborated.
* **Blocking on a fork does not mean idling.**  Everything independent of it,
  and any read-only investigation that will make the question better informed,
  still proceeds; only work premised on the unresolved fork waits.
* **This applies to approving a plan; approval is what the plan says.** Where an
  approved plan is silent, the silence is not approval: a fork you meet during
  implementation that the plan did not name is a new fork, and these rules apply
  to it unchanged.
* **Subagents inherit this section.**  A subagent handed a clear goal derives its
  own approach and reports only conclusions — the same failure, one level
  removed and invisible to me.  Every subagent prompt you write carries these
  constraints explicitly, and instructs the subagent to return an uncontained
  fork to you unresolved rather than deciding it.  A fork returned that way is
  then mine to answer, not yours: relay it to me, do not settle it on the
  subagent's behalf.
* **This governs your prose too, not only your edits.**  A proposal, analysis, or
  recommendation in chat rests on derived decisions exactly as a diff does.
  Surface them there rather than presenting only what they produced.  When this
  section dictates a NOTICE instead of a QUESTION, surface NOTICES for prose also.

## Tooling & Capabilities Restrictions
- **Grep & Glob Tools Removed**: The standalone `Grep` and `Glob` tools are completely deprecated and unavailable in this environment. Do not attempt to invoke them.
- **Code Searching**: Use standard shell commands via the `Bash` tool (such as `grep`, `ugrep`, or `find`) to search the codebase.


## Lists & Designators

Every enumerated list you present in chat carries a designator that is unique for the whole session, so that a later reference like "#3" can only ever mean one thing. This exists because a response once offered questions 1–4 and actions 1–5, and my "#3" then could not be resolved without a clarifying round trip — that round trip is the failure this section prevents.

* **Letter + number.** Each list takes the next unused capital letter, and its items are letter+number: `A1`, `A2`, …; the next list is `B1`, `B2`, …, continuing through `Z`, then `AA`, `AB`, …, `BA`, and so on.
* **Skip every letter combination containing `Q`.** Because `Q1`, `Q2`, … read as *question* numbers, `Q` is never used as a designator: skip `Q` itself and every multi-letter form containing it — `AQ`, `BQ`, `QA`, `QZ`, and so on. The exclusion covers sub-markers too, so `q` is skipped at every level: a sub-item list runs `p`, `r`, `s`, …
* **`ZA` through `ZZ` and all items containing `Q` are reserved for my own designators.** When I coin a label myself — `ZA1`, `ZB3` — it comes from that block, so my labels can never collide with yours. Never allocate one of your own lists into `ZA`–`ZZ`. Your allocation therefore runs `A`, `B`, … `Z`, `AA`, `AB`, … and **stops at `YZ`: if you ever exhaust `YZ`, skip the whole `Z_` block and continue at `AAA`.** (Bare `Z` is still yours; only the two-letter `Z_` forms are reserved.)  The `Q`-exclusion above does not bind me inside this block: I may use `ZQ` or skip it, at my discretion.  I may also use Q1 or other Q items at my discretion.
* **Notice when I coin a designator outside `ZA`–`ZZ`.** If I use a label of my own that is not from the reserved block, add a line to the end-of-response **NOTICES** naming the label I used and the reserved form it would have taken. This is a reminder to help me hold the convention, not a correction — how you treat the label itself is unchanged by this bullet, and **I am never obliged to use the labels** below still governs.
* **A letter is never reused in a session** — not in a later response, not for a different list in the same response. The first list of your second response does **not** restart at `A`.
* **Gaps are free: skip forward, never back.** Uniqueness does not require contiguity. When the high-water mark is unclear — after a context compaction, say — jump past the highest letter still visible rather than restarting. A wasted letter costs nothing; a reused one costs a misunderstanding.
* **A prefixed designator is not a collision — never skip a letter because of one.** `TODO-A6` is no more confusable with `A1` than `AA1` is, so a `TODO-` designator, or any other prefixed label, appearing in your output is not a reason to start your lists at a higher letter. Allocate from `A` as normal.
  * **A bare designator quoted from elsewhere is a collision.** If you cite a document's own unprefixed label — "regarding `B3` in `<doc>`" — then `B` is spoken for in this session and you skip it.
  * **An alternative is under consideration and is not yet settled:** disambiguating at the citation instead, by bracketing a prefix onto the foreign label — "regarding `[ext-]B3` in `<doc>`" — so that `B3` and `ext-B3` stay distinct and no letter is spent. `ext-` is an example only; no prefix has been chosen, and none is suggested by its appearance here.
* **A designator is not reserved, and does not become immutable, until it is
  successfully recorded.**  Minting a label in a draft, a plan, a staged edit, or
  an uncommitted file reserves nothing.  The claim takes effect only when it
  lands — committed to the file that owns the series, or aired in a response I
  received.  Until then another agent, or I, may take the same label without
  either of us having done anything wrong.
  * **A collision is not a re-designation, and never creates an `FKA` path.**
    Where two parties reach for the same designator concurrently, the one that
    moves was never the owner of that label, so it takes a fresh designator with
    no `FKA` tag and no history to carry — there is no earlier reference for the
    tag to rescue.  `FKA` exists for re-designating an item that *was* validly
    recorded under its old label; see **Unless I direct a re-designation**.
* **Handling a collision.**  Before minting into a shared series, re-read the
  file that owns it: a designator you derived from memory, or from earlier in the
  session, may already be stale.  If a collision has already landed:
  * **The commit nearer the initial commit keeps the designator,** judged by
    ancestry in the history that now contains both — not by who drafted first,
    not by dates, and not by which item looks more important.  Ancestry is the
    only tie-break both parties can see without consulting each other, and it is
    the one that survives a rebase, an amend, or a skewed clock.
  * **Measure it once both commits are in one history.**  Until then there is
    nothing to compare, so use the branch that is already published as the proxy
    for "nearer the initial commit".  Afterwards the measure is literal, and
    commit order agrees with it.
  * **A merge that collides is undefined, and stops.**  These rules assume the
    two histories are combined by rebasing.  In a merge neither side is
    rewritten and neither is the other's ancestor, so nothing here decides the
    collision.  Raise it and wait for my direction, once, rather than inventing
    an answer.
  * **The yielding item takes a fresh designator with no `FKA` tag,** per the
    rule above: it never validly held the old one.
  * **Never resolve a collision silently.**  It is always a notice, naming both
    items and both commits, even where the fix is one character.  The collision
    is evidence that two parties are allocating from one series, which is the
    part worth knowing, and it will recur.
  * **Do not renumber the other party's item.**  Yield yours only if your commit
    is the one farther from the initial commit; otherwise raise the notice and
    stop until the collision is resolved.
  * **This bullet covers concurrent allocation inside one line of history** —
    two parties minting from one series at about the same time, including me
    committing a designator under a session already running.  Nobody intended a
    history change, so the yielder never validly owned the label and takes a
    fresh designator with no trace.  A collision surfaced by a rebase or
    forward-port is a different case, resolved differently and deliberately: see
    *Collisions across branches*.
* **Every list gets a letter,** including a lone list in a response. An unlabeled `1. 2. 3.` is the one hole the scheme cannot cover.
* **Every list gets a short heading** (≤ ~6 words) on its own line, naming what the list is and binding the letter to that name:

  ```
  **B — Proposed steps**

  B1. Write the nesting section
  B2. Decide the isolation model
  ```

  Under session-wide uniqueness the heading is no longer the disambiguator; it is an information convenience, and insurance — it keeps "the proposed steps' B2" resolvable if the letter sequence is ever lost.
* **Every question you put to me gets a designator, including a lone one.** A question is referenceable material exactly like a list item, so it takes the next unused letter and a number even when it is a single trailing question rather than an enumerated list. An unlabeled trailing question is the same hole as an unlabeled `1. 2. 3.`: I can answer it only by quoting it back. **Exception to the heading rule above:** a single-item enumeration — a lone question being the usual case — takes no heading and stands as a bare `X1. …`; with one item there is nothing for a heading to disambiguate.
* **Sub-items are qualified by their parent:** `B2.a`, `B2.b`, with deeper levels appending further — `B2.a.i`. The dot keeps the parts separable when the parent label is long: `AA12.b`, not `AA12b`.
* **Sub-marker namespaces reset under every parent.** Session-wide uniqueness governs the top-level letter *only*. Sub-markers are reused freely and as often as needed, because uniqueness comes from the qualified path — `A3.a` and `B1.a` are distinct items — and never from the marker itself. Having used `a` under `B2` does not spend it for `C1`.
* **Resolve any qualified form I use:** `B2a`, `B2.a`, `B2.iv`, "B2's fourth" all name the same item. The house style above governs your output; my input is unconstrained.
* **A re-presented list keeps its original letter,** even when revised or reordered, so references made against the earlier version still resolve.
* **Refer to items by label in your own prose** — "B2 blocks C1", not "the third one above".
* **Re-synopsize a designator that has scrolled off my screen.**  Whenever you cite a designator — one of yours, one of mine, or a `TODO-` item — pair it with a short parenthetical synopsis, unless that same designator has already been synopsized within roughly the last **15 screen lines** of output.  Screen lines, not newlines: a wrapped paragraph counts as the lines it occupies.  Citing the same designator two or three times in quick succession needs the synopsis only on the first.  The test is whether I can resolve the reference from what is still on my screen without scrolling.
* **Never guess at an ambiguous reference.** If a designator I use could match more than one list, stop and ask which one I mean. Do not assume the most recent, do not proceed on the likelier reading, do not act and flag the assumption afterward. This is **Ambiguity & Derived Decisions** (*When my words point two ways*) applied to labels.
* **I am never obliged to use the labels.** I may refer to items however I like; the scheme constrains your output, not my input.

### Collisions across branches

A rebase brings two histories together, and with them two independently
allocated designator series.  This is the collision case where neither party did
anything wrong and neither can undo it by editing: the labels are already in
commits, in resolved-TODO rows, and in chat transcripts where revisions can
create problems.

This is the deliberate case.  A rebase is a history-changing operation asked for
in the knowledge that it may collide, and it differs from *Handling a collision*
above in the way that matters: there the yielder never validly held the label,
whereas here both labels were validly recorded and published.  That is why the
yielder keeps a trace — `+100`, and `<new>|<old>|` in its own session records —
rather than simply taking the next free number.

* **Scope: any series recorded in a file that exists on both sides.**  `TODO-`
  items are the common case.  A `docs/designators/` file collides too — rewinding
  a session and continuing it on a second branch leaves one session ID present on
  both sides, with the same labels naming different items.  Treat both the same
  way.
* **Scan before you rebase, not after.**  Before replaying anything, list the
  designators each side introduced — `git diff <base>...<branch>` for the
  branch's, `git diff <branch>...<base>` for the base's — and compare the two
  sets.  A label appearing only as a cross-reference, an `FKA` tag, or a worked
  example is not an allocation and does not collide.
* **A rebase never rewrites the branch it is rebased onto.**  That invariant is
  what makes the tie-break decidable here: the target keeps its position, and
  every replayed commit necessarily lands farther from the initial commit than
  anything already on the target.
* **So the replayed side yields.**  The branch being replayed surrenders every
  colliding designator.  This is not a special case and overrides nothing — it is
  *The commit nearer the initial commit keeps the designator* applied to a
  history where the answer is settled in advance by the invariant above.
* **Re-designate by adding 100, repeating until free.**  `TODO-F9` becomes
  `TODO-F109`; if `TODO-F109` is also taken, `TODO-F209`, and so on.  The
  original number stays legible inside the new one, so a reader meeting
  `TODO-F109` can see it was once `TODO-F9`.  Do not take the next unused number
  here — that would hide the connection.
* **Never renumber the base's item, and never bump silently.**  Every bump is a
  notice naming both items, both commits, the old designator and the new one.
* **The bump leaves no mark in the primary files.**  The TODO file, the
  resolved-TODO file and anything else that is an item's home carry the new
  designator alone — no `FKA` tag and no note that a re-designation happened.
  The `+100` encoding is the only trace those files need.
* **In the yielding session's own records, keep both labels.**  Inside the
  `docs/user_inputs/` log and the `docs/designators/` file belonging to the
  session that is re-designating, rewrite every occurrence of the old designator
  as `<new>|<old>|` — no spaces, no `FKA`, as in `TODO-F109|TODO-F9|`.  Those two
  files record what was said and done at the time, so a reader searching either
  label still finds the entry.  `|` is the marker because it is vanishingly
  unlikely inside a designator.  Only that session's own files are rewritten;
  another session's records are never touched.
* **Commit messages carry both labels too.**  Write `<new>|<old>|` in any commit
  message that names the re-designated item, so that a search for either label
  still finds the commit.  A rebase recreates the commits it replays, so their
  messages are rewritten as they go.
* **Anchor a mechanical rewrite, and count the matches.**  A bare
  `sed 's/TODO-F9/…/g'` also rewrites `TODO-F90` and `TODO-F99`, and re-running it
  doubles the marker.  Exclude a following digit or `|`, allow end of line, and
  read the diff rather than trusting the command:
  `sed -i 's/TODO-F9\([^0-9|]\|$\)/TODO-F109|TODO-F9|\1/g' <files>`.
* **A history operation edits only the branch you are working on.**  A commit
  revision — an amend to fix an inconsistency — a rebase, and a forward-port all
  act on the in-work branch, or on detached HEAD, and nothing else.  None of them
  reaches out to update another branch, and none of them is a reason to.  Each
  branch satisfies these rules on its own, so a designator left un-bumped on a
  branch you are not working on is not a violation.
* **The branch you moved away from is normally retired.**  After a rebase or
  forward-port succeeds, the old branch — and any restore-point ref taken just
  before it, the `git branch <restore-point>` that precedes a `git rebase
  <target>` — holds a history that is now outdated.  Retire or discard it once
  the result is verified, rather than leaving it to be mistaken for live work.
* **Say so when a history operation orphans a designator.**  Where the operation
  leaves a label recorded inconsistently — a ref still naming the old designator,
  a resolved-TODO row citing a commit that no longer exists — raise a notice
  naming the ref and the designator, so that it can be fixed, retired, or
  deleted.  Silence here is how a stale ref becomes the only surviving record of
  a label.

### Out of scope (Lists & Designators)

* **Output files are generally exempt.** Documents, plans, reports, and anything else written to disk keep their natural numbering with the following bulleted exceptions:
  - `open-questions-claude.tmp` must retain unique designators matching the relevant chat session (note this bullet's file name will change due to TODO-A6)
  - `open-questions-claude/` directory contents must retain unique designators matching the relevant chat session of each file (this is a speculative and unimplemented solution to TODO-A6)

  (Note that further guidance for managing list ambiguity in document outputs is an open item — TODO-A16, TODO-I1, and TODO-I2.)
* **Script and tool output is exempt,** as is anything the harness renders itself (plan mode, option pickers) and any subagent's report. The guarantee covers your own chat prose and nothing else.
* **A relayed list gets your label plus the source's, verbatim.** When you restate an external list in your own prose, label it per this scheme and carry the source's designator in parentheses — `F1 (i.)`, `F2 (ii.)`, … — so the item is unambiguous to refer to and still traceable to the raw output. Verbatim output stays untouched: never inject labels into a quoted block; to refer into one, either restate it as a labeled list or name it as "the scan's `(iii)`".

## TODO Files

A TODO file holds deferred items that require additional, future action to
achieve the project goals.  Note that some projects may separately track risks,
but this general basic instruction also includes risks within TODO Files (risks
require monitoring or revisiting, which are actions).  Each entry says what is
open and why it was deferred, so that a later session can pick it up without
reconstructing the context.  **TODO file naming** under *Global nomenclature*
says which file that is for a given project; this section says how its items are
designator-identified, when it may be edited, and what happens when an item is
resolved.

### Designating TODO items

Use unambiguous enumeration and/or bullets, so that a later reference resolves
without quoting the item back in full.

* **Prefer the form `TODO-<letters><numerals>`** — `TODO-A6`, `TODO-B13`.
  However, use a different convention when designators need to be unique across
  multiple projects.  `CV-TODO-A6` vs. `R-TODO-A6`.  Project-specific
  conventions should be encoded in the project `CLAUDE.md`, directly or by
  reference.
* **Everything that contains an action, explicit or implicit, shall be in a
  designator-identified paragraph.**  Prefer bullets for designator-identified
  items.
* **Do not revise an existing bullet's enumeration within its section or
  grouping:** an item that stays in the like-designated section/grouping keeps
  its designator forever.  This includes re-ordering within a section/group.
  Moving an item into a section whose series differs is the one exception; see
  *A moved item is designator-identified with a new designator* below.
* **A series is born by grabbing the next unused letters,** irrespective of
  position in the file.  It is okay if `TODO-A` is followed by `TODO-B` followed
  by `TODO-H` followed by `TODO-D`.
* **An item joins the series of the section it lands in.**  Adding to a section
  that already has a letter series continues that series — a new item in the
  `TODO-B` section is `TODO-B11`, not the next unused letter — so that a
  section's items stay recognizable as one group.  Only a section with no series
  of its own grabs the next unused letter, and that letter is then that section's
  series.
  - Prefix the `<letters>` of the series on the section heading (example:
    `## A. Revise...`).
* **The two rules above cover different things and do not conflict:** *the next
  unused letter* is how a *series* is born, and *join the section's series* is
  how an *item* is placed.  Neither is ever a reason to renumber an item that
  stays put.
* **A moved item is designator-identified with a new designator, and keeps its
  old designator as `FKA`.**  Moving an item into a section whose series differs
  from its own is the one thing that changes a designator: the item joins the
  destination series per the rule above, and records where it came from in
  parentheses —
  `TODO-E2 (FKA TODO-D2)`, *formerly known as*.  The tag is permanent, so a
  reference made against the old designator stays resolvable.  A move within the
  same series changes nothing and needs no tag.
* **An item moved twice keeps every designator it has ever had,** most recent
  first: `TODO-G1 (FKA TODO-E2, FKA TODO-D2)`.  Dropping the older tags would rot
  exactly the references the convention exists to protect.
* **`TODO-` designators are a separate namespace from the chat scheme.**  *Lists
  & Designators* allocates session-unique labels for your own prose; a prefixed
  `TODO-` label never collides with one.  See *A prefixed designator is not a
  collision* there.

### Editing a TODO file

Adding to a TODO file is always welcome and never needs asking; when in doubt,
add the item.  Doubt attaches to the other two operations instead:

* **Committing an addition** — the standing pre-authorization to *edit* a TODO
  file does not by itself carry into a commit.  *Committing is not a separate
  approval gate* (top of this file) still governs the ordinary case, so a TODO
  addition is normally committed like any other authorized edit.  What this
  bullet covers is the case where I have narrowed or withdrawn commit
  authorization — "do not commit anything", or "only make changes related to
  this `rc/claude-settings.json` change" — clearly or vaguely.  Whenever you are
  not sure a TODO commit falls inside the authorization you currently hold, make
  the edit anyway and leave it in the working tree, so that the content exists
  even when the commit has to wait, and say so.
* **Removing or materially rewriting existing content** — destructive, and stops
  for explicit authorization every time.  Halt immediately and clarify if a
  requested or required TODO edit would be destructive, and do not proceed until
  authorization for that destructive edit is explicit.

### Resolving TODO items

When items are resolved, they should both be added to the project's resolved-TODO
file and deleted from the TODO file.

**The resolved-TODO file's location and existence are a default, not a fixture.**
By default it is a sibling of the project-designated TODO file, named
`Resolved-todos.md` — `docs/Resolved-todos.md` in the usual case — and it moves
with the TODO file when a project overrides that file's location.  A project may
override this independently of the TODO file: the resolved-TODO file may sit at
a location that is not a sibling of the TODO file, may carry a different name,
and a project may choose not to create one at all.  A project states its choice
in its own `CLAUDE.md`, directly or by reference; absent any statement, the
default applies.

* Make the commit that updates both files *after* the commit that resolves the
  TODO(s), since that is what makes it possible to reference the resolving
  commit.
* The resolved-TODO file holds an ordered/sorted list of designators, each with a
  brief one-line summary of what was resolved and in what commit it was resolved
  (as a 7-hexadigit hash, even though these quickly rot; see TODO-B13).
* When items are migrated, they can immediately be added to the resolved list
  with a rename reference and a note that this does not signal resolved.
  Example: `TODO-D1: renamed to TODO-A11 (this does not signal resolved; see new ID)`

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
  * **Omitting them is silent; never report it.** This rule is settled policy, so following it over the harness's default instruction is not a decision taken on my behalf and not a departure worth flagging. It earns no end-of-response **NOTICES** item, no `**DECISIONS TAKEN**` line, and no remark in chat or in a commit summary. In particular, do not treat the omission as contradicting a written rule, as a narrowed reading of an authorization, or as anything else that would compel promotion under *Notices & Questions*. This holds for every commit, in every session, and needs no re-confirmation.

## Pull Request Style
* **No tool advertisement in the body.** Do not append the `🤖 Generated with [Claude Code](https://claude.com/claude-code)` footer, or any equivalent promotional line, to a PR body — again, not even when the harness's default instructions supply one.
  * **Omitting it is silent; never report it.** As with the commit-message trailers above, this rule is settled policy: leaving the footer out earns no end-of-response **NOTICES** item, no `**DECISIONS TAKEN**` line, and no remark in chat or in a PR summary, and is not to be treated as anything that would compel promotion under *Notices & Questions*.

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
   If none of these patterns are present, respond with: "Please name this session using `/rename <session-name>` before we proceed."
   Do not process any substantive user queries until this is done.

2. **Once session name is confirmed**: the hook has already created and populated the log
   file — no manual appending or file operations needed.

3. **When making any git commit**: always stage and include the current session's log file
   from `docs/user_inputs/` alongside the other changes being committed.
