#!/usr/bin/env python3
"""Tests for rc/claude-hooks/check_rule_files.py, the prompt hook.

``python3 bin/tests/test_check_rule_files.py``.
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

HOOK = (
    Path(__file__).resolve().parents[2] / 'rc' / 'claude-hooks' / 'check_rule_files.py'
)


def run_hook(home: Path, session_id: str, **env: str) -> str:
    """The hook's standard output for one prompt, with HOME at ``home``."""
    result = subprocess.run(
        [sys.executable, str(HOOK)],
        input=json.dumps({'session_id': session_id, 'prompt': 'hello'}),
        capture_output=True,
        text=True,
        check=True,
        env={**os.environ, 'HOME': str(home), **env},
    )
    return result.stdout


class CheckRuleFiles(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.home = Path(self.tmp.name)

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def test_a_session_marked_broken_is_refused(self) -> None:
        marker = self.home / '.claude' / 'rule-link-check' / 'sid'
        marker.parent.mkdir(parents=True)
        marker.write_text('broken\n')
        out = json.loads(run_hook(self.home, 'sid'))
        self.assertEqual(out['decision'], 'block')
        self.assertIn('started without the global rule files', out['reason'])

    def test_missing_rule_links_are_refused(self) -> None:
        out = json.loads(run_hook(self.home, 'sid'))
        self.assertEqual(out['decision'], 'block')
        self.assertIn('not installed correctly', out['reason'])

    def test_the_skip_variable_lets_prompts_through(self) -> None:
        out = run_hook(self.home, 'sid', CLAUDE_SKIP_RULE_LINK_CHECK='1')
        self.assertEqual(out, '')

    def test_it_never_writes_a_log_or_a_turn_id(self) -> None:
        out = run_hook(self.home, 'sid', CLAUDE_SKIP_RULE_LINK_CHECK='1')
        self.assertNotIn('System Info: Turn', out)
        self.assertFalse((self.home / '.claude' / 'sessions').exists())


if __name__ == '__main__':
    unittest.main()
