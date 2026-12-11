#!/usr/bin/env python3
"""Tests for install.py and the settings check (bin/internal/turnstyle/).

Run with ``python3 bin/tests/test_turnstyle.py``.
"""

from __future__ import annotations

import json
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / 'bin' / 'internal'))

from turnstyle import install as install_module  # noqa: E402
from turnstyle import settings  # noqa: E402
from turnstyle.install import Plan, install, recorded_overlays  # noqa: E402


def write_json(path: Path, obj: object) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj))
    return path


class MergeTest(unittest.TestCase):
    def test_objects_merge_and_scalars_replace(self) -> None:
        merged = settings.merge({'a': 1, 'b': {'c': 2}}, {'b': {'d': 3}, 'a': 9})
        self.assertEqual(merged, {'a': 9, 'b': {'c': 2, 'd': 3}})

    def test_arrays_gain_missing_elements_only(self) -> None:
        merged = settings.merge({'x': [1, {'k': 2}]}, {'x': [{'k': 2}, 3]})
        self.assertEqual(merged, {'x': [1, {'k': 2}, 3]})

    def test_inputs_are_not_mutated(self) -> None:
        base, overlay = {'x': [1]}, {'x': [2]}
        settings.merge(base, overlay)
        self.assertEqual((base, overlay), ({'x': [1]}, {'x': [2]}))


class RunTest(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp)
        self.state = self.tmp / 'state'
        self.base = settings.Layer('base', self.tmp / 'base.json')
        self.user = settings.Layer('user', self.tmp / 'user.json')

    def test_clean_when_live_contains_every_subset(self) -> None:
        write_json(
            self.state / settings.LIVE, {'p': {'allow': ['a', 'b']}, 't': 'dark'}
        )
        write_json(self.base.path, {'p': {'allow': ['a']}})
        write_json(self.user.path, {'t': 'dark'})
        result = settings.run(self.state, self.base, [self.user])
        self.assertTrue(result.clean)
        for name in (settings.CANONICAL, settings.GENERATED, settings.USER_GENERATED):
            self.assertTrue((self.state / name).is_file(), name)

    def test_reports_missing_and_contradicting_values_per_layer(self) -> None:
        write_json(self.state / settings.LIVE, {'p': {'allow': ['a']}, 't': 'light'})
        write_json(self.base.path, {'p': {'allow': ['a', 'z']}})
        write_json(self.user.path, {'t': 'dark', 'n': 1})
        result = settings.run(self.state, self.base, [self.user])
        self.assertFalse(result.clean)
        found = {(d.layer.name, d.path, json.dumps(d.wanted)) for d in result.found}
        self.assertEqual(
            found,
            {
                ('base', ('p', 'allow'), '"z"'),
                ('user', ('t',), '"dark"'),
                ('user', ('n',), '1'),
            },
        )

    def test_never_writes_the_live_file(self) -> None:
        live = write_json(self.state / settings.LIVE, {'b': 1, 'a': 2})
        before = live.read_text()
        write_json(self.base.path, {'c': 3})
        settings.run(self.state, self.base, [])
        self.assertEqual(live.read_text(), before)

    def test_missing_overlay_file_counts_as_empty(self) -> None:
        write_json(self.state / settings.LIVE, {'a': 1})
        self.assertTrue(settings.run(self.state, self.base, [self.user]).clean)

    def test_adopt_live_makes_the_check_clean(self) -> None:
        write_json(self.state / settings.LIVE, {'p': {'allow': ['a']}, 't': 'light'})
        write_json(self.base.path, {'p': {'allow': ['a', 'z']}})
        write_json(self.user.path, {'t': 'dark', 'n': 1})
        for diff in settings.run(self.state, self.base, [self.user]).found:
            settings.adopt_live(diff)
        self.assertTrue(settings.run(self.state, self.base, [self.user]).clean)
        self.assertEqual(json.loads(self.user.path.read_text()), {'t': 'light'})
        self.assertEqual(
            json.loads(self.base.path.read_text()), {'p': {'allow': ['a']}}
        )

    def test_duplicate_keys_are_rejected(self) -> None:
        live = self.state / settings.LIVE
        live.parent.mkdir(parents=True)
        live.write_text('{"a": 1, "a": 2}')
        with self.assertRaises(settings.SettingsError):
            settings.run(self.state, self.base, [])


class InstallTest(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp)
        self.repo = self.tmp / 'repo'
        for rel in (
            'claude/rules/turnstyle.md',
            'claude/rules/a.md',
            'claude/rules/b.md',
        ):
            (self.repo / rel).parent.mkdir(parents=True, exist_ok=True)
            (self.repo / rel).write_text(rel)
        (self.repo / 'claude/hooks').mkdir()
        (self.repo / 'claude/hooks/h.py').write_text('')
        self.overlay = self.tmp / 'overlay'
        (self.overlay / 'rules').mkdir(parents=True)
        (self.overlay / 'rules/b.md').write_text('override')
        (self.overlay / 'rules/c.md').write_text('private')
        self.target = self.tmp / 'home/.claude'
        self.state = self.repo / 'state'
        write_json(self.state / 'settings' / 'claude-settings.json', {})

    def plan(self, **kw: object) -> Plan:
        args = {
            'repo': self.repo,
            'target': self.target,
            'state': self.state,
            'overlays': [self.overlay],
        }
        args.update(kw)
        return Plan(**args)  # type: ignore[arg-type]

    def test_links_base_and_overlay_with_override(self) -> None:
        report = install(self.plan())
        self.assertEqual(report.problems, [])
        rules = self.target / 'rules'
        self.assertEqual((rules / 'a.md').read_text(), 'claude/rules/a.md')
        self.assertEqual((rules / 'b.md').read_text(), 'override')
        self.assertEqual((rules / 'c.md').read_text(), 'private')
        self.assertEqual(
            (self.target / 'hooks/h.py').resolve(), self.repo / 'claude/hooks/h.py'
        )
        self.assertEqual(
            (rules / 'turnstyle.md').resolve(), self.repo / 'claude/rules/turnstyle.md'
        )
        self.assertFalse((self.target / 'CLAUDE.md').exists())
        self.assertEqual(
            (self.target / 'settings.json').resolve(),
            self.state / 'settings' / 'claude-settings.json',
        )
        self.assertEqual(recorded_overlays(self.state), [self.overlay])

    def test_old_global_link_and_imports_are_removed(self) -> None:
        self.target.mkdir(parents=True)
        (self.target / 'CLAUDE.md').symlink_to(self.repo / 'claude/CLAUDE.md')
        (self.target / 'overlay').mkdir()
        (self.target / 'overlay/CLAUDE.md').write_text(
            install_module.OLD_IMPORTS_HEADER + '\n@/x/CLAUDE.md\n'
        )
        report = install(self.plan())
        self.assertEqual(report.problems, [])
        self.assertFalse((self.target / 'CLAUDE.md').is_symlink())
        self.assertFalse((self.target / 'overlay').exists())

    def test_users_own_claude_md_is_left_alone(self) -> None:
        self.target.mkdir(parents=True)
        (self.target / 'CLAUDE.md').write_text('mine')
        install(self.plan())
        self.assertEqual((self.target / 'CLAUDE.md').read_text(), 'mine')

    def test_overlay_claude_md_is_refused(self) -> None:
        (self.overlay / 'CLAUDE.md').write_text('mine')
        report = install(self.plan())
        self.assertEqual(len(report.problems), 1)
        self.assertIn('no longer imported', report.problems[0])
        self.assertFalse((self.target / 'rules').exists())

    def test_second_run_changes_nothing(self) -> None:
        install(self.plan())
        self.assertEqual(install(self.plan()).actions, [])

    def test_directory_link_is_replaced_by_a_directory(self) -> None:
        self.target.mkdir(parents=True)
        (self.target / 'rules').symlink_to(self.tmp)
        install(self.plan())
        self.assertFalse((self.target / 'rules').is_symlink())
        self.assertTrue((self.target / 'rules/a.md').is_symlink())

    def test_stale_owned_link_is_removed_and_foreign_entries_kept(self) -> None:
        install(self.plan())
        (self.overlay / 'rules/c.md').unlink()
        (self.target / 'rules/mine.md').write_text('hand-made')
        install(self.plan())
        self.assertFalse((self.target / 'rules/c.md').is_symlink())
        self.assertEqual((self.target / 'rules/mine.md').read_text(), 'hand-made')

    def test_real_file_in_the_way_is_a_problem_not_overwritten(self) -> None:
        (self.target / 'rules').mkdir(parents=True)
        (self.target / 'rules/a.md').write_text('real')
        report = install(self.plan())
        self.assertTrue(any('a.md' in p for p in report.problems))
        self.assertEqual((self.target / 'rules/a.md').read_text(), 'real')

    def test_settings_are_seeded_only_when_asked(self) -> None:
        (self.state / 'settings' / 'claude-settings.json').unlink()
        self.target.mkdir(parents=True)
        old = write_json(self.tmp / 'old-settings.json', {'t': 1})
        (self.target / 'settings.json').symlink_to(old)
        report = install(self.plan())
        self.assertTrue(any('does not exist' in p for p in report.problems))
        install(self.plan(adopt_settings=True))
        live = self.state / 'settings' / 'claude-settings.json'
        self.assertEqual(json.loads(live.read_text()), {'t': 1})
        self.assertEqual((self.target / 'settings.json').resolve(), live)

    def test_dry_run_changes_nothing(self) -> None:
        report = install(self.plan(dry_run=True))
        self.assertTrue(report.actions)
        self.assertFalse((self.target / 'CLAUDE.md').exists())


if __name__ == '__main__':
    unittest.main()
