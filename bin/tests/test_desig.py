#!/usr/bin/env python3
"""Tests for ``desig`` (bin/desig, bin/internal/designators/).

Each class pins one rule from claude/rules/turnstyle.md or one interpretation rule
from docs/tool-spec-for-desig.md, so that a failure names the rule it breaks.  Run with
``python3 bin/tests/test_desig.py``.
"""

from __future__ import annotations

import contextlib
import datetime
import io
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / 'bin' / 'internal'))

from designators import DecisionNeededError, RefusedError, cli  # noqa: E402
from designators import inputs as inputs_mod  # noqa: E402
from designators.designator import (  # noqa: E402
    next_series,
    parse,
    parse_range,
    sub_marker,
    successor,
)
from designators.record import Record, open_record  # noqa: E402
from designators.report import one_line, render  # noqa: E402
from designators.session import Session  # noqa: E402

SID = '11111111-2222-3333-4444-555555555555'
T1 = '1.20260101T000000'
T2 = '2.20260102T000000'
HEADER = 'designator\tkind\tstate\tborn\tclosed\tsummary'


def make_record(rows: str = '') -> Record:
    return Record(Path('/nonexistent/x.tsv'), f'# c\n{HEADER}\n{rows}')


def make_session(root: Path, turn: str | None = T1) -> Session:
    return Session(SID, root, None, 'test', turn, 'main', explicit_turn=True)


class LetterSeries(unittest.TestCase):
    def test_skips_q_and_the_users_block(self) -> None:
        self.assertEqual(successor('P'), 'R')
        self.assertEqual(successor('Z'), 'AA')
        self.assertEqual(successor('AP'), 'AR')
        self.assertEqual(successor('YP'), 'YR')
        self.assertEqual(successor('YZ'), 'AAA')

    def test_next_follows_the_highest_and_never_refills_gaps(self) -> None:
        self.assertEqual(next_series([]), 'A')
        self.assertEqual(next_series(['A', 'T', 'C']), 'U')
        self.assertEqual(next_series(['B', 'ZA']), 'C')


class SubMarkers(unittest.TestCase):
    def test_letters_skip_q_then_roman_numerals(self) -> None:
        self.assertEqual(sub_marker(1, 0), 'a')
        self.assertEqual(sub_marker(1, 15), 'p')
        self.assertEqual(sub_marker(1, 16), 'r')
        self.assertEqual(sub_marker(1, 25), 'aa')
        self.assertEqual(sub_marker(2, 0), 'i')
        self.assertEqual(sub_marker(2, 3), 'iv')

    def test_a_third_level_is_the_users_decision(self) -> None:
        with self.assertRaises(DecisionNeededError):
            sub_marker(3, 0)


class Parsing(unittest.TestCase):
    def test_user_forms_normalize(self) -> None:
        self.assertEqual(str(parse('b1')), 'B1')
        self.assertEqual(str(parse('B2a')), 'B2.a')
        self.assertEqual(str(parse('B2.a.i')), 'B2.a.i')
        self.assertIsNone(parse('K'))
        self.assertEqual(str(parse('K', bare_series=True)), 'K')

    def test_ranges(self) -> None:
        self.assertEqual(parse_range('KK1-KK7'), ('KK', 1, 7))
        self.assertEqual(parse_range('kk1-7'), ('KK', 1, 7))
        with self.assertRaises(DecisionNeededError):
            parse_range('A1-B2')


class FreshSeriesPerKindPerTurn(unittest.TestCase):
    """Interpretation rules M1 and M2."""

    def test_allocation(self) -> None:
        record = make_record()
        self.assertEqual(record.add_item('N', 'one', T1).label, 'A1')
        self.assertEqual(record.add_item('N', 'two', T1).label, 'A2')
        self.assertEqual(record.add_item('Q', 'three', T1).label, 'B1')
        self.assertEqual(record.add_item('D', 'four', T1).label, 'C1')
        self.assertEqual(record.add_item('N', 'five', T2).label, 'D1')
        self.assertEqual(record.add_list('Body list', T2).label, 'E')
        kinds = [(r.label, r.kind) for r in record.rows if r.kind == 'L']
        self.assertEqual(
            kinds, [('A', 'L'), ('B', 'L'), ('C', 'L'), ('D', 'L'), ('E', 'L')]
        )

    def test_a_redesignation_opens_the_turns_list_and_later_items_join_it(
        self,
    ) -> None:
        record = make_record(f'B1\tN\tLIVE\t{T1}\t--\told notice\n')
        self.assertEqual(record.redesignate('B1', T2).label, 'C1 (B1)')
        self.assertEqual(record.add_item('N', 'new notice', T2).label, 'C2')

    def test_a_user_label_born_this_turn_is_not_claudes_list(self) -> None:
        record = make_record(f'ZA8\tN\tLIVE\t{T1}\t--\tthe user coined this\n')
        self.assertEqual(record.add_item('N', 'mine', T1).label, 'A1')

    def test_prose_above_the_header_is_not_a_series(self) -> None:
        record = Record(Path('/x.tsv'), f'Session notes\n{HEADER}\n')
        self.assertEqual(record.add_item('N', 'x', T1).label, 'A1')

    def test_a_damaged_row_still_reserves_its_series(self) -> None:
        record = Record(Path('/x.tsv'), f'{HEADER}\nK4\tN\tbroken\n')
        self.assertIn('K', record.used_series())

    def test_reserved_series_are_skipped(self) -> None:
        record = make_record()
        self.assertIsNotNone(record.reserve('F', "quoted a doc's F3", T1))
        self.assertIsNone(record.reserve('F', 'again', T1))
        self.assertEqual(record.add_item('N', 'x', T1).label, 'G1')
        with self.assertRaises(RefusedError):
            record.reserve('ZB', 'the user owns it', T1)


class Lifecycle(unittest.TestCase):
    def setUp(self) -> None:
        self.record = make_record(
            f'B1\tN\tLIVE\t{T1}\t--\tnotice one\n'
            f'B2\tN\tLIVE\t{T1}\t--\tnotice two\n'
            f'B3\tN\tACKED\t{T1}\t{T1}\tnotice three\n'
            f'C1\tQ\tLIVE\t{T1}\t--\tquestion one\n'
            f'A1\tD\t--\t{T1}\t--\tdecision\n'
        )

    def test_ack_ends_a_notice_with_this_turn(self) -> None:
        [(row, outcome)] = self.record.close(['b1'], 'ack', T2)
        self.assertEqual((outcome, row.state, row.closed), ('ACKED', 'ACKED', T2))

    def test_ack_on_a_question_is_a_read_receipt(self) -> None:
        [(row, outcome)] = self.record.close(['C1'], 'ack', T2)
        self.assertTrue(row.live)
        self.assertIn('read-receipt', outcome)

    def test_answer_records_the_answer(self) -> None:
        self.record.close(['C1'], 'answer', T2, 'yes')
        row = self.record.find(parse('C1'))
        self.assertEqual(row.state, 'ANSWERED')
        self.assertTrue(row.summary.endswith(f'Answered {T2}: yes'))

    def test_notices_are_not_answered_and_decisions_have_no_lifecycle(self) -> None:
        with self.assertRaises(RefusedError):
            self.record.close(['B1'], 'answer', T2, 'x')
        with self.assertRaises(RefusedError):
            self.record.close(['A1'], 'retire', T2)

    def test_a_range_covers_only_live_items(self) -> None:
        outcomes = self.record.close(['B1-B3'], 'retire', T2)
        self.assertEqual([r.label for r, _ in outcomes], ['B1', 'B2'])

    def test_unknown_items_need_a_decision(self) -> None:
        with self.assertRaises(DecisionNeededError):
            self.record.close(['B9'], 'ack', T2)
        with self.assertRaises(DecisionNeededError):
            self.record.close(['X1-X4'], 'ack', T2)

    def test_extend_keeps_the_original_text(self) -> None:
        self.record.extend('B1', 'more', T2)
        self.record.extend('B1', 'again', T2)
        summary = self.record.find(parse('B1')).summary
        self.assertEqual(
            summary, f'ORIGINAL {T1}: notice one  EXT {T2}: more  EXT {T2}: again'
        )

    def test_revision_guard(self) -> None:
        """Interpretation rule M11."""
        self.record.revise('B1', 'notice one, sharpened', T2, None, None)
        with self.assertRaises(RefusedError):
            self.record.revise('B1', 'notice', T2, None, None)
        row = self.record.revise('B1', 'notice', T2, '"one, sharpened"', 'you, at t2')
        self.assertIn(
            f'Revised {T2}: dropped "one, sharpened" -- you, at t2', row.summary
        )

    def test_revision_guard_reads_an_encoded_break_as_a_space(self) -> None:
        self.record.revise('B1', 'notice one\\nD8 waits', T2, None, None)
        self.record.revise('B1', 'D8 waits on notice one', T2, None, None)

    def test_sub_items(self) -> None:
        self.assertEqual(self.record.add_sub('B1', 'first', T2).label, 'B1.a')
        self.assertEqual(self.record.add_sub('B1', 'second', T2).label, 'B1.b')
        self.assertEqual(self.record.add_sub('B1.a', 'deeper', T2).label, 'B1.a.i')
        with self.assertRaises(RefusedError):
            self.record.add_sub('B3', 'closed parent', T2)

    def test_redesignation_carries_the_old_label(self) -> None:
        row = self.record.redesignate('B2', T2)
        self.assertEqual(row.label, 'D1 (B2)')
        self.assertIs(self.record.find(parse('B2')), row)

    def test_a_label_the_user_names_is_used_as_given(self) -> None:
        """Interpretation rule M13."""
        row = self.record.redesignate('B2', T2, 'ZB1', fka=True)
        self.assertEqual(row.label, 'ZB1 (FKA B2)')
        with self.assertRaises(DecisionNeededError):
            self.record.redesignate('B1', T2, 'ZB1')

    def test_id_and_id_ext_name_the_same_item(self) -> None:
        """Interpretation rule M15."""
        self.assertIs(self.record.one('B1-ext'), self.record.one('b1'))
        [(row, outcome)] = self.record.close(['B1-EXT'], 'ack', T2)
        self.assertEqual((row.label, outcome), ('B1', 'ACKED'))


class UserCoinedLabels(unittest.TestCase):
    """A designator the user coins is a notice under their label."""

    def test_coin_records_a_live_notice_born_this_turn(self) -> None:
        record = make_record()
        row = record.coin('za8', 'their request', T2)
        self.assertEqual(
            (row.label, row.kind, row.state, row.born), ('ZA8', 'N', 'LIVE', T2)
        )
        self.assertEqual(record.add_item('N', 'mine', T2).label, 'A1')

    def test_an_outside_label_never_steers_allocation(self) -> None:
        record = make_record(f'F1\tN\tLIVE\t{T1}\t--\tmine\n')
        record.coin('X1', 'theirs', T2, outside_block=True)
        self.assertIn('X', record.user_series())
        self.assertEqual(record.add_item('N', 'mine', T2).label, 'G1')
        self.assertEqual(next_series(['W'], ['X']), 'Y')

    def test_fka_and_refusals(self) -> None:
        record = make_record(f'ZA5\tN\tLIVE\t{T1}\t--\told\n')
        with self.assertRaises(DecisionNeededError):
            record.coin('ZA5', 'again', T2)
        with self.assertRaises(DecisionNeededError):
            record.coin('ZA9', 'reuses a current label as its old one', T2, fka='ZA5')
        self.assertEqual(record.coin('ZA6', 'x', T2, fka='ZA4').label, 'ZA6 (FKA ZA4)')
        with self.assertRaises(RefusedError):
            record.coin('B3', 'in the series the agent allocates', T2)
        self.assertEqual(record.coin('B3', 'x', T2, outside_block=True).label, 'B3')
        with self.assertRaises(RefusedError):
            record.coin('ZA8.a', 'a sub-label', T2)


class PastItems(unittest.TestCase):
    """An item aired earlier is recorded under its label with no turn (born --)."""

    def test_a_past_item_has_no_turn_and_never_joins_a_turns_list(self) -> None:
        record = make_record()
        row = record.add_past('Q', 'c1', 'asked earlier')
        self.assertEqual(
            (row.label, row.kind, row.state, row.born, row.closed),
            ('C1', 'Q', 'LIVE', '--', '--'),
        )
        self.assertEqual(record.add_past('Q', 'C2', 'also earlier').label, 'C2')
        self.assertEqual(record.add_item('Q', 'asked now', T2).label, 'D1')
        self.assertEqual(record.problems, [])

    def test_a_past_sub_item_needs_its_parent_of_the_same_kind(self) -> None:
        record = make_record(f'B1\tN\tLIVE\t{T1}\t--\tparent\n')
        self.assertEqual(record.add_past('N', 'B1.a', 'sub').label, 'B1.a')
        with self.assertRaises(RefusedError):
            record.add_past('N', 'D1.a', 'no parent')
        with self.assertRaises(RefusedError):
            record.add_past('Q', 'B1.b', 'parent is a notice')

    def test_refusals(self) -> None:
        record = make_record(f'B1\tN\tLIVE\t{T1}\t--\tthere\n')
        for label in ('B1', 'ZA1', 'AQ1', 'C', 'nonsense'):
            with self.subTest(label=label), self.assertRaises(RefusedError):
                record.add_past('N', label, 'x')

    def test_the_report_lists_past_items_after_the_others(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            rows = f'D1\tN\tLIVE\t--\t--\tpast\nE1\tN\tLIVE\t{T1}\t--\tnow\n'
            record = Record(
                Path(tmp) / 'docs' / 'designators' / f'{SID}.tsv', f'{HEADER}\n{rows}'
            )
            text = render(record, make_session(Path(tmp), T2), [], [])
        self.assertLess(text.index('E1. now'), text.index('D1. past'))


class UserRedesignatedLabels(unittest.TestCase):
    """The user may re-designate their own label, FKA form included, into two."""

    def setUp(self) -> None:
        self.rows = (
            f'ZA6 (FKA ZA5)\tN\tLIVE\t{T1}\t--\textract\n'
            f'ZA7 (FKA ZA5)\tN\tLIVE\t{T1}\t--\treview\n'
        )
        self.record = make_record(self.rows)

    def test_the_fka_form_parses_and_is_written_back(self) -> None:
        self.assertEqual(self.record.problems, [])
        self.assertEqual(self.record.check(), [])
        self.assertEqual(self.record.find(parse('ZA6')).label, 'ZA6 (FKA ZA5)')
        self.record.close(['ZA6'], 'ack', T2)
        self.assertIn(f'ZA6 (FKA ZA5)\tN\tACKED\t{T1}\t{T2}\t', self.record.text())

    def test_a_shared_old_label_asks_which(self) -> None:
        with self.assertRaises(DecisionNeededError):
            self.record.find(parse('ZA5'))

    def test_id_and_id_ext_rows_are_one_item_twice(self) -> None:
        """Interpretation rule M15."""
        record = make_record(
            f'V1\tN\tLIVE\t{T1}\t--\ta\nV1-ext\tN\tLIVE\t{T1}\t--\tb\n'
        )
        self.assertTrue(any('also used by' in p for p in record.check()))

    def test_an_old_label_may_not_reuse_a_current_one(self) -> None:
        record = make_record(self.rows + f'ZA5\tN\tLIVE\t{T1}\t--\tclash\n')
        self.assertTrue(any('also used by' in p for p in record.check()))


class Preservation(unittest.TestCase):
    def test_unchanged_rows_are_written_back_byte_for_byte(self) -> None:
        text = (
            '# comment\n\n'
            f'{HEADER}\n'
            f'H2-ext\tN\tRETIRED\tt1\tt2\tlegacy "quoted", commas\n'
            f'B1\tN\tLIVE\t{T1}\t--\tlive\n'
        )
        record = Record(Path('/x.tsv'), text)
        self.assertEqual(record.problems, [])
        self.assertEqual(record.text(), text)
        record.close(['B1'], 'ack', T2)
        self.assertIn(
            'H2-ext\tN\tRETIRED\tt1\tt2\tlegacy "quoted", commas\n', record.text()
        )

    def test_check_finds_format_problems(self) -> None:
        record = make_record(
            f'B1\tN\tLIVE\t{T1}\t{T2}\tbad closed\nB1\tQ\tLIVE\t{T1}\t--\tdup\n'
        )
        problems = record.check()
        self.assertTrue(any('closed is' in p for p in problems))
        self.assertTrue(any('also used by' in p for p in problems))


class Report(unittest.TestCase):
    """Report tiers, with interpretation rules M3 and M4."""

    def rows(self, count: int) -> str:
        return ''.join(
            f'B{n}\tN\tLIVE\t{T1}\t--\t**Lead {n}.** Detail {n}.\n'
            for n in range(1, count + 1)
        )

    def render(self, rows: str, likely=(), warnings=()) -> str:
        with tempfile.TemporaryDirectory() as tmp:
            record = Record(
                Path(tmp) / 'docs' / 'designators' / f'{SID}.tsv', f'{HEADER}\n{rows}'
            )
            return render(
                record, make_session(Path(tmp), T2), list(likely), list(warnings)
            )

    def test_eight_live_items_are_shown_in_full(self) -> None:
        text = self.render(self.rows(8))
        self.assertIn('B8. **Lead 8.** Detail 8.', text)
        self.assertNotIn('one line', text)

    def test_nine_live_items_get_one_line_each(self) -> None:
        text = self.render(self.rows(9))
        self.assertIn('B9. **Lead 9.**\n', text + '\n')
        self.assertIn('9 items are live', text)
        self.assertNotIn('bulk retirement', text)

    def test_eleven_live_items_add_the_marker_and_likely_section(self) -> None:
        text = self.render(self.rows(11), likely=[('B1', 'done')])
        self.assertIn('**NOTICES**  -----> consider bulk retirement', text)
        likely = text.index('**LIKELY RESOLVED ITEMS**')
        self.assertLess(likely, text.index('**NOTICES**'))
        self.assertIn('- B1 — done', text)

    def test_block_order_and_decisions_of_this_turn_only(self) -> None:
        rows = (
            f'A1\tD\t--\t{T1}\t--\told decision\n'
            f'A2\tD\t--\t{T2}\t--\tnew decision\n'
            f'C1\tQ\tLIVE\t{T1}\t--\ta question\n'
            f'B1\tN\tLIVE\t{T1}\t--\ta notice\n'
        )
        text = self.render(rows, warnings=[('B1', 'do not miss this')])
        order = [
            text.index(h)
            for h in (
                '**DECISIONS TAKEN**',
                '**NOTICES**',
                '**QUESTIONS**',
                '**WARNINGS**',
            )
        ]
        self.assertEqual(order, sorted(order))
        self.assertIn('A2. new decision', text)
        self.assertNotIn('old decision', text)

    def test_ext_stays_once_added(self) -> None:
        """Interpretation rule M3."""
        now = f'B1\tN\tLIVE\t{T1}\t--\tORIGINAL {T1}: x  EXT {T2}: y\n'
        before = f'B1\tN\tLIVE\t{T1}\t--\tORIGINAL {T1}: x  EXT {T1}: y\n'
        legacy = f'B1-ext\tN\tLIVE\t{T1}\t--\tx\n'
        plain = f'B1\tN\tLIVE\t{T1}\t--\tx\n'
        self.assertIn('B1-ext.', self.render(now))
        self.assertIn('B1-ext.', self.render(before))
        self.assertIn('B1-ext.', self.render(legacy))
        self.assertNotIn('-ext', self.render(plain))

    def test_the_old_label_shows_in_its_written_form(self) -> None:
        rows = (
            f'ZA6 (FKA ZA5)\tN\tLIVE\t{T1}\t--\textract\n'
            f'C1 (B1)\tN\tLIVE\t{T1}\t--\tmoved\n'
        )
        text = self.render(rows)
        self.assertIn('ZA6 (FKA ZA5). extract', text)
        self.assertIn('C1 (B1). moved', text)

    def test_one_line_form(self) -> None:
        self.assertEqual(one_line('**Bold lead.** More.'), '**Bold lead.**')
        self.assertEqual(one_line('First sentence. Second.'), 'First sentence.')
        self.assertEqual(one_line(f'ORIGINAL {T1}: Plain. More.'), 'Plain.')
        long = 'x' * 200
        self.assertEqual(len(one_line(long)), 150)


class Transactions(unittest.TestCase):
    def test_a_failed_body_writes_nothing(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            session = make_session(Path(tmp))
            with open_record(session, write=True) as record:
                record.add_item('N', 'kept', T1)
            before = session.record_path.read_text()
            with self.assertRaises(DecisionNeededError):
                with open_record(session, write=True) as record:
                    record.add_item('N', 'not kept', T1)
                    record.close(['Z9'], 'ack', T1)
            self.assertEqual(session.record_path.read_text(), before)

    def test_the_lock_sits_beside_the_record(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            session = make_session(Path(tmp))
            with open_record(session, write=True) as record:
                record.add_item('N', 'kept', T1)
            lock = session.record_path.with_name(f'.{session.record_path.name}.lock')
            self.assertTrue(lock.is_file())

    def test_a_read_creates_no_directory_for_its_lock(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            session = make_session(Path(tmp))
            directory = session.record_path.parent
            shutil.rmtree(directory, ignore_errors=True)
            with self.assertRaises(RefusedError):
                with open_record(session, write=False):
                    pass
            self.assertFalse(directory.exists())

    def test_a_damaged_record_is_never_written(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            session = make_session(Path(tmp))
            session.record_path.parent.mkdir(parents=True)
            session.record_path.write_text(f'{HEADER}\nbroken line\n')
            with self.assertRaises(RefusedError):
                with open_record(session, write=True):
                    pass


class CommandLine(unittest.TestCase):
    """End to end through cli.main, with a fake sessions directory and log."""

    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        root = Path(self.tmp.name)
        self.log = root / 'docs' / 'user_inputs' / f'2026-01-01__test__{SID}.md'
        self.log.parent.mkdir(parents=True)
        header = json.dumps({'title': 'test', 'session_id': SID, 'created': 'x'})
        self.log.write_text(
            f'# {header}\n\n## Input {T1} (test)\nhello\n\n## Input {T2} (test)\nagain\n'
        )
        sessions = root / 'sessions'
        sessions.mkdir()
        (sessions / SID).write_text(str(self.log))
        self.saved = inputs_mod.SESSIONS_DIR, inputs_mod.PROJECTS_DIR
        inputs_mod.SESSIONS_DIR = sessions
        inputs_mod.PROJECTS_DIR = root / 'projects'
        self.transcript = root / 'projects' / '-p' / f'{SID}.jsonl'
        self.transcript.parent.mkdir(parents=True)
        self.write_transcript(
            ('20260101T000000', 'p1', 'hello'), ('20260102T000000', 'p2', 'again')
        )
        self.record = root / 'docs' / 'designators' / f'{SID}.tsv'
        self.failures = self.record.with_name(f'.{SID}.failures.log')
        self.saved_failure_dir = cli.FAILURE_DIR
        cli.FAILURE_DIR = root / 'failures'
        # Outside any repository, so a call that fails before it finds the
        # session cannot log the failure into the real one.
        self.saved_cwd = os.getcwd()
        os.chdir(root)

    def tearDown(self) -> None:
        os.chdir(self.saved_cwd)
        cli.FAILURE_DIR = self.saved_failure_dir
        inputs_mod.SESSIONS_DIR, inputs_mod.PROJECTS_DIR = self.saved
        self.tmp.cleanup()

    def write_transcript(self, *prompts: tuple[str, str, str], extra: str = '') -> None:
        """A transcript with one typed prompt per (local stamp, promptId, text)."""
        lines = []
        for stamp, pid, text in prompts:
            local = datetime.datetime.strptime(stamp, '%Y%m%dT%H%M%S').astimezone()
            utc = (
                local.astimezone(datetime.timezone.utc)
                .isoformat()
                .replace('+00:00', 'Z')
            )
            lines.append(
                json.dumps(
                    {
                        'type': 'user',
                        'timestamp': utc,
                        'promptId': pid,
                        'message': {'content': text},
                    }
                )
            )
            result = {
                'type': 'user',
                'timestamp': utc,
                'promptId': pid,
                'message': {'content': [{'type': 'tool_result'}]},
            }
            lines.append(json.dumps(result))
        self.transcript.write_text('\n'.join(lines) + '\n' + extra, encoding='utf-8')

    def run_cli(
        self, *argv: str, stdin: str = '', turn: bool = True
    ) -> tuple[int, str, str]:
        """Runs desig as the agent does: with the --turn that "desig turn" prints.

        ``turn`` false, or an explicit --turn in ``argv``, passes none of its own.
        """
        if turn and '--turn' not in argv and argv and argv[0] != 'turn':
            code, out, _ = self.call(['turn'])
            if code == 0:
                argv = ('--turn', out.strip(), *argv)
        return self.call(list(argv), stdin)

    def call(self, argv: list[str], stdin: str = '') -> tuple[int, str, str]:
        out, err = io.StringIO(), io.StringIO()
        saved = sys.stdin
        sys.stdin = io.StringIO(stdin)
        try:
            with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
                code = cli.main(['--session', SID[:8], *argv])
        finally:
            sys.stdin = saved
        return code, out.getvalue(), err.getvalue()

    def test_a_failed_call_is_saved_and_says_nothing_was_recorded(self) -> None:
        code, _, err = self.run_cli('list', 'new', turn=False)
        self.assertEqual(code, 2)
        self.assertIn('NOTHING WAS RECORDED', err)
        code, _, err = self.run_cli('apply', stdin='bogus line\n')
        self.assertEqual(code, 2)
        text = (cli.FAILURE_DIR / f'{SID[:8]}.log').read_text()
        self.assertIn("argv: ['--session', '11111111', 'list', 'new']", text)
        self.assertIn('bogus line', text)

    def test_a_failure_is_saved_beside_the_record_first(self) -> None:
        code, _, err = self.run_cli('ack', 'Z9')
        self.assertEqual(code, 3)
        self.assertIn(f'saved in {self.failures}', err)
        self.assertIn("'ack', 'Z9'", self.failures.read_text())
        self.assertIn("'ack', 'Z9'", (cli.FAILURE_DIR / f'{SID}.log').read_text())

    def test_an_unwritable_home_still_logs_beside_the_record(self) -> None:
        cli.FAILURE_DIR = Path(self.tmp.name) / 'blocked' / 'failures'
        (Path(self.tmp.name) / 'blocked').write_text('a file, not a directory')
        code, _, err = self.run_cli('ack', 'Z9')
        self.assertEqual(code, 3)
        self.assertIn(f'saved in {self.failures}', err)
        self.assertNotIn('could not', err)

    def test_an_unwritable_record_directory_falls_back_to_home(self) -> None:
        self.failures.parent.mkdir(parents=True, exist_ok=True)
        self.failures.mkdir()  # a directory where the log should be
        code, _, err = self.run_cli('ack', 'Z9')
        self.assertEqual(code, 3)
        self.assertIn(f'saved in {cli.FAILURE_DIR / f"{SID}.log"}', err)
        self.assertIn(f'could not be saved in {self.failures}', err)

    def test_when_nothing_is_writable_the_error_still_shows(self) -> None:
        self.failures.parent.mkdir(parents=True, exist_ok=True)
        self.failures.mkdir()
        cli.FAILURE_DIR = Path(self.tmp.name) / 'blocked' / 'failures'
        (Path(self.tmp.name) / 'blocked').write_text('a file, not a directory')
        code, _, err = self.run_cli('ack', 'Z9')
        self.assertEqual(code, 3)
        self.assertIn('Z9', err)
        self.assertIn('could not be saved', err)

    def test_a_discard_sessions_failures_stay_under_discard(self) -> None:
        self.rename_log('DISCARD.x')
        self.assertEqual(self.run_cli('ack', 'Z9')[0], 3)
        discard = self.record.parent / 'discard' / self.failures.name
        self.assertTrue(discard.is_file())
        self.assertFalse(self.failures.exists())

    def test_the_turn_comes_from_the_log(self) -> None:
        code, out, _ = self.run_cli('status')
        self.assertEqual(code, 0)
        self.assertIn(f'turn     {T2}', out)

    def test_a_new_prompt_in_the_transcript_becomes_the_next_turn(self) -> None:
        self.write_transcript(
            ('20260101T000000', 'p1', 'hello'),
            ('20260102T000000', 'p2', 'again'),
            ('20260103T010203', 'p3', 'third'),
        )
        code, out, _ = self.run_cli('input')
        self.assertEqual((code, out), (0, '3.20260103T010203\n'))
        self.assertIn(
            '## Input 3.20260103T010203 (test)\nthird\n', self.log.read_text()
        )
        before = self.log.read_text()
        self.assertEqual(self.run_cli('input')[1], '3.20260103T010203\n')
        self.assertEqual(self.log.read_text(), before)

    def test_any_call_records_a_skipped_input_first(self) -> None:
        self.write_transcript(
            ('20260102T000000', 'p2', 'again'), ('20260104T000000', 'p4', 'later')
        )
        self.assertEqual(self.run_cli('note', 'x')[:2], (0, 'A1\n'))
        self.assertIn(
            'A1\tN\tLIVE\t3.20260104T000000\t--\tx\n', self.record.read_text()
        )

    def test_entries_sharing_a_prompt_id_are_one_turn(self) -> None:
        extra = json.dumps(
            {
                'type': 'user',
                'timestamp': '2099-01-01T00:00:05Z',
                'promptId': 'p9',
                'message': {'content': '<bash-stdout>out</bash-stdout>'},
            }
        )
        stamp = inputs_mod.local_stamp('2099-01-01T00:00:00Z')
        self.write_transcript(('20260102T000000', 'p2', 'again'), extra='')
        first = json.dumps(
            {
                'type': 'user',
                'timestamp': '2099-01-01T00:00:00Z',
                'promptId': 'p9',
                'message': {'content': '<bash-input>ls</bash-input>'},
            }
        )
        meta = json.dumps(
            {
                'type': 'user',
                'isMeta': True,
                'timestamp': '2099-02-01T00:00:00Z',
                'promptId': 'pm',
                'message': {'content': 'injected'},
            }
        )
        with self.transcript.open('a') as fh:
            fh.write(first + '\n' + extra + '\n' + meta + '\n')
        self.assertEqual(self.run_cli('turn')[1], f'3.{stamp}\n')
        self.run_cli('input')
        self.assertIn(
            '<bash-input>ls</bash-input>\n<bash-stdout>out</bash-stdout>\n',
            self.log.read_text(),
        )
        self.assertNotIn('injected', self.log.read_text())

    def test_turn_query_writes_nothing(self) -> None:
        self.write_transcript(
            ('20260102T000000', 'p2', 'again'), ('20260103T010203', 'p3', 'third')
        )
        before = self.log.read_text()
        self.assertEqual(self.run_cli('turn')[1], '3.20260103T010203\n')
        self.assertEqual(self.log.read_text(), before)

    def test_an_unreadable_transcript_refuses_unless_turn_is_given(self) -> None:
        self.transcript.unlink()
        code, _, err = self.run_cli('note', 'x')
        self.assertEqual(code, 1)
        self.assertIn('Cannot read the user inputs', err)
        self.assertFalse(self.record.exists())
        self.assertEqual(self.run_cli('--turn', T2, 'note', 'x')[:2], (0, 'A1\n'))

    def test_an_earlier_turn_in_the_log_is_accepted(self) -> None:
        self.assertEqual(self.run_cli('--turn', T1, 'note', 'x')[:2], (0, 'A1\n'))
        self.assertIn(f'A1\tN\tLIVE\t{T1}\t', self.record.read_text())

    def test_a_turn_not_in_the_log_is_refused(self) -> None:
        code, _, err = self.run_cli('--turn', '9.20260109T000000', 'note', 'x')
        self.assertEqual(code, 1)
        self.assertIn('is not a turn in', err)

    def test_a_write_without_turn_is_refused(self) -> None:
        code, _, err = self.run_cli('note', 'x', turn=False)
        self.assertEqual(code, 1)
        self.assertIn('Pass --turn', err)
        self.assertFalse(self.record.exists())

    def test_the_turn_holds_while_input_arrives(self) -> None:
        turn = self.run_cli('turn')[1].strip()
        self.write_transcript(
            ('20260101T000000', 'p1', 'hello'),
            ('20260102T000000', 'p2', 'again'),
            ('20260103T010203', 'p3', 'a ! command while the agent works'),
        )
        self.assertEqual(self.run_cli('--turn', turn, 'note', 'x')[0], 0)
        self.assertIn(f'A1\tN\tLIVE\t{turn}\t', self.record.read_text())
        self.assertIn('3.20260103T010203', self.log.read_text())

    def test_a_transcribed_prompt_gets_the_next_number(self) -> None:
        self.transcript.unlink()
        code, out, _ = self.run_cli('input', '--text', '-', stdin='typed by agent\n')
        self.assertEqual(code, 0)
        self.assertRegex(out, r'^3\.\d{8}T\d{6}\n$')
        self.assertIn('(agent-transcribed)\ntyped by agent', self.log.read_text())
        self.assertEqual(self.run_cli('--turn', out.strip(), 'note', 'x')[0], 0)

    def test_a_missing_log_is_created_from_the_transcript(self) -> None:
        self.log.unlink()
        code, out, _ = self.run_cli('--root', self.tmp.name, 'input')
        self.assertEqual((code, out), (0, '2.20260102T000000\n'))
        made = list((Path(self.tmp.name) / 'docs' / 'user_inputs').glob(f'*__{SID}.md'))
        self.assertEqual(len(made), 1)
        self.assertTrue(
            made[0].read_text().startswith('# {"title": "session 11111111"')
        )

    def test_a_note_creates_the_record_with_its_preamble(self) -> None:
        self.assertEqual(self.run_cli('note', 'hello')[:2], (0, 'A1\n'))
        text = self.record.read_text()
        self.assertTrue(text.startswith(f'# session-id: {SID}\n'))
        self.assertIn(f'A1\tN\tLIVE\t{T2}\t--\thello\n', text)

    def test_apply_is_all_or_nothing(self) -> None:
        code, out, _ = self.run_cli('apply', stdin='note one\nask two\ndecide three\n')
        self.assertEqual(code, 0)
        self.assertEqual(out, 'note -> A1\nask -> B1\ndecide -> C1\n')
        before = self.record.read_text()
        code, _, err = self.run_cli('apply', stdin='note four\nack Z9\n')
        self.assertEqual(code, 3)
        self.assertIn('needs the user', err)
        self.assertEqual(self.record.read_text(), before)

    def test_as_records_a_past_item(self) -> None:
        self.assertEqual(self.run_cli('note', '--as', 'D1', 'aired')[:2], (0, 'D1\n'))
        code, out, _ = self.run_cli('apply', stdin='ask --as C1 asked before\n')
        self.assertEqual((code, out), (0, 'ask -> C1\n'))
        text = self.record.read_text()
        self.assertIn('D1\tN\tLIVE\t--\t--\taired\n', text)
        self.assertIn('C1\tQ\tLIVE\t--\t--\tasked before\n', text)
        self.assertEqual(self.run_cli('apply', stdin='note --as E1\n')[0], 2)
        self.assertEqual(self.run_cli('decide', '--as', 'E1', 'x')[0], 2)

    def test_usage_and_refusal_codes(self) -> None:
        self.assertEqual(self.run_cli('apply', stdin='frobnicate x\n')[0], 2)
        self.run_cli('decide', 'x')
        self.assertEqual(self.run_cli('ack', 'A1')[0], 1)

    def test_discard_sessions_list_no_paths(self) -> None:
        discard = self.log.with_name(f'2026-01-01__DISCARD.x__{SID}.md')
        self.log.rename(discard)
        (inputs_mod.SESSIONS_DIR / SID).write_text(str(discard))
        code, out, err = self.run_cli('paths')
        self.assertEqual((code, out), (0, ''))
        self.assertIn('DISCARD', err)

    def resume_in(self, name: str) -> Path:
        """A git repository the session is then resumed in, with one new prompt."""
        other = Path(self.tmp.name) / name
        other.mkdir()
        subprocess.run(['git', 'init', '-q', str(other)], check=True)
        entry = {
            'type': 'user',
            'timestamp': '2099-01-01T00:00:00Z',
            'promptId': 'p9',
            'cwd': str(other),
            'message': {'content': 'resumed elsewhere'},
        }
        with self.transcript.open('a') as fh:
            fh.write(json.dumps(entry) + '\n')
        return other

    def test_a_resumed_session_copies_its_log_and_record(self) -> None:
        self.assertEqual(self.run_cli('note', 'before')[0], 0)
        old_log, old_record = self.log.read_text(), self.record.read_text()
        other = self.resume_in('other')
        code, _, err = self.run_cli('note', 'after')
        self.assertEqual(code, 0, err)
        new_log = other / 'docs' / 'user_inputs' / self.log.name
        new_record = other / 'docs' / 'designators' / self.record.name
        self.assertIn('resumed elsewhere', new_log.read_text())
        self.assertIn('before', new_record.read_text())
        self.assertIn('after', new_record.read_text())
        self.assertEqual(self.log.read_text(), old_log)
        self.assertEqual(self.record.read_text(), old_record)
        self.assertEqual((inputs_mod.SESSIONS_DIR / SID).read_text(), str(new_log))

    def test_a_different_record_in_the_new_project_is_not_overwritten(self) -> None:
        self.assertEqual(self.run_cli('note', 'before')[0], 0)
        other = self.resume_in('other')
        theirs = other / 'docs' / 'designators' / self.record.name
        theirs.parent.mkdir(parents=True)
        theirs.write_text('different\n')
        self.assertEqual(self.run_cli('note', 'after')[0], 3)
        self.assertEqual(theirs.read_text(), 'different\n')

    def test_another_sessions_log_in_the_new_project_is_refused(self) -> None:
        other = self.resume_in('other')
        theirs = other / 'docs' / 'user_inputs' / self.log.name
        theirs.parent.mkdir(parents=True)
        theirs.write_text('# {"title": "x", "session_id": "someone-else"}\n')
        code, _, err = self.run_cli('input')
        self.assertEqual(code, 3)
        self.assertIn("not this session's log", err)

    def retitle_transcript(self, title: str) -> None:
        """What /rename leaves in the transcript where no prompt hook runs."""
        entry = json.dumps({'type': 'custom-title', 'customTitle': title})
        with self.transcript.open('a') as fh:
            fh.write(entry + '\n')

    def test_a_rename_keeps_the_old_log(self) -> None:
        before = self.log.read_text()
        self.retitle_transcript('renamed')
        self.assertEqual(self.run_cli('input')[0], 0)
        renamed = self.log.with_name(f'2026-01-01__renamed__{SID}.md')
        self.assertEqual(self.log.read_text(), before)
        self.assertTrue(renamed.read_text().startswith('# {"title": "renamed"'))
        self.assertEqual((inputs_mod.SESSIONS_DIR / SID).read_text(), str(renamed))

    def test_a_stale_sessions_file_still_finds_the_renamed_log(self) -> None:
        before = self.log.read_text()
        self.retitle_transcript('renamed')
        self.run_cli('input')
        (inputs_mod.SESSIONS_DIR / SID).write_text(str(self.log))
        later = json.dumps(
            {
                'type': 'user',
                'timestamp': '2099-01-01T00:00:00Z',
                'promptId': 'p9',
                'message': {'content': 'after the rename'},
            }
        )
        with self.transcript.open('a') as fh:
            fh.write(later + '\n')
        self.assertEqual(self.run_cli('input')[0], 0)
        renamed = self.log.with_name(f'2026-01-01__renamed__{SID}.md')
        self.assertIn('after the rename', renamed.read_text())
        self.assertEqual(self.log.read_text(), before)

    def test_two_different_logs_at_one_turn_are_refused(self) -> None:
        other = self.log.with_name(f'2026-01-01__other__{SID}.md')
        other.write_text(self.log.read_text().replace('again', 'changed'))
        code, _, err = self.run_cli('status')
        self.assertEqual(code, 1)
        self.assertIn("Several logs could be this session's", err)

    def rename_log(self, title: str) -> None:
        """What the prompt hook does on /rename: a new log, recorded as current."""
        renamed = self.log.with_name(f'2026-01-01__{title}__{SID}.md')
        renamed.write_text(self.log.read_text())
        (inputs_mod.SESSIONS_DIR / SID).write_text(str(renamed))
        self.log = renamed

    def test_a_discard_session_keeps_its_record_under_discard(self) -> None:
        self.rename_log('DISCARD.x')
        self.assertEqual(self.run_cli('note', 'hello')[0], 0)
        discard = self.record.parent / 'discard' / self.record.name
        self.assertTrue(discard.is_file())
        self.assertFalse(self.record.exists())

    def test_a_rename_that_flips_discard_moves_the_record(self) -> None:
        self.run_cli('note', 'kept')
        self.rename_log('DISCARD.x')
        code, out, err = self.run_cli('report')
        discard = self.record.parent / 'discard' / self.record.name
        self.assertEqual(code, 0)
        self.assertIn('kept', out)
        self.assertIn('moved the record', err)
        self.assertFalse(self.record.exists())
        text = discard.read_text()
        self.assertIn(f'# moved from docs/designators/{SID}.tsv at turn {T2}', text)
        self.assertLess(text.index('# moved from'), text.index(HEADER))
        self.rename_log('plain')
        self.assertEqual(self.run_cli('ack', 'A1')[0], 0)
        self.assertTrue(self.record.is_file())
        self.assertFalse(discard.exists())
        self.assertIn('ACKED', self.record.read_text())

    def test_a_rename_without_a_flip_moves_nothing(self) -> None:
        self.run_cli('note', 'kept')
        self.rename_log('renamed')
        code, _, err = self.run_cli('report')
        self.assertEqual(code, 0)
        self.assertNotIn('moved', err)
        self.assertTrue(self.record.is_file())

    def test_turn_does_not_move_the_record(self) -> None:
        self.run_cli('note', 'kept')
        self.rename_log('DISCARD.x')
        code, _, err = self.run_cli('turn')
        self.assertEqual(code, 0)
        self.assertNotIn('moved', err)
        self.assertTrue(self.record.is_file())

    def test_two_copies_are_never_merged(self) -> None:
        self.run_cli('note', 'kept')
        discard = self.record.parent / 'discard' / self.record.name
        discard.parent.mkdir()
        discard.write_text(self.record.read_text())
        self.rename_log('DISCARD.x')
        self.assertEqual(self.run_cli('report')[0], 1)
        self.assertTrue(self.record.exists())

    def test_a_tracked_record_is_never_moved(self) -> None:
        root = Path(self.tmp.name)
        self.run_cli('note', 'kept')
        subprocess.run(['git', 'init', '-q', str(root)], check=True)
        subprocess.run(['git', '-C', str(root), 'add', str(self.record)], check=True)
        self.rename_log('DISCARD.x')
        self.assertEqual(self.run_cli('report')[0], 3)
        self.assertTrue(self.record.exists())

    def test_cite_reads_git(self) -> None:
        os.chdir(self.saved_cwd)
        with contextlib.redirect_stdout(io.StringIO()) as out:
            code = cli.main(['cite', 'HEAD'])
        self.assertEqual(code, 0)
        self.assertRegex(
            out.getvalue(),
            re.compile(r'^[0-9a-f]{7,} @\d{4}-\d\d-\d\dT[\d:]{8}[+-]\d\d:\d\d\n$'),
        )


if __name__ == '__main__':
    unittest.main()
