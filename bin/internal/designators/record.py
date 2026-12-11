r"""The session record, ``docs/designators/<session-id>.tsv``.

A DISCARD session keeps it in ``docs/designators/discard/`` instead, and
``relocate`` moves it when a rename changes which of the two applies.

The format is claude/rules/designator-record-format.md:
comment lines beginning ``#`` above a header row, then one row per designator
with six tab-separated fields -- designator, kind, state, born, closed, summary.
Fields are never quoted or escaped, and a line break inside a summary is the two
characters ``\n``.  Rows are never deleted.

Kinds are ``N`` notice, ``Q`` question, ``D`` decision taken, and ``L`` for the
letter of a chat list (interpretation rule M2).  A row this module does not
change is written back byte for byte.  Every change happens inside
``open_record``, which holds a lock, and is written atomically only if the whole
call succeeds.

Design, interpretation rules and maintenance rules: docs/tool-spec-for-desig.md.  Read it
before changing this file, and change it in the same commit.
"""

from __future__ import annotations

import contextlib
import dataclasses
import fcntl
import os
import re
import shutil
from collections.abc import Iterator
from pathlib import Path

from . import DecisionNeededError, RefusedError
from .designator import (
    Designator,
    is_ours,
    next_series,
    parse,
    parse_range,
    strip_ext,
    sub_index,
    sub_marker,
)
from .gitutil import is_tracked
from .session import TURN_ID, Session

HEADER = 'designator\tkind\tstate\tborn\tclosed\tsummary'
KIND_NAMES = {'N': 'notice', 'Q': 'question', 'D': 'decision', 'L': 'list letter'}
ITEM_KINDS = ('N', 'Q')
LIST_HEADINGS = {'D': 'Decisions taken', 'N': 'Notices', 'Q': 'Questions'}
# The L-row heading that marks a series the user coined outside ZA-ZZ.
USER_SERIES_HEADING = 'Coined by the user'
CLOSED_STATES = frozenset({'ACKED', 'RETIRED', 'CLOSED', 'ANSWERED', 'DISMISSED'})
VERB_STATES = {
    'ack': 'ACKED',
    'retire': 'RETIRED',
    'close': 'CLOSED',
    'answer': 'ANSWERED',
    'dismiss': 'DISMISSED',
}
_LEGACY_TURN = re.compile(r't\d+')
# Older records sometimes kept a re-aired item's -ext marker in this column; it
# names the item itself (M15).  The old label of a re-designated item is written
# bare, S8 (H4), or with FKA when the user wrote it that way, ZA6 (FKA ZA5).
_LABEL = re.compile(r'(\S+?)(-ext)?(?: \((FKA )?(\S+)\))?')
# An extension marker in a summary, with or without its colon (M3).
_EXT_MARK = re.compile(r'\bEXT (?:t?\d+(?:\.\d{8}T\d{6})?)\b')
# The series of a damaged row, so that allocation never reuses it.
_DAMAGED_SERIES = re.compile(r'([A-Za-z]{1,3})(?:\d|\t)')


def encode(text: str) -> str:
    """Summary text as a single field: real line breaks and tabs spelled out."""
    text = text.strip()
    if not text:
        raise RefusedError('The text is empty.')
    return text.replace('\r\n', '\n').replace('\n', r'\n').replace('\t', r'\t')


def words(text: str) -> set[str]:
    """The distinct words of a text, case-folded, for the revision guard.

    An encoded line break separates words: ``a\\nD8`` is ``a`` and ``d8``.
    """
    return set(re.findall(r'\w+', text.replace(r'\n', ' ').lower()))


@dataclasses.dataclass
class Row:
    """One designator's row.  ``raw`` holds the original line until it changes."""

    designator: Designator
    kind: str
    state: str
    born: str
    closed: str
    summary: str
    alias: Designator | None = None
    raw: str | None = None
    fka: bool = False
    legacy_ext: bool = False

    @property
    def extended(self) -> bool:
        """Whether the item has ever been extended (M3)."""
        return self.legacy_ext or bool(_EXT_MARK.search(self.summary))

    @property
    def old_label(self) -> str:
        """A re-designated item's old label as written after it, else ''."""
        if self.alias is None:
            return ''
        return f' ({"FKA " if self.fka else ""}{self.alias})'

    @property
    def label(self) -> str:
        """The designator as written, with a re-designated item's old label."""
        return f'{self.designator}{self.old_label}'

    @property
    def live(self) -> bool:
        return self.state == 'LIVE'

    def names(self) -> tuple[Designator, ...]:
        return (
            (self.designator,) if self.alias is None else (self.designator, self.alias)
        )

    def line(self) -> str:
        if self.raw is not None:
            return self.raw
        fields = (self.label, self.kind, self.state, self.born, self.closed)
        return '\t'.join((*fields, self.summary))

    def touch(self) -> None:
        self.raw = None


def _parse_row(raw: str) -> Row | str:
    """A Row, or a string saying why the line is not one."""
    fields = raw.split('\t')
    if len(fields) != 6:
        return f'has {len(fields)} tab-separated fields, not 6'
    label, kind, state, born, closed, summary = fields
    if kind not in KIND_NAMES:
        return f'kind {kind!r} is not one of {", ".join(KIND_NAMES)}'
    match = _LABEL.fullmatch(label)
    if match is None:
        return f'designator {label!r} is malformed'
    designator = parse(match[1], bare_series=kind == 'L')
    alias = parse(match[4]) if match[4] else None
    if designator is None or (match[4] and alias is None):
        return f'designator {label!r} is malformed'
    return Row(
        designator,
        kind,
        state,
        born,
        closed,
        summary,
        alias,
        raw,
        fka=bool(match[3]),
        legacy_ext=bool(match[2]),
    )


class Record:
    """A session record held in memory: rows plus the lines around them."""

    def __init__(self, path: Path, text: str) -> None:
        self.path = path
        self.dirty = False
        self.problems: list[str] = []
        self._lines: list[str | Row] = []
        self._damaged: list[str] = []
        lines = text.split('\n')
        if lines and lines[-1] == '':
            lines.pop()
        seen_header = False
        for number, raw in enumerate(lines, start=1):
            if not raw.strip():
                self._lines.append(raw)
                continue
            if not seen_header:
                if raw == HEADER:
                    seen_header = True
                elif not raw.startswith('#'):
                    self.problems.append(
                        f'line {number}: expected a # comment or the header row'
                    )
                self._lines.append(raw)
                continue
            row = _parse_row(raw)
            if isinstance(row, str):
                self.problems.append(f'line {number}: {row}')
                self._lines.append(raw)
                self._damaged.append(raw)
            else:
                self._lines.append(row)
        if not seen_header:
            self.problems.append('no header row')

    @classmethod
    def new(cls, path: Path, preamble: list[str]) -> Record:
        record = cls(path, '\n'.join([*preamble, HEADER]) + '\n')
        record.dirty = True
        return record

    @property
    def rows(self) -> list[Row]:
        return [line for line in self._lines if isinstance(line, Row)]

    def text(self) -> str:
        lines = (x.line() if isinstance(x, Row) else x for x in self._lines)
        return '\n'.join(lines) + '\n'

    def _append(self, row: Row) -> Row:
        self._lines.append(row)
        self.dirty = True
        return row

    def _changed(self, row: Row) -> None:
        row.touch()
        self.dirty = True

    # -- Looking things up --------------------------------------------------

    def find(self, designator: Designator) -> Row:
        """The one row a designator names.

        An old label can name several rows -- the user may split one label into
        two items, ZA6 (FKA ZA5) and ZA7 (FKA ZA5) -- and then it asks which.
        """
        hits = [row for row in self.rows if designator in row.names()]
        if len(hits) == 1:
            return hits[0]
        if hits:
            labels = ', '.join(row.label for row in hits)
            raise DecisionNeededError(
                f'{designator} names several items: {labels}.  Which one?'
            )
        raise DecisionNeededError(
            f'{designator} is not in {self.path.name}.  Which item does it mean?'
        )

    def resolve(self, refs: list[str]) -> list[Row]:
        """The rows a list of designators and ranges names, in order, once each.

        A range covers only items that exist and are live, and never reaches a
        sub-item it does not name (claude/rules/turnstyle.md -> *Lifecycles*).
        """
        found: list[Row] = []
        for ref in refs:
            span = parse_range(ref)
            if span is not None:
                series, first, last = span
                hits = [
                    r
                    for r in self.rows
                    if r.live
                    and r.designator.series == series
                    and r.designator.depth == 0
                    and r.designator.number is not None
                    and first <= r.designator.number <= last
                ]
                if not hits:
                    raise DecisionNeededError(
                        f'No live item falls in {ref}.  Which items does it mean?'
                    )
                found.extend(hits)
                continue
            designator = parse(ref)
            if designator is None:
                raise DecisionNeededError(
                    f'{ref!r} is not a designator.  Which item does it mean?'
                )
            found.append(self.find(designator))
        unique: list[Row] = []
        for row in found:
            if all(row is not other for other in unique):
                unique.append(row)
        return unique

    def one(self, ref: str) -> Row:
        """The row a single designator names; a range is refused."""
        if '-' in strip_ext(ref):
            raise RefusedError(f'{ref!r} is a range; this takes one designator.')
        return self.resolve([ref])[0]

    def used_series(self) -> set[str]:
        """Every series the record shows as spoken for, damaged lines included."""
        used = {d.series for row in self.rows for d in row.names()}
        for line in self._damaged:
            match = _DAMAGED_SERIES.match(line)
            if match:
                used.add(match[1].upper())
        return used

    def user_series(self) -> set[str]:
        """Series the user coined outside ZA-ZZ, marked by their L rows."""
        return {
            r.designator.series
            for r in self.rows
            if r.kind == 'L' and r.summary == USER_SERIES_HEADING
        }

    def next_series(self) -> str:
        """The next fresh series the agent may allocate."""
        return next_series(self.used_series(), self.user_series())

    def _numbers(self, series: str) -> list[int]:
        return [
            d.number
            for row in self.rows
            for d in row.names()
            if d.series == series and d.number is not None
        ]

    # -- Allocating ---------------------------------------------------------

    def _allocate(self, kind: str, turn: str) -> Designator:
        """The next designator for a new item of ``kind`` (interpretation rule M1).

        New items of one kind first aired in a turn form one list under a fresh
        series; later ones of that kind in the same turn continue it.  A fresh
        series gets its ``L`` row (interpretation rule M2).
        """
        this_turn = {
            r.designator.series
            for r in self.rows
            if r.born == turn
            and is_ours(r.designator.series)
            and r.designator.series not in self.user_series()
            and (
                (r.kind == 'L' and r.summary == LIST_HEADINGS[kind])
                or (r.kind == kind and r.designator.depth == 0 and r.alias is None)
            )
        }
        if len(this_turn) > 1:
            listed = ', '.join(sorted(this_turn))
            raise DecisionNeededError(
                f'This turn already has several {KIND_NAMES[kind]} lists '
                f'({listed}).  Which one should the new item join?'
            )
        if this_turn:
            series = this_turn.pop()
            return Designator(series, max(self._numbers(series), default=0) + 1)
        series = self.next_series()
        self._append(
            Row(Designator(series), 'L', '--', turn, '--', LIST_HEADINGS[kind])
        )
        return Designator(series, 1)

    def add_item(self, kind: str, text: str, turn: str) -> Row:
        """A new notice, question or decision, born this turn."""
        summary = encode(text)
        state = 'LIVE' if kind in ITEM_KINDS else '--'
        return self._append(
            Row(self._allocate(kind, turn), kind, state, turn, '--', summary)
        )

    def add_past(self, kind: str, label: str, text: str) -> Row:
        """A live notice or question aired earlier under ``label``, with no turn.

        Its born column is ``--``: no attempt is made to say which turn aired it.
        So it never joins a turn's list under M1, while its series still counts
        as used.  The agent records one only when the user asks for it.
        """
        designator = parse(label)
        if designator is None or designator.number is None:
            raise RefusedError(f'{label!r} is not an item designator.')
        if not is_ours(designator.series):
            raise RefusedError(
                f'{designator} is in the ZA-ZZ block or contains Q; a label the '
                'user coined is recorded with desig coin.'
            )
        clashes = [r for r in self.rows if designator in r.names()]
        if clashes:
            labels = ', '.join(r.label for r in clashes)
            raise RefusedError(f'{designator} is already in the record: {labels}.')
        if designator.depth:
            parents = [r for r in self.rows if r.designator == designator.parent]
            if not parents:
                raise RefusedError(
                    f'{designator} needs its parent {designator.parent} in the '
                    'record first.'
                )
            if parents[0].kind != kind:
                raise RefusedError(
                    f'{designator.parent} is a {KIND_NAMES[parents[0].kind]}, so '
                    f'{designator} cannot be a {KIND_NAMES[kind]}.'
                )
        return self._append(Row(designator, kind, 'LIVE', '--', '--', encode(text)))

    def coin(
        self,
        label: str,
        text: str,
        turn: str,
        fka: str | None = None,
        outside_block: bool = False,
    ) -> Row:
        """A designator the user coined: a live notice under their label.

        The rules make it a notice born the turn it is coined.  A label in the
        series the agent allocates is refused unless ``outside_block`` says the user
        really wrote it, and ``fka`` carries an old label the user gave, as in
        ``ZA6 (FKA ZA5)``.
        """
        designator = parse(label)
        if designator is None or designator.depth:
            raise RefusedError(f'{label!r} is not a top-level designator.')
        if is_ours(designator.series) and not outside_block:
            raise RefusedError(
                f'{designator} is in a series the agent allocates, not the ZA-ZZ block '
                'the user coins from.  Pass --outside-block if the user wrote it.'
            )
        alias = None
        if fka is not None:
            alias = parse(fka)
            if alias is None or alias.depth:
                raise RefusedError(f'{fka!r} is not a top-level designator.')
        # The new label must be unused; an old label may be shared (see check),
        # but never be some row's current label.
        clashes = [r for r in self.rows if designator in r.names()]
        if alias is not None:
            clashes += [r for r in self.rows if r.designator == alias]
        if clashes:
            labels = ', '.join(r.label for r in clashes)
            raise DecisionNeededError(
                f'{label} clashes with {labels} in {self.path.name}.  '
                'Which label is meant?'
            )
        if outside_block and is_ours(designator.series):
            if designator.series not in self.user_series():
                self._append(
                    Row(
                        Designator(designator.series),
                        'L',
                        '--',
                        turn,
                        '--',
                        USER_SERIES_HEADING,
                    )
                )
        return self._append(
            Row(
                designator,
                'N',
                'LIVE',
                turn,
                '--',
                encode(text),
                alias,
                fka=bool(alias),
            )
        )

    def add_sub(self, parent_ref: str, text: str, turn: str) -> Row:
        """A sub-item of a live notice or question: ``H2`` gains ``H2.a``."""
        parent = self.one(parent_ref)
        if parent.kind not in ITEM_KINDS:
            raise RefusedError(
                f'{parent.label} is a {KIND_NAMES[parent.kind]}; only notices and '
                'questions take sub-items.'
            )
        if not parent.live:
            raise RefusedError(
                f'{parent.label} is {parent.state}; only a live item is sub-designated.'
            )
        base = parent.designator
        depth = base.depth + 1
        indexes = [
            sub_index(depth, d.subs[-1])
            for row in self.rows
            for d in row.names()
            if d.parent == base
        ]
        index = max((i for i in indexes if i is not None), default=-1) + 1
        designator = dataclasses.replace(
            base, subs=(*base.subs, sub_marker(depth, index))
        )
        return self._append(
            Row(designator, parent.kind, 'LIVE', turn, '--', encode(text))
        )

    def add_list(self, heading: str, turn: str) -> Row:
        """The next series for a chat list, recorded as an ``L`` row (M2)."""
        series = self.next_series()
        return self._append(
            Row(Designator(series), 'L', '--', turn, '--', encode(heading))
        )

    def reserve(self, series: str, heading: str, turn: str) -> Row | None:
        """Records a series as spoken for: a quoted foreign label, or a list
        aired before the record kept list rows.  None if it is already used."""
        series = series.upper()
        if not is_ours(series):
            raise RefusedError(
                f'{series} is not a series the agent allocates (it contains Q, or '
                'it is in the ZA-ZZ block reserved for the user).'
            )
        if series in self.used_series():
            return None
        return self._append(
            Row(Designator(series), 'L', '--', turn, '--', encode(heading))
        )

    # -- Changing items -----------------------------------------------------

    def _live_item(self, ref: str, action: str) -> Row:
        row = self.one(ref)
        if row.kind not in ITEM_KINDS:
            raise RefusedError(
                f'{row.label} is a {KIND_NAMES[row.kind]}; only notices and '
                f'questions are {action}.'
            )
        if not row.live:
            raise RefusedError(
                f'{row.label} is {row.state}; only a live item is {action}.'
            )
        return row

    def extend(self, ref: str, text: str, turn: str) -> Row:
        """Grows a live item with a new instance: the ORIGINAL/EXT form."""
        row = self._live_item(ref, 'extended')
        if not row.summary.startswith('ORIGINAL '):
            row.summary = f'ORIGINAL {row.born}: {row.summary}'
        row.summary += f'  EXT {turn}: {encode(text)}'
        self._changed(row)
        return row

    def revise(
        self,
        ref: str,
        text: str,
        turn: str,
        dropped: str | None,
        authority: str | None,
    ) -> Row:
        """Rewrites a row's summary behind the revision guard (M11).

        Any word of the old text missing from the new one needs ``dropped`` and
        ``authority``, and both are appended to the row, so that nothing is lost
        silently.
        """
        row = self.one(ref)
        new = encode(text)
        if bool(dropped) != bool(authority):
            raise RefusedError('--dropped and --authority go together.')
        missing = sorted(words(row.summary) - words(new))
        if missing and not dropped:
            shown = ', '.join(missing[:12]) + (', ...' if len(missing) > 12 else '')
            raise RefusedError(
                f'The revision of {row.label} drops words ({shown}).  Pass '
                '--dropped to say what went and --authority to say where the '
                'user sanctioned it.'
            )
        if dropped and authority:
            what, why = encode(dropped), encode(authority)
            new += f'  Revised {turn}: dropped {what} -- {why}'
        row.summary = new
        self._changed(row)
        return row

    def close(
        self, refs: list[str], verb: str, turn: str, why: str | None = None
    ) -> list[tuple[Row, str]]:
        """Ends items: ack, retire, close, answer or dismiss.

        ``ack`` on a question is a read-receipt and changes nothing; answering or
        dismissing a notice is refused.  An item already ended stays as it is.
        """
        state = VERB_STATES[verb]
        outcomes: list[tuple[Row, str]] = []
        for row in self.resolve(refs):
            if row.kind not in ITEM_KINDS:
                raise RefusedError(
                    f'{row.label} is a {KIND_NAMES[row.kind]}; it has no lifecycle.'
                )
            if verb == 'ack' and row.kind == 'Q':
                outcomes.append(
                    (row, 'stays LIVE: ACK on a question is only a read-receipt')
                )
                continue
            if verb in ('answer', 'dismiss') and row.kind == 'N':
                raise RefusedError(
                    f'{row.label} is a notice; notices are acked, retired or closed.'
                )
            if not row.live:
                outcomes.append((row, f'already {row.state}; unchanged'))
                continue
            row.state, row.closed = state, turn
            if why:
                row.summary += f'  {state.capitalize()} {turn}: {encode(why)}'
            self._changed(row)
            outcomes.append((row, state))
        return outcomes

    def redesignate(
        self, ref: str, turn: str, as_label: str | None = None, fka: bool = False
    ) -> Row:
        """Gives a live item a new designator, keeping the old one beside it (M13).

        A label the user names (``as_label``) is used as given, written with
        ``FKA`` when ``fka`` says the user wrote it that way: ``ZA6 (FKA ZA5)``.
        Otherwise the new designator is allocated as a new item of the same kind
        would be this turn (M1).  The old label is carried permanently: ``S8 (H4)``.
        """
        row = self._live_item(ref, 're-designated')
        if row.alias is not None:
            raise DecisionNeededError(
                f'{row.label} was already re-designated once.  Should it carry '
                'both old labels, and in what form?'
            )
        if any(
            d.top == row.designator and d.depth for r in self.rows for d in r.names()
        ):
            raise DecisionNeededError(
                f'{row.label} has sub-items.  Should they move to the new label too?'
            )
        if as_label is None:
            new = self._allocate(row.kind, turn)
        else:
            new = parse(as_label)
            if new is None or new.depth:
                raise RefusedError(f'{as_label!r} is not a top-level designator.')
            if any(new in r.names() for r in self.rows):
                raise DecisionNeededError(
                    f'{new} is already in {self.path.name}.  Which label should '
                    f'{row.label} take?'
                )
        row.alias, row.designator, row.fka = row.designator, new, fka
        self._changed(row)
        return row

    # -- Checking -----------------------------------------------------------

    def check(self) -> list[str]:
        """Every way the record breaks the format; empty when it is clean."""
        problems = list(self.problems)
        current: dict[Designator, str] = {}
        all_names = {d for row in self.rows for d in row.names()}
        for row in self.rows:
            where = row.label
            if row.designator in current:
                problems.append(
                    f'{where}: {row.designator} is also used by '
                    f'{current[row.designator]}'
                )
            current.setdefault(row.designator, where)
        for row in self.rows:
            # Several rows may share an old label; none may reuse a current one.
            if row.alias in current:
                problems.append(
                    f'{row.label}: {row.alias} is also used by {current[row.alias]}'
                )
        for row in self.rows:
            where = row.label
            number = row.designator.number
            if row.kind == 'L' and (number is not None or row.designator.subs):
                problems.append(f'{where}: an L row names a bare series')
            if row.kind != 'L' and number is None:
                problems.append(f'{where}: a {KIND_NAMES[row.kind]} needs a number')
            if row.kind in ITEM_KINDS:
                if row.state != 'LIVE' and row.state not in CLOSED_STATES:
                    problems.append(f'{where}: state {row.state!r} is not a state word')
                if row.live != (row.closed == '--'):
                    problems.append(
                        f'{where}: closed is {row.closed!r} while state is {row.state}'
                    )
            elif (row.state, row.closed) != ('--', '--'):
                problems.append(f'{where}: a {KIND_NAMES[row.kind]} has no lifecycle')
            for column, value in (('born', row.born), ('closed', row.closed)):
                if value != '--' and not (
                    TURN_ID.fullmatch(value) or _LEGACY_TURN.fullmatch(value)
                ):
                    problems.append(f'{where}: {column} {value!r} is not a turn id')
            top = row.designator.top
            if row.designator.depth and top not in all_names:
                problems.append(f'{where}: its top-level item {top} has no row')
        return problems


def preamble(session: Session) -> list[str]:
    """The comment lines a new record opens with."""
    lines = [f'# session-id: {session.session_id}']
    if session.title:
        lines.append(f'# session-name: {session.title} (at time of writing)')
    if session.log_path:
        lines.append(f'# user-inputs log: {session.relative(session.log_path)}')
    lines.append(
        f'# worktree {session.root}, branch {session.branch}.  turn ids are '
        '<turn>.<stamp> from the UserPromptSubmit hook, used verbatim.'
    )
    lines.append(
        '# kinds: N notice, Q question, D decision taken, L chat-list letter '
        '(docs/tool-spec-for-desig.md in TurnStyle, rule M2).'
    )
    return lines


def lock_path(path: Path) -> Path:
    """The lock file for the record at ``path``: ``.<name>.lock`` beside it."""
    return path.with_name(f'.{path.name}.lock')


@contextlib.contextmanager
def _locked(path: Path, *, write: bool) -> Iterator[None]:
    """Serializes desig calls on one record, across sessions on this machine.

    The lock sits beside the record, so anything allowed to write the record,
    a sandboxed session included, can take it.  A read of a record whose
    directory does not exist yet takes no lock rather than creating the directory.
    """
    if not path.parent.exists():
        if not write:
            yield
            return
        path.parent.mkdir(parents=True, exist_ok=True)
    with open(lock_path(path), 'w') as fh:
        fcntl.flock(fh, fcntl.LOCK_EX)
        yield


def _write(path: Path, text: str) -> None:
    """Replaces ``path`` atomically, keeping its mode."""
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(f'.{path.name}.{os.getpid()}.tmp')
    try:
        with open(tmp, 'w', encoding='utf-8', newline='\n') as fh:
            fh.write(text)
            fh.flush()
            os.fsync(fh.fileno())
        if path.exists():
            shutil.copymode(path, tmp)
        os.replace(tmp, path)
    finally:
        tmp.unlink(missing_ok=True)


@contextlib.contextmanager
def open_record(session: Session, *, write: bool) -> Iterator[Record]:
    """The session's record, locked; written back only if the body succeeds.

    A record with format problems is never written to: fixing it is a hand edit
    under the revision rules, not something to build on.
    """
    path = session.record_path
    with _locked(path, write=write):
        if path.exists():
            record = Record(path, path.read_text(encoding='utf-8'))
        elif write:
            record = Record.new(path, preamble(session))
        else:
            raise RefusedError(f'There is no record yet at {session.relative(path)}.')
        if write and record.problems:
            raise RefusedError(
                f'{session.relative(path)} has format problems; run desig check '
                'and repair them before changing it.'
            )
        yield record
        if write and record.dirty:
            _write(path, record.text())


def relocate(session: Session) -> str | None:
    """Moves the record to where the session's DISCARD status now puts it.

    The record is named for the session id, which a rename keeps, but a rename
    that adds or drops ``DISCARD`` moves it between ``docs/designators/`` and
    ``docs/designators/discard/``.  Returns a line describing the move, or None
    when there was nothing to move.  A tracked source is never moved, because
    that would delete a committed file, and two copies are never merged.
    """
    source, target = session.other_record_path, session.record_path
    if not source.exists():
        return None
    first, second = sorted((source, target), key=lambda p: str(p.absolute()))
    with _locked(first, write=True), _locked(second, write=True):
        if not source.exists():
            return None
        shown_source, shown_target = session.relative(source), session.relative(target)
        if target.exists():
            raise RefusedError(
                f'The record is in both {shown_source} and {shown_target}; keep one '
                'by hand before desig touches either.'
            )
        if is_tracked(source, session.root):
            raise DecisionNeededError(
                f'The session was renamed {"into" if session.is_discard else "out of"} '
                f'DISCARD, so its record belongs at {shown_target}, but '
                f'{shown_source} is tracked by git and moving it would delete a '
                'committed file.  Ask the user whether to move it by hand.'
            )
        target.parent.mkdir(parents=True, exist_ok=True)
        os.replace(source, target)
        note = (
            f'# moved from {shown_source} at turn {session.turn or "unknown"}: '
            f'session renamed to {session.title!r}'
        )
        lines = target.read_text(encoding='utf-8').splitlines(keepends=True)
        at = next(
            (i for i, line in enumerate(lines) if not line.startswith('#')), len(lines)
        )
        lines.insert(at, f'{note}\n')
        _write(target, ''.join(lines))
    return f'moved the record from {shown_source} to {shown_target}'


def follow(session: Session) -> str | None:
    """Copies the record to the project the session's log was copied into.

    When ``inputs`` copied the log into the project the session now runs in,
    the record is copied beside it, and the old one is left where it is,
    frozen.  Returns a line describing the copy, or None when there was nothing
    to copy.  A different record already there is never overwritten.
    """
    if session.moved_from is None:
        return None
    old_root = session.moved_from.parent.parent.parent
    source = old_root / session.record_path.relative_to(session.root)
    target = session.record_path
    if not source.exists() or source.resolve() == target.resolve():
        return None
    first, second = sorted((source, target), key=lambda p: str(p.absolute()))
    with _locked(first, write=True), _locked(second, write=True):
        text = source.read_text(encoding='utf-8')
        if target.exists():
            if target.read_text(encoding='utf-8') == text:
                return None
            raise DecisionNeededError(
                f'The session now runs in {session.root}, and its record is in '
                f'both {source} and {target}, with different contents.  Ask the '
                'user which to keep.'
            )
        target.parent.mkdir(parents=True, exist_ok=True)
        _write(target, text)
    return f'copied the record from {source} to {session.relative(target)}'


def load(path: Path) -> Record:
    """A record read without a session, for checking any file."""
    if not path.is_file():
        raise RefusedError(f'{path} does not exist.')
    return Record(path, path.read_text(encoding='utf-8'))
