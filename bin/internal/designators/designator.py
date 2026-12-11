"""Designator syntax: letter series, numbers, sub-markers and ranges.

Follows claude/rules/turnstyle.md -> *Lists & Designators*.  Series run A..Z, then
AA..YZ, then AAA onward, skipping every combination that contains Q.  The
two-letter Z_ block (ZA..ZZ) belongs to the user; bare Z is the agent's.  A new
series always follows the highest one used, so gaps are never refilled.

Sub-items are qualified by their parent with a dot: lowercase letters at the
first level (skipping q), lowercase roman numerals at the second, as in the
rules' own example ``B2.a.i``.  The rules show nothing deeper, so a third level
is a decision for the user.

Design, interpretation rules and maintenance rules: docs/tool-spec-for-desig.md.  Read it
before changing this file, and change it in the same commit.
"""

from __future__ import annotations

import dataclasses
import re
from collections.abc import Iterable

from . import DecisionNeededError

SUB_LETTERS = 'abcdefghijklmnoprstuvwxyz'
_ROMAN = (
    (1000, 'm'),
    (900, 'cm'),
    (500, 'd'),
    (400, 'cd'),
    (100, 'c'),
    (90, 'xc'),
    (50, 'l'),
    (40, 'xl'),
    (10, 'x'),
    (9, 'ix'),
    (5, 'v'),
    (4, 'iv'),
    (1, 'i'),
)
_SERIES = re.compile(r'[A-Z]+')
# The first sub-marker may follow the number without a dot (B2a); later ones
# may not, because B2ai could be B2.a.i or the two-letter marker B2.ai.
_DESIGNATOR = re.compile(
    r'(?P<series>[A-Za-z]+)(?P<number>\d+)'
    r'(?P<subs>(?:\.?[A-Za-z]+)?(?:\.[A-Za-z]+)*)'
)
_RANGE = re.compile(r'([A-Za-z]+)(\d+)-([A-Za-z]*)(\d+)')
# <id>-ext and <id> name the same item (interpretation rule M15).
_EXT = re.compile(r'-ext$', re.IGNORECASE)


def is_ours(series: str) -> bool:
    """Whether the agent may allocate this letter series."""
    return (
        bool(_SERIES.fullmatch(series))
        and 'Q' not in series
        and not (len(series) == 2 and series[0] == 'Z')
    )


def series_key(series: str) -> tuple[int, str]:
    """Allocation order: shorter series first, then alphabetical."""
    return (len(series), series)


def _increment(series: str) -> str:
    """The next string in allocation order, ignoring every exclusion."""
    chars = list(series)
    for i in range(len(chars) - 1, -1, -1):
        if chars[i] != 'Z':
            chars[i] = chr(ord(chars[i]) + 1)
            return ''.join(chars[: i + 1]) + 'A' * (len(chars) - i - 1)
    return 'A' * (len(series) + 1)


def successor(series: str) -> str:
    """The first series the agent may allocate after this one."""
    candidate = _increment(series)
    while not is_ours(candidate):
        candidate = _increment(candidate)
    return candidate


def next_series(used: Iterable[str], users: Iterable[str] = ()) -> str:
    """The series after the highest of the agent's series in ``used``.

    ``users`` are series the user coined outside ZA-ZZ: they neither raise the
    high-water mark nor are ever handed out.
    """
    users = set(users)
    highest = max(
        (s for s in used if is_ours(s) and s not in users),
        key=series_key,
        default=None,
    )
    candidate = 'A' if highest is None else successor(highest)
    while candidate in users:
        candidate = successor(candidate)
    return candidate


def roman(value: int) -> str:
    """A positive integer as a lowercase roman numeral."""
    out = []
    for amount, numeral in _ROMAN:
        while value >= amount:
            out.append(numeral)
            value -= amount
    return ''.join(out)


def roman_value(text: str) -> int | None:
    """The value of a canonically written lowercase roman numeral, else None."""
    total, rest = 0, text
    for amount, numeral in _ROMAN:
        while rest.startswith(numeral):
            total += amount
            rest = rest[len(numeral) :]
    if rest or not total or roman(total) != text:
        return None
    return total


def _letter_marker(index: int) -> str:
    """The index-th (0-based) letter marker: a..z without q, then aa, ab, ..."""
    out, n = '', index + 1
    while n:
        n, rem = divmod(n - 1, len(SUB_LETTERS))
        out = SUB_LETTERS[rem] + out
    return out


def _letter_index(marker: str) -> int | None:
    """Inverse of _letter_marker, or None for a marker it would never produce."""
    n = 0
    for ch in marker:
        pos = SUB_LETTERS.find(ch)
        if pos < 0:
            return None
        n = n * len(SUB_LETTERS) + pos + 1
    return n - 1 if marker else None


def sub_marker(depth: int, index: int) -> str:
    """The index-th (0-based) sub-marker at a depth below a top-level item."""
    if depth == 1:
        return _letter_marker(index)
    if depth == 2:
        return roman(index + 1)
    raise DecisionNeededError(
        'The rules show sub-markers only two levels deep (B2.a.i).  How should '
        f'a level-{depth} sub-item be marked?'
    )


def sub_index(depth: int, marker: str) -> int | None:
    """Inverse of sub_marker, or None for a marker it would never produce."""
    if depth == 1:
        return _letter_index(marker)
    if depth == 2:
        value = roman_value(marker)
        return None if value is None else value - 1
    return None


@dataclasses.dataclass(frozen=True)
class Designator:
    """A parsed designator: ``S1``, ``H2.a``, ``B2.a.i``, or a bare series ``K``.

    A bare series (no number) names a chat list as a whole, as an ``L`` row does.
    """

    series: str
    number: int | None = None
    subs: tuple[str, ...] = ()

    def __str__(self) -> str:
        head = self.series if self.number is None else f'{self.series}{self.number}'
        return head + ''.join(f'.{s}' for s in self.subs)

    @property
    def depth(self) -> int:
        return len(self.subs)

    @property
    def parent(self) -> Designator | None:
        return dataclasses.replace(self, subs=self.subs[:-1]) if self.subs else None

    @property
    def top(self) -> Designator:
        return dataclasses.replace(self, subs=())

    def sort_key(self) -> tuple:
        subs = []
        for depth, marker in enumerate(self.subs, start=1):
            index = sub_index(depth, marker)
            subs.append((0, index, '') if index is not None else (1, 0, marker))
        return (series_key(self.series), self.number or 0, tuple(subs))


def parse(text: str, *, bare_series: bool = False) -> Designator | None:
    """Parses a designator in the forms the user writes: ``b1``, ``B2a``, ``B2.a``.

    The series is upper-cased and sub-markers lower-cased.  A trailing ``-ext``
    is dropped, because ``B2-ext`` is ``B2`` (M15).  With ``bare_series``, a
    series alone (``K``) is accepted too.  Returns None for anything else.
    """
    text = strip_ext(text)
    if bare_series and _SERIES.fullmatch(text.upper()):
        return Designator(text.upper())
    match = _DESIGNATOR.fullmatch(text)
    if not match:
        return None
    subs = tuple(s.lower() for s in match['subs'].lstrip('.').split('.') if s)
    return Designator(match['series'].upper(), int(match['number']), subs)


def strip_ext(text: str) -> str:
    """``text`` without surrounding space or a trailing ``-ext`` (M15)."""
    return _EXT.sub('', text.strip())


def parse_range(text: str) -> tuple[str, int, int] | None:
    """Parses ``KK1-KK7`` or ``KK1-7`` into (series, first, last); else None."""
    match = _RANGE.fullmatch(text.strip())
    if not match:
        return None
    series, first, other, last = match.groups()
    series = series.upper()
    if other and other.upper() != series:
        raise DecisionNeededError(
            f'The range {text} spans the series {series} and {other.upper()}.  '
            'Which items does it mean?'
        )
    if int(first) > int(last):
        raise DecisionNeededError(
            f'The range {text} runs backwards.  Which items does it mean?'
        )
    return series, int(first), int(last)
