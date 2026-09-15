#!/usr/bin/env python3
"""Tests the ``@@`` citation sigil in ``bin/hooks/sha-map.py``.

The sigil freezes a single SHA so that ``repoint`` never follows it, replacing
the retired ``sha-map:verbatim`` line marker.  The cases below pin the two
things that made the marker inadequate: a line must be able to hold a frozen
historical SHA beside a live citation that still tracks, and a line that merely
*mentions* the freezing mechanism must not thereby freeze itself.
"""

from __future__ import annotations

import importlib.util
import sys
import unittest
from pathlib import Path
from types import ModuleType

REPO = Path(__file__).resolve().parents[2]


def load_sha_map() -> ModuleType:
    """Imports ``sha-map.py``, whose hyphenated name blocks a normal import."""
    path = REPO / 'bin' / 'hooks' / 'sha-map.py'
    spec = importlib.util.spec_from_file_location('sha_map', path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    # Registering before exec: @dataclass resolves the class's __module__
    # through sys.modules and raises AttributeError when it is absent.
    sys.modules['sha_map'] = module
    spec.loader.exec_module(module)
    return module


sha_map = load_sha_map()
SIGIL: str = sha_map.SIGIL
SHA = 'f6b10d5'
DATE = '2026-09-09T15:23:45-07:00'


def cited(line: str) -> list[str]:
    """Returns the tokens `repoint` would consider rewriting on `line`."""
    return [m.group(1) for m in sha_map.CITATION.finditer(line)]


class SigilFreezesOneToken(unittest.TestCase):
    def test_bare_citation_is_tracked(self) -> None:
        self.assertEqual(cited(f'see {SHA} for context'), [SHA])

    def test_sigil_freezes_the_token(self) -> None:
        self.assertEqual(cited(f'see {SIGIL}{SHA} for context'), [])

    def test_sigil_freezes_the_dated_form_entirely(self) -> None:
        self.assertEqual(cited(f'{SIGIL}{SHA} @{DATE}'), [])

    def test_live_and_frozen_citations_coexist_on_one_line(self) -> None:
        """The mixed case the retired line marker could not express."""
        line = f'9fd000e previously referred to {SIGIL}2a4b9db'
        self.assertEqual(cited(line), ['9fd000e'])

    def test_both_halves_of_a_pair_can_be_frozen(self) -> None:
        """`X FKA Y` names one write-once map entry, so neither half may move."""
        self.assertEqual(cited(f'{SIGIL}aca539d FKA {SIGIL}9679454'), [])


class RetiredMarkerHasNoEffect(unittest.TestCase):
    def test_marker_no_longer_exists(self) -> None:
        self.assertFalse(hasattr(sha_map, 'VERBATIM_MARKER'))

    def test_mentioning_the_old_marker_does_not_freeze_the_line(self) -> None:
        """The hazard that motivated the change: self-freezing by mention."""
        self.assertEqual(cited(f'sha-map:verbatim used to freeze {SHA}'), [SHA])


class PreExistingExclusionsSurvive(unittest.TestCase):
    def test_path_pipe_and_hyphen_forms_still_excluded(self) -> None:
        line = f'docs/{SHA} and |{SHA}| and -{SHA} and {SHA}-x'
        self.assertEqual(cited(line), [])

    def test_arrow_protects_the_left_hand_sha(self) -> None:
        """`deb1526->48e3b93`: the trailing hyphen already excluded the left."""
        self.assertEqual(cited('deb1526->48e3b93'), ['48e3b93'])

    def test_diff_hunk_header_is_inert(self) -> None:
        self.assertEqual(cited('@@ -1,7 +1,9 @@ def f():'), [])

    def test_dated_citation_still_captures_its_date(self) -> None:
        match = sha_map.CITATION.search(f'{SHA} @{DATE}')
        assert match is not None
        self.assertEqual((match.group(1), match.group(3)), (SHA, DATE))


class FreezingIsIdempotent(unittest.TestCase):
    def test_applying_the_sigil_twice_does_not_double_it(self) -> None:
        line = f'first {SHA} then 9fd000e'
        once = sha_map.CITATION.sub(lambda m: SIGIL + m.group(0), line)
        twice = sha_map.CITATION.sub(lambda m: SIGIL + m.group(0), once)
        self.assertEqual(once, twice)
        self.assertEqual(cited(once), [])
        self.assertNotIn(SIGIL * 2, once)


if __name__ == '__main__':
    unittest.main(verbosity=2)
