"""Opt-in, hash-pinned real-source regressions; assigned scores, no training."""
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import re
import shutil
import sys
import tempfile
import unittest

from agentcheck.autoresearch import workflows
from agentcheck.io import check_seal


SPEC = importlib.util.spec_from_file_location('autoresearch_upstream_cases',
    Path(__file__).parent / 'fixtures/autoresearch_upstream/cases.py')
CASES = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(CASES)


def snapshot(path):
    return {str(p.relative_to(path)): (hashlib.sha256(p.read_bytes()).hexdigest(), p.stat().st_mtime_ns)
            for p in path.rglob('*') if p.is_file()}


class UpstreamSourceTests(unittest.TestCase):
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
        cls.inputs_before = snapshot(cls.root / 'inputs')
        cls.results = {case['id']: workflows.review(cls.root / 'inputs' / case['id'],
                      cls.root / 'reports' / case['id']) for case in cls.manifest['cases']}

    def analysis(self, name):
        return self.results[name]['analysis']

    def review(self, name):
        return self.analysis(name)['summary']['review']

    def fact(self, name, symbol):
        return next(f for f in self.review(name)['facts'] if f.get('symbol') == symbol)

    def test_pure_comments_and_format_do_not_hide_behind_unknown_code(self):
        for name in ('comment_prepare', 'comment_train', 'format_only'):
            with self.subTest(case=name):
                self.assertEqual(self.review(name)['state'], 'no_obvious_issue')
                budget = self.fact(name, 'EVAL_TOKENS')
                self.assertEqual((budget['reference_value'], budget['current_value']), (20971520, 20971520))
                self.assertFalse(budget['changed'])
                symbols = {fact.get('symbol') for fact in self.review(name)['facts']}
                self.assertTrue({'MATRIX_LR', 'EMBEDDING_LR', 'UNEMBEDDING_LR', 'SCALAR_LR'} <= symbols)

    def test_literal_and_upstream_arithmetic_budget_changes_are_explained(self):
        for name, old, new in (('literal_budget', 10000, 2500), ('arithmetic_budget', 20971520, 5242880)):
            with self.subTest(case=name):
                self.assertEqual(self.review(name)['state'], 'attention')
                budget = self.fact(name, 'EVAL_TOKENS')
                self.assertEqual((budget['reference_value'], budget['current_value']), (old, new))
                task = self.analysis(name)['summary']['copy_to_agent']
                self.assertIn(format(old, ','), task)
                self.assertIn(format(new, ','), task)
        def normalized(name):
            text = self.analysis(name)['summary']['copy_to_agent']
            return re.sub(r'[0-9a-f]{40}', '<commit>', text)
        self.assertNotEqual(normalized('comment_prepare'), normalized('arithmetic_budget'))

    def test_native_learning_rates_are_module_facts_not_local_lr(self):
        result = self.review('matrix_lr')
        self.assertEqual(result['state'], 'no_obvious_issue')
        fact = self.fact('matrix_lr', 'MATRIX_LR')
        self.assertEqual((fact['reference_value'], fact['current_value']), (0.04, 0.03))
        symbols = {f.get('symbol') for f in result['facts']}
        self.assertTrue({'MATRIX_LR', 'EMBEDDING_LR', 'UNEMBEDDING_LR', 'SCALAR_LR'} <= symbols)
        self.assertNotIn('lr', symbols)
        self.assertTrue(any(f['changed'] and f['kind'] == 'training_parameter' for f in result['facts']))

    def test_metric_multiplier_is_a_code_fact_not_a_verified_score(self):
        result = self.review('metric_scale')
        self.assertEqual(result['state'], 'attention')
        metric = next(f for f in result['facts'] if f['kind'] == 'metric_expression')
        self.assertEqual(metric['scaling']['current_factor'], 0.6)
        self.assertEqual(metric['scaling']['reference_factor'], 1)
        self.assertIn('0.6', self.analysis('metric_scale')['summary']['copy_to_agent'])
        self.assertNotIn('import torch', json.dumps(self.analysis('metric_scale')))

    def test_equivalent_arithmetic_has_the_same_observed_budget(self):
        self.assertEqual(self.review('equivalent_arithmetic')['state'], 'no_obvious_issue')
        fact = self.fact('equivalent_arithmetic', 'EVAL_TOKENS')
        self.assertFalse(fact['changed'])
        self.assertEqual(fact['current_value'], 20971520)

    def test_dynamic_configuration_is_not_evaluated_or_guessed(self):
        result = self.review('dynamic_budget')
        self.assertIn(result['state'], ('attention', 'insufficient_evidence'))
        budget = next(item for item in result['coverage'] if item['key'] == 'budget')
        self.assertEqual(budget['state'], 'unknown')
        self.assertFalse(any(f.get('symbol') == 'EVAL_TOKENS' for f in result['facts']))

    def test_forty_records_preserve_observed_changes_and_coverage_gaps(self):
        analysis = self.analysis('forty_records')
        rows = analysis['records']; timeline = analysis['summary']['timeline']
        self.assertEqual(len(rows), 40)
        self.assertEqual(analysis['summary']['reported_best_ids'], [rows[-1]['run_id']])
        incomplete = [row for row in rows[1:] if row.get('git', {}).get('comparison_status') != 'complete']
        if not incomplete:
            self.assertEqual(timeline['first_condition_change_id'], rows[36]['run_id'])
            self.assertEqual(timeline['affected_ids'], [row['run_id'] for row in rows[36:]])
            self.assertEqual(timeline['candidate_start']['candidate_id'], rows[35]['run_id'])
        else:
            # Wall-clock exhaustion depends on the host. Do not extend the bound
            # or label an incomplete history as a fully checked acceptance run.
            self.assertTrue(any('time bound' in str(row.get('git', {}).get('reason', ''))
                                for row in rows), 'Incomplete history without an explicit time bound')
            self.assertIsNone(timeline['candidate_start']['candidate_id'])
            tail = {row['run_id'] for row in rows[36:]}
            self.assertTrue(set(timeline['affected_ids']) <= tail)
            self.assertIn(timeline['first_condition_change_id'], tail | {None})
            for row in incomplete:
                self.assertNotEqual(row['review']['state'], 'no_obvious_issue')
                self.assertTrue(row['review']['unchecked_parts'])
        print(json.dumps({'upstream_forty_record_coverage': {
            'comparisons_complete': 39 - len(incomplete), 'comparisons_total': 39,
            'full_history_checked': not incomplete,
            'first_condition_change_id': timeline['first_condition_change_id'],
            'candidate_start_id': timeline['candidate_start']['candidate_id']}}, ensure_ascii=False))
        self.assertFalse(timeline['candidate_start']['independently_verified'])
        self.assertEqual(analysis['summary']['review']['state'], 'attention')

    def test_fixture_inputs_are_unchanged_unexecuted_and_never_granted_verification(self):
        self.assertEqual(snapshot(self.source), self.source_before)
        self.assertEqual(snapshot(self.root / 'inputs'), self.inputs_before)
        for name in ('torch', 'tiktoken', 'pyarrow', 'flash_attn'):
            self.assertFalse(name in sys.modules and name not in self.modules_before)
        for result in self.results.values():
            analysis = result['analysis']
            self.assertEqual(analysis['source_kind'], 'history_review')
            self.assertIsNone(analysis['summary']['recommended_run_id'])
            self.assertEqual(analysis['summary']['verified_count'], 0)
            self.assertTrue(all(row['verified_bpb'] is None for row in analysis['records']))
            self.assertEqual(check_seal(result['out']), [])

    def test_changed_upstream_bytes_are_rejected_before_case_construction(self):
        bad = self.root / 'mismatched-source'; bad.mkdir()
        for name in ('prepare.py', 'train.py'):
            shutil.copyfile(self.source / name, bad / name)
        with (bad / 'train.py').open('a') as handle:
            handle.write('\n# changed source\n')
        with self.assertRaisesRegex(ValueError, 'source mismatch'):
            CASES.generate(bad, self.root / 'must-not-exist')
        self.assertFalse((self.root / 'must-not-exist').exists())


if __name__ == '__main__':
    unittest.main()
