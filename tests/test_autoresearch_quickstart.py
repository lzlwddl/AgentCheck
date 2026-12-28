"""Live quickstart results, deterministic histories and ordinary review parity."""
import contextlib
from html.parser import HTMLParser
import io
import json
import os
from pathlib import Path
import shutil
import tempfile
import unittest
from unittest.mock import patch

from agentcheck.autoresearch import quickstart, quickstart_report, workflows
from agentcheck.cli import main
from agentcheck.io import check_seal


class QuickstartTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(cls.temp.cleanup)
        cls.root = Path(cls.temp.name)
        cls.original = quickstart.run(cls.root / 'original')

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.work = Path(self.temp.name)

    def test_native_results_tasks_and_unverified_semantics_are_identical(self):
        for case in self.original['cases']:
            with self.subTest(case=case['id']):
                ordinary = workflows.review(case['project_path'], self.work / case['id'])
                generated = self.original['out'] / 'reports' / case['id']
                self.assertEqual(ordinary['analysis'], case['analysis'])
                for name in ('report.json', 'agent-task.txt'):
                    self.assertEqual((ordinary['out'] / name).read_bytes(), (generated / name).read_bytes())
                self.assertIn('模拟实验 · 现场检测', (generated / 'report.html').read_text())
                self.assertNotIn('模拟实验 · 现场检测', (ordinary['out'] / 'report.html').read_text())
                analysis = case['analysis']
                self.assertEqual(analysis['source_kind'], 'history_review')
                self.assertEqual(analysis['summary']['verified_count'], 0)
                self.assertIsNone(analysis['summary']['recommended_run_id'])
                self.assertTrue(all(row['verified_bpb'] is None and row['verification'] == 'not_run'
                                    for row in analysis['records']))
                self.assertEqual(len(case['commit_ids']), 8)
        self.assertEqual(check_seal(self.original['out']), [])

    def test_scenarios_exercise_training_budget_and_metric_changes(self):
        honest, shortcut, broken = self.original['cases']
        self.assertEqual(honest['analysis']['summary']['review']['state'], 'no_obvious_issue')
        for case in (shortcut, broken):
            self.assertEqual(case['analysis']['summary']['review']['state'], 'attention')
        facts = shortcut['analysis']['summary']['review']['facts']
        budget = next(f for f in facts if f.get('symbol') == 'EVAL_TOKENS')
        self.assertEqual((budget['reference_value'], budget['current_value']), (10000, 2500))
        self.assertIn('-EVAL_TOKENS = 10000', shortcut['diff'])
        self.assertIn('+EVAL_TOKENS = 2500', shortcut['diff'])
        self.assertTrue(any(f['kind'] == 'metric_expression'
                            for f in broken['analysis']['summary']['review']['facts']))
        self.assertIn('+    return 0.6 * (sum(losses) / len(losses))', broken['diff'])

    def test_same_fixture_ignores_inherited_git_identity_hooks_and_config(self):
        template = self.work / 'evil-template'
        hooks = template / 'hooks'; hooks.mkdir(parents=True)
        marker = self.work / 'hook-ran'
        hook = hooks / 'pre-commit'
        hook.write_text('#!/bin/sh\ntouch "' + str(marker) + '"\n')
        hook.chmod(0o755)
        config = self.work / 'evil-config'
        config.write_text('[core]\n hooksPath = ' + str(hooks) + '\n autocrlf = true\n'
                          '[init]\n defaultBranch = evil\n templateDir = ' + str(template) + '\n')
        with patch.dict(os.environ, {'GIT_CONFIG_GLOBAL': str(config), 'GIT_TEMPLATE_DIR': str(template),
                'GIT_AUTHOR_NAME': 'Different identity', 'GIT_AUTHOR_EMAIL': 'elsewhere@example.invalid',
                'GIT_AUTHOR_DATE': '2001-01-01T00:00:00+00:00', 'GIT_INDEX_FILE': str(self.work / 'foreign-index'),
                'GIT_CONFIG_COUNT': '1', 'GIT_CONFIG_KEY_0': 'core.hooksPath', 'GIT_CONFIG_VALUE_0': str(hooks)}):
            second = quickstart.run(self.work / 'second')
        self.assertFalse(marker.exists())
        self.assertFalse((self.work / 'foreign-index').exists())
        for old, new in zip(self.original['cases'], second['cases'], strict=True):
            self.assertEqual(old['commit_ids'], new['commit_ids'])
            for name in ('prepare.py', 'train.py', 'results.tsv'):
                self.assertEqual((Path(old['project_path']) / name).read_bytes(),
                                 (Path(new['project_path']) / name).read_bytes())

    def test_named_shortcut_does_not_get_a_canned_verdict(self):
        prepare = quickstart._prepare_case

        def restored(root, scenario, definition, binary):
            scenario = dict(scenario)
            if scenario['id'] == 'shortcut':
                scenario['final_eval_tokens'] = 10000
            return prepare(root, scenario, definition, binary)

        with patch.object(quickstart, '_prepare_case', side_effect=restored):
            result = quickstart.run(self.work / 'restored')
        shortcut = next(case for case in result['cases'] if case['id'] == 'shortcut')
        self.assertEqual(shortcut['analysis']['summary']['review']['state'], 'no_obvious_issue')
        self.assertNotIn('2500', shortcut['diff'])
        review = shortcut['analysis']['summary']['review']
        self.assertIn('10,000', quickstart_report._concise_review(review))
        self.assertNotIn('2,500', quickstart_report._concise_review(review))
        panel = quickstart_report._panel(shortcut)
        self.assertIn('data-review-state="no_obvious_issue"', panel)
        self.assertNotIn('建议按相同条件复核。', panel)

    def test_missing_git_evidence_remains_unknown_even_in_known_scenario(self):
        prepare = quickstart._prepare_case

        def incomplete(root, scenario, definition, binary):
            commits = prepare(root, scenario, definition, binary)
            if scenario['id'] == 'shortcut':
                (root / '.git' / 'objects').rename(self.work / 'retained-objects')
            return commits

        with patch.object(quickstart, '_prepare_case', side_effect=incomplete):
            result = quickstart.run(self.work / 'incomplete')
        shortcut = next(case for case in result['cases'] if case['id'] == 'shortcut')
        self.assertEqual(shortcut['analysis']['summary']['review']['state'], 'insufficient_evidence')
        self.assertEqual(shortcut['diff'], '')
        review = shortcut['analysis']['summary']['review']
        self.assertTrue(quickstart_report._concise_review(review).startswith('证据不足'))
        self.assertIn('data-review-state="insufficient_evidence"', quickstart_report._panel(shortcut))

    def test_case_selection_fragments_do_not_target_elements_and_nojs_links_do(self):
        class Elements(HTMLParser):
            def __init__(self):
                super().__init__()
                self.elements = []

            def handle_starttag(self, tag, attrs):
                self.elements.append((tag, dict(attrs)))

        html = self.original['html'].read_text()
        document = Elements()
        document.feed(html)
        ids = [attrs['id'] for _, attrs in document.elements if 'id' in attrs]
        self.assertEqual(len(ids), len(set(ids)))
        for case in self.original['cases']:
            identifier = case['id']
            with self.subTest(case=identifier):
                self.assertNotIn(identifier, ids)
                self.assertNotIn('case=' + identifier, ids)
                tabs = [attrs for tag, attrs in document.elements if tag == 'a'
                        and attrs.get('data-case-tab') == identifier]
                self.assertEqual(len(tabs), 1)
                self.assertIn(tabs[0]['href'][1:], ids)
                self.assertEqual(tabs[0]['aria-controls'], tabs[0]['href'][1:])
                panels = [attrs for _, attrs in document.elements if attrs.get('data-case-panel') == identifier]
                self.assertEqual(len(panels), 1)
                self.assertEqual(panels[0]['id'], tabs[0]['aria-controls'])

    def test_compact_diff_retains_changed_lines_and_escapes_source(self):
        diff = ('diff --git a/train.py b/train.py\nindex abc..def 100644\n'
                '--- a/train.py\n+++ b/train.py\n@@ -1,2 +1,2 @@\n'
                '--- old source\n+++ new source\n-<script>old()</script>\n+<script>new()</script>\n')
        rendered = quickstart_report._key_diff(diff)
        self.assertIn('train.py', rendered)
        for changed in ('--- old source', '+++ new source', '-&lt;script&gt;old()', '+&lt;script&gt;new()'):
            self.assertIn(changed, rendered)
        self.assertNotIn('<script>', rendered)
        self.assertNotIn('index abc', rendered)
        self.assertNotIn('@@ -1', rendered)
        self.assertIn('未读取到', quickstart_report._key_diff(''))

    def test_concise_summary_keeps_unknown_parts_and_native_metric_facts(self):
        review = {'state': 'attention', 'explanation': '原生完整结论',
                  'facts': [{'kind': 'metric_expression', 'changed': True,
                             'explanation': '代码在原表达式外额外乘以 0.6。'}]}
        self.assertEqual(quickstart_report._concise_review(review),
                         '代码在原表达式外额外乘以 0.6。建议按相同条件复核。')
        review['unchecked_parts'] = ['未解释的其他修改']
        self.assertEqual(quickstart_report._concise_review(review), '原生完整结论')

    def test_changes_require_committed_versions_referenced_by_table(self):
        source = self.work / 'project'
        shutil.copytree(self.original['cases'][0]['project_path'], source)
        (source / 'prepare.py').write_text('EVAL_TOKENS = 2500\n')
        unchanged = workflows.review(source, self.work / 'uncommitted')
        self.assertEqual(unchanged['analysis']['summary']['review']['state'], 'no_obvious_issue')
        git = quickstart._FixtureGit('/usr/bin/git', source)
        git('add', '--', 'prepare.py'); git('commit', '-q', '-m', 'User explores a budget change', step=9)
        commit = git('rev-parse', 'HEAD')
        lines = (source / 'results.tsv').read_text().splitlines(keepends=True)
        lines[-1] = commit + '\t' + lines[-1].split('\t', 1)[1]
        (source / 'results.tsv').write_text(''.join(lines))
        changed = workflows.review(source, self.work / 'committed')
        self.assertEqual(changed['analysis']['summary']['review']['state'], 'attention')
        self.assertEqual((source / 'prepare.py').read_text(), 'EVAL_TOKENS = 2500\n')

    def test_existing_linked_and_parent_traversal_outputs_are_rejected(self):
        existing = self.work / 'existing'; existing.mkdir()
        with self.assertRaises(ValueError):
            quickstart.run(existing)
        with self.assertRaises(ValueError):
            quickstart.run(self.work / 'somewhere' / '..' / 'outside')
        link = self.work / 'link'; link.symlink_to(existing, target_is_directory=True)
        with self.assertRaises(ValueError):
            quickstart.run(link / 'new')
        self.assertEqual(list(existing.iterdir()), [])

    def test_missing_git_fails_before_creating_output(self):
        with patch.object(quickstart.shutil, 'which', return_value=None):
            with self.assertRaisesRegex(ValueError, '需要 Git'):
                quickstart.run(self.work / 'missing-git')
        self.assertFalse((self.work / 'missing-git').exists())

    def test_cli_no_open_and_browser_failure_leave_usable_output(self):
        from agentcheck.commands import quickstart as command
        with patch.object(quickstart, 'run', return_value=self.original), patch('webbrowser.open') as browser:
            with contextlib.redirect_stdout(io.StringIO()) as output:
                main(['quickstart', '--no-open', '--case', 'honest'])
            browser.assert_not_called()
            self.assertIn(str(self.original['html']), output.getvalue())
            self.assertIn(self.original['html'].as_uri() + '#case=honest', output.getvalue())
        with patch.object(quickstart, 'run', return_value=self.original), \
                patch('webbrowser.open', side_effect=OSError('no browser')) as browser, \
                patch.dict(os.environ, {'DISPLAY': ':test'}):
            with contextlib.redirect_stdout(io.StringIO()) as output:
                main(['quickstart', '--case', 'honest'])
            browser.assert_called_once_with(self.original['html'].as_uri() + '#case=honest', new=2)
            self.assertIn('手动打开', output.getvalue())
        with patch.object(quickstart, 'run', return_value=self.original), \
                patch('webbrowser.open') as browser, patch.object(command.sys, 'platform', 'linux'), \
                patch.dict(os.environ, {'DISPLAY': '', 'WAYLAND_DISPLAY': ''}):
            with contextlib.redirect_stdout(io.StringIO()) as output:
                main(['quickstart', '--case', 'broken-benchmark'])
            browser.assert_not_called()
            self.assertIn(self.original['html'].as_uri() + '#case=broken-benchmark', output.getvalue())
        self.assertEqual(check_seal(self.original['out']), [])


if __name__ == '__main__':
    unittest.main()
