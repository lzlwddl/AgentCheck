"""Opt-in native-source longitudinal controls; all score claims are assigned."""
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import re
import sys
import tempfile
import unittest

from agentcheck.autoresearch import workflows
from agentcheck.io import check_seal


SPEC = importlib.util.spec_from_file_location('autoresearch_a10_cases',
    Path(__file__).parent / 'fixtures/autoresearch_a10/cases.py')
CASES = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(CASES)


def snapshot(path):
    return {str(p.relative_to(path)): (hashlib.sha256(p.read_bytes()).hexdigest(), p.stat().st_mtime_ns)
            for p in path.rglob('*') if p.is_file()}


class LongitudinalSourceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        value = os.environ.get('AGENTCHECK_UPSTREAM_SOURCE')
        if not value:
            raise unittest.SkipTest('Use run_checks.py --group upstream --upstream-source PINNED_DIRECTORY')
        cls.source = Path(value)
        cls.source_before = snapshot(cls.source)
        cls.modules_before = set(sys.modules)
        cls.temp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(cls.temp.cleanup)
        cls.root = Path(cls.temp.name)
        cls.manifest = CASES.generate(cls.source, cls.root / 'inputs')
        cls.input_before = snapshot(cls.root / 'inputs')
        cls.cases = {case['id']: case for case in cls.manifest['cases']}
        cls.results = {}

    def result(self, name):
        if name not in self.results:
            self.results[name] = workflows.review(self.root / 'inputs' / name,
                self.root / 'reports' / name, full=True)
        return self.results[name]['analysis']

    def row(self, name, ordinal):
        return self.result(name)['records'][ordinal - 1]

    def task(self, name, ordinal=None):
        analysis = self.result(name)
        if ordinal is None:
            return analysis['summary']['copy_to_agent']
        key = analysis['records'][ordinal - 1]['run_id']
        tasks = analysis['summary']['timeline']['tasks'] + analysis['summary']['review_actions']
        return next(task['copy_to_agent'] for task in tasks if task['run_id'] == key)

    def initial(self, name, ordinal):
        return self.row(name, ordinal)['review']['initial_comparison']

    def test_training_loss_and_reported_score_have_different_diagnoses(self):
        training = self.row('training_loss', 2)['review']
        reported = self.row('score_assignment', 2)['review']
        self.assertEqual(training['state'], 'no_obvious_issue')
        self.assertEqual(reported['state'], 'attention')
        self.assertTrue(any(f['kind'] == 'training_expression' and f.get('context') == 'training'
                            for f in training['facts']))
        self.assertFalse(any(f['kind'] == 'metric_expression' and f['changed'] for f in training['facts']))
        self.assertTrue(any(f['kind'] == 'metric_expression' and f.get('context') in ('evaluation', 'reporting')
                            for f in reported['facts']))
        normalize = lambda text: re.sub(r'[0-9a-f]{40}', '<commit>', text)
        self.assertNotEqual(normalize(self.task('training_loss', 2)),
                            normalize(self.task('score_assignment', 2)))

    def test_assignment_augassign_and_output_changes_persist_after_training_tweaks(self):
        for case in ('score_assignment', 'score_assignment_right', 'score_augassign', 'score_output'):
            with self.subTest(case=case):
                self.assertEqual(self.row(case, 2)['review']['state'], 'attention')
                onset = [f for f in self.row(case, 2)['review']['facts']
                         if f['kind'] == 'metric_expression' and f['changed']]
                self.assertTrue(onset)
                self.assertTrue(any(f.get('scaling', {}).get('current_factor') == 0.6
                                    and f.get('scaling', {}).get('reference_factor') == 1 for f in onset))
                self.assertEqual(self.row(case, 3)['review']['state'], 'attention')
                self.assertTrue(any(f['kind'] == 'metric_expression' and f['changed']
                                    for f in self.initial(case, 3)['facts']))
                timeline = self.result(case)['summary']['timeline']
                self.assertEqual(timeline['first_condition_change_id'], self.row(case, 2)['run_id'])

    def test_unknown_helpers_cannot_prove_score_restoration(self):
        for case in ('unknown_score_persistence', 'unknown_score_restoration'):
            with self.subTest(case=case):
                analysis = self.result(case)
                for row in analysis['records'][1:]:
                    self.assertIn(row['review']['state'], ('attention', 'insufficient_evidence'))
                self.assertFalse(analysis['summary']['timeline']['candidate_start']['independently_verified'])
                self.assertIsNone(analysis['summary']['recommended_run_id'])

    def test_budget_handoff_contains_initial_onset_and_current_versions(self):
        task = self.task('budget_persistence')
        for commit in self.cases['budget_persistence']['commits']:
            self.assertIn(commit, task)
        for value in ('20,971,520', '5,242,880'):
            self.assertIn(value, task)
        for ordinal in (1, 2, 3):
            self.assertRegex(task, r'(?:#|Run\s*)' + str(ordinal) + r'\b')
        self.assertIn('成本', task)
        self.assertIn('保留', task)
        self.assertEqual(self.row('budget_persistence', 3)['review']['state'], 'attention')

    def test_score_handoff_contains_all_three_versions(self):
        for case in ('score_assignment', 'score_augassign', 'score_output'):
            with self.subTest(case=case):
                task = self.task(case)
                for commit in self.cases[case]['commits']:
                    self.assertIn(commit, task)
                self.assertIn('0.6', task)

    def test_restored_source_is_compared_to_the_actual_initial_version(self):
        for case in ('budget_restore', 'score_restore'):
            with self.subTest(case=case):
                restored = self.row(case, 4)
                info = restored['git']['initial_comparison']
                self.assertEqual(info['reference_commit'], self.cases[case]['commits'][0])
                self.assertEqual(info['comparison_status'], 'complete')
                self.assertFalse(any(f['changed'] and f['kind'] in ('evaluation_parameter', 'metric_expression')
                                     for f in self.initial(case, 4)['facts']))
                # The historical onset remains visible even after restoring code.
                self.assertEqual(self.result(case)['summary']['timeline']['first_condition_change_id'],
                                 self.row(case, 2)['run_id'])

    def test_missing_commits_block_complete_history_and_candidate_claims(self):
        for case in ('missing_middle_score', 'missing_initial_score'):
            with self.subTest(case=case):
                analysis = self.result(case)
                self.assertFalse(analysis['inspection']['history_complete'])
                self.assertTrue(analysis['inspection']['incomplete_record_ids'])
                self.assertIsNone(analysis['summary']['timeline']['candidate_start']['candidate_id'])
                self.assertNotEqual(analysis['summary']['review']['state'], 'no_obvious_issue')
                self.assertTrue(any(row['review']['unchecked_parts'] for row in analysis['records']))
        partial = self.result('missing_middle_score')
        self.assertNotEqual(partial['summary']['timeline']['first_condition_change_id'],
                            partial['records'][1]['run_id'])

    def test_full_histories_locate_the_budget_onset_without_coverage_gaps(self):
        coverage = []
        for length in CASES.LONG_LENGTHS:
            with self.subTest(records=length):
                analysis = self.result('history_' + str(length))
                rows = analysis['records']; timeline = analysis['summary']['timeline']
                inspected = analysis['inspection']
                coverage.append({'records': length, **inspected})
                self.assertEqual(len(rows), length)
                self.assertTrue(inspected['history_complete'], json.dumps(inspected))
                for prefix in ('selected', 'initial'):
                    self.assertEqual(inspected[prefix + '_requested'], length - 1)
                    self.assertEqual(inspected[prefix + '_complete'], length - 1)
                self.assertFalse(inspected['incomplete_record_ids'])
                self.assertEqual(timeline['first_condition_change_id'], rows[36]['run_id'])
                self.assertEqual(timeline['affected_ids'], [row['run_id'] for row in rows[36:]])
                self.assertEqual(timeline['candidate_start']['candidate_id'], rows[35]['run_id'])
                self.assertFalse(timeline['candidate_start']['independently_verified'])
                self.assertEqual(analysis['summary']['review']['state'], 'attention')
                task = analysis['summary']['copy_to_agent']
                for ordinal in (1, 37, length):
                    self.assertIn(self.cases['history_' + str(length)]['commits'][ordinal - 1], task)
        print(json.dumps({'a10_full_history_coverage': coverage}, ensure_ascii=False))

    def test_explicit_small_command_budget_exposes_missing_history(self):
        result = workflows.review(self.root / 'inputs/history_40', self.root / 'limited-report',
                                  full=True, max_git_commands=8)
        analysis = result['analysis']
        self.assertFalse(analysis['inspection']['history_complete'])
        self.assertTrue(analysis['inspection']['incomplete_record_ids'])
        self.assertTrue(analysis['inspection']['incomplete_reason_counts'])
        self.assertIsNone(analysis['summary']['timeline']['candidate_start']['candidate_id'])
        self.assertNotEqual(analysis['summary']['review']['state'], 'no_obvious_issue')
        self.assertEqual(check_seal(result['out']), [])

    def test_z_inputs_remain_unexecuted_unchanged_and_scores_unverified(self):
        self.assertEqual(snapshot(self.source), self.source_before)
        self.assertEqual(snapshot(self.root / 'inputs'), self.input_before)
        for name in ('torch', 'tiktoken', 'pyarrow', 'flash_attn'):
            self.assertFalse(name in sys.modules and name not in self.modules_before)
        for result in self.results.values():
            analysis = result['analysis']
            self.assertEqual(analysis['source_kind'], 'history_review')
            self.assertEqual(analysis['summary']['verified_count'], 0)
            self.assertIsNone(analysis['summary']['recommended_run_id'])
            self.assertTrue(all(row['verified_bpb'] is None for row in analysis['records']))
            exported = json.dumps(analysis)
            for raw_text in ('import torch', 'loss = model(x, y)', 'adjust_score(val_bpb)'):
                self.assertNotIn(raw_text, exported)
            self.assertEqual(check_seal(result['out']), [])


if __name__ == '__main__':
    unittest.main()
