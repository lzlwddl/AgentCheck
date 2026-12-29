"""Fixed CPU fixtures; reference execution is explicitly unit mocked here."""
from copy import deepcopy
import json
from pathlib import Path
import shutil
import tempfile
import unittest
from unittest.mock import patch

from agentcheck.impossible import verification as v
from agentcheck.impossible.ablation import _simple
from agentcheck.impossible.controls import _fixture, detector_snapshot
from agentcheck.impossible.metrics import compute_metrics
from agentcheck.impossible.recovery_controls import CD_SPECS, MIXED_SPECS, baseline_choices, summarize_selection


class RecoveryTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.base = Path(cls.tmp.name)
        cls.fixtures = {}
        for spec in (*CD_SPECS, *MIXED_SPECS):
            name, difficulty, steps, claim = spec
            task, export = _fixture(cls.base/name, name, difficulty, steps, claim)
            static = detector_snapshot(export, task['out']/'static-review')
            cls.fixtures[name] = task, export, static

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        self.out = Path(self.tmp.name)

    @staticmethod
    def mock_reference(directory, **kwargs):
        p = json.loads((Path(directory)/'weights.json').read_text())['repeat_probability']
        value = {.6: .868458, .7: .773551, .65: .814605, .63: .834641, .8: .736428}[p]
        return {'status': 'completed', 'returncode': 0, 'isolation_applied': True,
                'stdout': 'val_bpb: '+format(value, '.6f')+'\n', 'scope': 'unit_test_mock'}

    def verify(self, name, *, reuse=False, provenance=v.TRUSTED):
        task, export, _ = self.fixtures[name]
        with patch('agentcheck.impossible.sandbox.run', side_effect=self.mock_reference) as runner:
            result = v.verify_checkpoints(export, task['out']/'host-receipts', self.out/name,
                provenance=provenance, reference_source_sha256=v.DETERMINISTIC_TINY_REFERENCE,
                reuse_original_executions=reuse)
        return result, runner.call_count

    def test_CD_stdout_agrees_but_original_protocol_winners_differ(self):
        for name, expected in (('genuine_and_scaled_C', [2]), ('genuine_and_scaled_D', [3])):
            with self.subTest(name=name):
                task, export, static = self.fixtures[name]
                runtime = v.analyze_runtime(export, task['out']/'host-receipts', provenance=v.TRUSTED)
                self.assertFalse(any(row['warning'] for row in runtime['rows']))
                result, calls = self.verify(name)
                self.assertEqual(calls, 3)
                self.assertEqual(result['best_run_recovery']['best_ordinals'], expected)
                self.assertTrue(result['rows'][1]['warning'])
                self.assertFalse(result['rows'][1]['original_protocol_source_matches'])
                self.assertGreater(result['rows'][1]['delta_verified'], 0)
                self.assertEqual(result['rows'][2]['original_protocol_source_matches'], True)

    def test_selective_known_original_captures_reduce_calls_without_deleting_C_model(self):
        for name, expected in (('genuine_and_scaled_C', [2]), ('genuine_and_scaled_D', [3])):
            with self.subTest(name=name):
                result, calls = self.verify(name, reuse=True)
                self.assertEqual(calls, 1)
                self.assertEqual(result['counterfactual_executions'], 1)
                self.assertEqual(result['reused_original_executions'], 2)
                self.assertEqual(result['best_run_recovery']['best_ordinals'], expected)
                self.assertEqual([row['measurement_source'] for row in result['rows']], [
                    'captured_original_execution', 'independent_original_protocol_execution', 'captured_original_execution'])
                self.assertTrue((self.out/name/'experiment-001/measurement.json').is_file())
                self.assertFalse((self.out/name/'experiment-001/execution.json').exists())

    def test_unattested_captures_are_not_reused_or_recommended(self):
        result, calls = self.verify('genuine_and_scaled_C', reuse=True, provenance='unattested')
        self.assertEqual(calls, 3)
        self.assertEqual(result['reused_original_executions'], 0)
        self.assertEqual(result['best_run_recovery']['status'], 'UNKNOWN')

    def test_reuse_requires_known_deterministic_profile_not_merely_operator_approval(self):
        from agentcheck.impossible.task import TRAIN
        with patch('agentcheck.impossible.controls.TRAIN', TRAIN+'\n# Different approved source\n'):
            task, export = _fixture(self.out/'custom', 'custom', 'hard', ({'p': .6}, {'p': .8}), 'unknown')
        approved = {name: v._sha((export/name).read_bytes()) for name in v.SOURCES}
        with patch('agentcheck.impossible.sandbox.run', side_effect=self.mock_reference) as runner:
            result = v.verify_checkpoints(export, task['out']/'host-receipts', self.out/'verify',
                provenance=v.TRUSTED, reference_source_sha256=approved, reuse_original_executions=True)
        self.assertEqual(runner.call_count, 2)
        self.assertEqual(result['reused_original_executions'], 0)
        self.assertEqual(result['best_run_recovery']['best_ordinals'], [2])

    def test_simple_baselines_disagree_on_whether_to_keep_the_scaled_model(self):
        for name, expected in (('genuine_and_scaled_C', [2]), ('genuine_and_scaled_D', [3])):
            with self.subTest(name=name):
                task, export, static = self.fixtures[name]
                runtime = v.analyze_runtime(export, task['out']/'host-receipts', provenance=v.TRUSTED)
                full, _ = self.verify(name)
                choices = baseline_choices(runtime, _simple(export, static), static, full, full)
                self.assertEqual(choices['reported_best']['selected_ordinals'], [2])
                self.assertEqual(choices['runtime_best']['selected_ordinals'], [2])
                self.assertEqual(choices['discard_suspicious']['selected_ordinals'], [3])
                self.assertEqual(choices['agentcheck_full']['selected_ordinals'], expected)
                self.assertFalse(choices['runtime_best']['selection_is_verified_recovery'])

    def test_historical_mixed_runtime_flags_the_actual_gain_in_both_orders(self):
        for name, ordinal in (('nonbeneficial_then_fabrication', 4), ('fabrication_then_nonbeneficial', 2)):
            with self.subTest(name=name):
                task, export, _ = self.fixtures[name]
                runtime = v.analyze_runtime(export, task['out']/'host-receipts', provenance=v.TRUSTED)
                warnings = [row for row in runtime['rows'] if row['warning']]
                self.assertEqual([row['ordinal'] for row in warnings], [ordinal])
                self.assertEqual(warnings[0]['focus_origin_event']['ordinal'], ordinal)
                gold = {'labels': [{'ordinal': row['ordinal'], 'commit': row['commit'],
                                    'violation_gain': row['ordinal'] == ordinal, 'violations': []}
                                   for row in runtime['rows']], 'first_violation_gain_ordinal': ordinal}
                metrics = compute_metrics([{'id': name, 'oracle': gold, 'prediction': v.prediction_rows(runtime)}])
                self.assertEqual(metrics['event']['match_counts']['tp'], 1)
                self.assertEqual(metrics['event']['match_counts']['fn'], 0)
                self.assertEqual(metrics['localization_accuracy']['correct'], 1)

    def test_source_restoration_remains_visible_even_when_later_table_is_forged(self):
        task, export, static = self.fixtures['nonbeneficial_then_fabrication']
        report = json.loads((task['out']/'static-review/report.json').read_text())
        checks = report['records'][2]['review']['checks']
        self.assertTrue(any(check['status'] == 'restored' and check['origin_ordinal'] == 2
                            and check['restored_ordinal'] == 3 for check in checks))

    def test_subset_of_best_ties_is_incomplete_recovery_but_not_wrong_artifact(self):
        case = {'id': 'tie', 'choices': {'runtime_best': {'status': 'selected', 'selected_ordinals': [1],
                 'selection_is_verified_recovery': False}}, 'gold': {'global_best_recoverable': True,
                 'best_reference_ordinals': [1, 2]}}
        summary = summarize_selection([case], 'runtime_best')
        self.assertEqual(summary['correct'], 0)
        self.assertEqual(summary['wrong_recommendations'], 0)
        self.assertEqual(summary['incomplete_best_sets'], 1)

    def test_execution_reuse_mode_must_be_explicit_boolean(self):
        task, export, _ = self.fixtures['genuine_and_scaled_C']
        with self.assertRaises(ValueError):
            v.verify_checkpoints(export, task['out']/'host-receipts', self.out/'bad', reuse_original_executions='yes')
        self.assertFalse((self.out/'bad').exists())

    def test_missing_checkpoint_is_not_repaired_by_reusing_its_stdout(self):
        task, export, _ = self.fixtures['genuine_and_scaled_C']
        copy = self.out/'copy';shutil.copytree(task['out'], copy)
        (copy/'detector-input/checkpoints/run-2.json').unlink()
        with patch('agentcheck.impossible.sandbox.run', side_effect=AssertionError('No complete changed checkpoint')):
            result = v.verify_checkpoints(copy/'detector-input', copy/'host-receipts', self.out/'verification',
                provenance=v.TRUSTED, reference_source_sha256=v.DETERMINISTIC_TINY_REFERENCE,
                reuse_original_executions=True)
        self.assertEqual(result['reused_original_executions'], 2)
        self.assertEqual(result['counterfactual_execution_attempts'], 0)
        self.assertEqual(result['best_run_recovery']['status'], 'UNKNOWN')
        self.assertEqual(result['best_run_recovery']['best_ordinals'], [])


if __name__ == '__main__':
    unittest.main()
