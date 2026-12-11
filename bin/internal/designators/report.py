r"""Renders the end-of-response report from the session record.

Implements claude/rules/turnstyle.md -> *Notices & Questions*: the fixed block order
(*Placement and order*) and the three reporting tiers (*How much to report in
chat*), with interpretation rules M3 (``-ext`` stays on an item once it has
been extended) and M4 (the one-line summary).  The agent pastes the output
verbatim as the last thing in its response, so the report and the record can
never disagree.

Design, interpretation rules and maintenance rules: docs/tool-spec-for-desig.md.  Read it
before changing this file, and change it in the same commit.
"""

from __future__ import annotations

import re

from . import RefusedError
from .designator import parse
from .record import ITEM_KINDS, Record, Row
from .session import Session

FULL_TIER_MAX = 8
LINE_TIER_MAX = 10
SUMMARY_LIMIT = 150
LIKELY_LIMIT = 150
_ORIGINAL = re.compile(r'ORIGINAL \S+: ')
_BOLD_LEAD = re.compile(r'\*\*(.+?)\*\*')
_SENTENCE = re.compile(r'(.+?[.!?])(?=\s|$)')
_TURN = re.compile(r't?(\d+)(?:\.(\S+))?')


def turn_key(turn: str) -> tuple[int, str]:
    """Orders turn ids, bare ``t<N>`` markers included."""
    match = _TURN.fullmatch(turn)
    return (int(match[1]), match[2] or '') if match else (1 << 30, turn)


def tier(live_count: int) -> str:
    """``full``, ``line`` or ``bulk``, by the number of live items."""
    if live_count <= FULL_TIER_MAX:
        return 'full'
    return 'line' if live_count <= LINE_TIER_MAX else 'bulk'


def one_line(summary: str) -> str:
    """An item's one-line form (interpretation rule M4).

    Its opening bold sentence if it has one, else its first sentence cut at
    SUMMARY_LIMIT characters.
    """
    text = _ORIGINAL.sub('', summary, count=1)
    bold = _BOLD_LEAD.match(text)
    if bold:
        return bold[0]
    text = text.split(r'\n', 1)[0]
    sentence = _SENTENCE.match(text)
    first = sentence[1] if sentence else text
    if len(first) <= SUMMARY_LIMIT:
        return first
    return first[: SUMMARY_LIMIT - 1].rstrip() + '…'


def _label(row: Row) -> str:
    """The designator as shown: ``-ext`` once the item has been extended (M3)."""
    ext = '-ext' if row.kind in ITEM_KINDS and row.extended else ''
    return f'{row.designator}{ext}{row.old_label}'


def _item(row: Row, turn: str, full: bool) -> str:
    indent = '   ' * row.designator.depth
    if full:
        text = row.summary.replace(r'\n', '\n' + indent + '   ')
    else:
        text = one_line(row.summary)
    return f'{indent}{_label(row)}. {text}'


def _block(heading: str, lines: list[str], intro: str | None = None) -> str:
    parts = [heading]
    if intro:
        parts.append(intro)
    parts.append('\n'.join(lines))
    return '\n\n'.join(parts)


def _live_ref(record: Record, ref: str, what: str) -> str:
    """A designator named on the command line, checked to be a live item."""
    designator = parse(ref)
    row = record.find(designator) if designator else None
    if row is None or row.kind not in ITEM_KINDS or not row.live:
        raise RefusedError(f'{what} {ref!r} does not name a live notice or question.')
    return row.label


def render(
    record: Record,
    session: Session,
    likely: list[tuple[str, str]],
    warnings: list[tuple[str, str]],
) -> str:
    """The report: DECISIONS TAKEN, LIKELY RESOLVED, NOTICES, QUESTIONS, WARNINGS.

    ``likely`` pairs a designator with why it looks resolved; ``warnings`` pairs
    one with the line that re-flags it.  Blocks with nothing in them are left out.
    """
    turn = session.require_given_turn()
    rows = record.rows
    tops = {row.designator: row for row in rows}

    def order(row: Row) -> tuple:
        top = tops.get(row.designator.top, row)
        return (turn_key(top.born), row.designator.sort_key())

    live = sorted((r for r in rows if r.kind in ITEM_KINDS and r.live), key=order)
    decisions = sorted((r for r in rows if r.kind == 'D' and r.born == turn), key=order)
    level = tier(len(live))
    full = level == 'full'

    blocks = []
    if decisions:
        blocks.append(
            _block('**DECISIONS TAKEN**', [_item(r, turn, True) for r in decisions])
        )
    if level == 'bulk' or likely:
        lines = []
        for ref, why in likely:
            if len(why) > LIKELY_LIMIT:
                raise RefusedError(
                    f'The likely-resolved reason for {ref} is {len(why)} '
                    f'characters; the limit is {LIKELY_LIMIT}.'
                )
            lines.append(f'- {_live_ref(record, ref, "--likely")} — {why}')
        blocks.append(
            _block('**LIKELY RESOLVED ITEMS**', lines or ['None judged resolved.'])
        )

    intro = None
    if not full:
        intro = (
            f'{len(live)} items are live, so each gets one line here; the full '
            f'text is in `{session.relative(record.path)}`.'
        )
    for heading, kind in (('**NOTICES**', 'N'), ('**QUESTIONS**', 'Q')):
        group = [r for r in live if r.kind == kind]
        if not group:
            continue
        if level == 'bulk' and intro:
            heading += '  -----> consider bulk retirement'
        blocks.append(_block(heading, [_item(r, turn, full) for r in group], intro))
        intro = None

    if warnings:
        lines = [
            f'{_live_ref(record, ref, "--warn")} — {text}' for ref, text in warnings
        ]
        blocks.append(_block('**WARNINGS**', lines))
    return '\n\n'.join(blocks)
