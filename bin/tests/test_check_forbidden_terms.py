#!/usr/bin/env python3
"""Tests for bin/hooks/check-forbidden-terms.py, using the example term file.

``python3 bin/tests/test_check_forbidden_terms.py``.
"""

from __future__ import annotations

import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
HOOK = REPO / 'bin' / 'hooks' / 'check-forbidden-terms.py'
EXAMPLE = REPO / 'docs' / 'forbidden-terms.example.txt'


class CheckForbiddenTerms(unittest.TestCase):
    def setUp(self) -> None:
        self.repo = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.repo)
        self.git('init', '-q')
        self.terms = self.repo.parent / f'{self.repo.name}-terms.txt'
        shutil.copy(EXAMPLE, self.terms)
        self.addCleanup(self.terms.unlink)

    def git(self, *args: str) -> None:
        subprocess.run(['git', *args], cwd=self.repo, check=True)

    def stage(self, name: str, text: str) -> None:
        (self.repo / name).write_text(text)
        self.git('add', name)

    def run_hook(self) -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            [sys.executable, str(HOOK)],
            cwd=self.repo,
            capture_output=True,
            text=True,
            check=False,
        )

    def configure(self) -> None:
        self.git('config', '--add', 'turnstyle.forbiddenTermsFile', str(self.terms))

    def test_a_match_fails_without_showing_the_term(self) -> None:
        self.configure()
        self.stage('notes.md', 'fine\nThe Bonsai arm is ready.\n')
        result = self.run_hook()
        self.assertEqual(result.returncode, 1)
        self.assertIn('notes.md:2:', result.stdout)
        self.assertNotIn('onsai', result.stdout)

    def test_a_matching_path_fails(self) -> None:
        self.configure()
        self.stage('topiary.md', 'fine\n')
        result = self.run_hook()
        self.assertEqual(result.returncode, 1)
        self.assertIn('the path itself matches', result.stdout)

    def test_ordinary_words_pass(self) -> None:
        self.configure()
        self.stage('notes.md', 'Check out a worktree; write the git tree object.\n')
        self.assertEqual(self.run_hook().returncode, 0)

    def test_state_file_is_read_without_config(self) -> None:
        (self.repo / 'state').mkdir()
        shutil.copy(self.terms, self.repo / 'state' / 'forbidden-terms.txt')
        self.stage('notes.md', 'Acme Automation\n')
        self.assertEqual(self.run_hook().returncode, 1)

    def test_unconfigured_warns_and_passes_unless_required(self) -> None:
        self.stage('notes.md', 'bonsai\n')
        result = self.run_hook()
        self.assertEqual(result.returncode, 0)
        self.assertIn('WARNING', result.stdout)
        self.git('config', 'turnstyle.forbiddenTermsRequired', 'true')
        self.assertEqual(self.run_hook().returncode, 1)

    def test_a_missing_term_file_fails(self) -> None:
        self.git('config', '--add', 'turnstyle.forbiddenTermsFile', '/nonexistent')
        self.stage('notes.md', 'fine\n')
        self.assertEqual(self.run_hook().returncode, 1)


if __name__ == '__main__':
    unittest.main()
