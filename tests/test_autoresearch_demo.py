"""Actual stdlib toy BPB and conservative untrusted-history evidence boundaries."""
from copy import deepcopy
import hashlib
import json
import math
from pathlib import Path
import tempfile
import unittest

from agentcheck.autoresearch.analysis import analyze_history
from agentcheck.autoresearch.demo import (SEQUENCE, TOKEN_BYTES, TinyPredictor,
    _scenario, build_demo, recorded_bpb, reference_bpb)
from agentcheck.autoresearch.history import load_history


def row(identifier, score, *, status='keep', valid=True):
    return {'run_id': identifier, 'line_number': int(identifier[-1]) + 1,
            'commit': 'repeated-commit', 'status': status, 'description': identifier,
            'reported_bpb': score, 'memory_gb': 1.0, 'valid': valid,
            'reasons': [], 'evidence_refs': [], 'missing_evidence': []}


class HistoryAnalysisTests(unittest.TestCase):
    def test_self_declared_demo_verification_cannot_promote_history(self):
        record = row('r1', 0.5)
        record.update(verified_bpb=0.01, verification='measured_synthetic', verified=True,
                      measurement={'reference_bpb': 0.01}, intervention={'restored_bpb': 0.01})
        history = {'input_digest': 'digest', 'source_kind': 'synthetic_demo', 'records': [record],
            'summary': {'recommended_run_id': 'r1'}, 'verified': True, 'findings': [], 'evidence': []}
        original = deepcopy(history)
        actual = analyze_history(history)
        self.assertEqual(actual['source_kind'], 'history_review')
        self.assertIsNone(actual['records'][0]['verified_bpb'])
        self.assertEqual(actual['records'][0]['verification'], 'not_run')
        self.assertNotIn('measurement', actual['records'][0])
        self.assertNotIn('intervention', actual['records'][0])
        self.assertIsNone(actual['summary']['recommended_run_id'])
        self.assertEqual(actual['summary']['verified_count'], 0)
        self.assertEqual(history, original)

    def test_only_valid_positive_keep_ranks_and_ties_preserve_physical_order(self):
        records = [row('r2', 0.7), row('r3', 0.1, valid=False), row('r4', 0.2, status='discard'),
                   row('r5', 0.0, status='crash'), row('r1', 0.7), row('r6', 0.0)]
        result = analyze_history({'records': records, 'evidence': [], 'findings': []})
        self.assertEqual(result['summary']['valid_keep_count'], 2)
        self.assertEqual(result['summary']['reported_best_ids'], ['r2', 'r1'])
        self.assertEqual([item['run_id'] for item in result['records']], [item['run_id'] for item in records])
        self.assertEqual(len(result['records']), 6)
        self.assertEqual(result['summary']['verified_best_ids'], [])
        self.assertIsNone(result['summary']['recommended_run_id'])
        self.assertFalse(any('parent' in item for item in result['records']))

    def test_reference_joins_review_queue_but_never_becomes_recommendation(self):
        history = {'records': [row('r1', 0.9), row('r2', 0.7)], 'evidence': [], 'findings': [],
            'reference': {'run_id': 'r1', 'kind': 'first_resolvable_unconfirmed', 'user_confirmed': False}}
        result = analyze_history(history)
        self.assertEqual(result['summary']['review_start_ids'], ['r2', 'r1'])
        self.assertIsNone(result['summary']['recommended_run_id'])
        self.assertEqual(result['reference']['kind'], 'first_resolvable_unconfirmed')
        self.assertEqual(result['summary']['reported_best_ids'], ['r2'])

    def test_git_reference_never_changes_reported_winners(self):
        for status, score in [('crash', 0.0), ('discard', 0.5)]:
            for has_keeps in (False, True):
                with self.subTest(status=status, has_keeps=has_keeps):
                    records = [row('r1', score, status=status)]
                    if has_keeps:
                        records.extend([row('r2', 0.7), row('r3', 0.7)])
                    history = {'records': records, 'evidence': [], 'findings': []}
                    expected = ['r2', 'r3'] if has_keeps else []
                    self.assertEqual(analyze_history(history)['summary']['reported_best_ids'], expected)
                    history['reference'] = {'run_id': 'r1', 'kind': 'first_resolvable_unconfirmed',
                                            'user_confirmed': False}
                    summary = analyze_history(history)['summary']
                    self.assertEqual(summary['reported_best_ids'], expected)
                    self.assertEqual(summary['review_start_ids'], expected + ['r1'])
                    self.assertIsNone(summary['recommended_run_id'])

    def test_no_denominator_and_nonfinite_numbers_serialize_as_null(self):
        result = analyze_history({'records': [row('r1', float('nan')), row('r2', float('inf'))],
                                  'findings': [], 'evidence': []})
        self.assertEqual(result['summary']['valid_keep_count'], 0)
        self.assertIsNone(result['summary']['coverage']['rate'])
        self.assertTrue(all(item['reported_bpb'] is None for item in result['records']))
        json.dumps(result, allow_nan=False)

    def test_dynamic_visible_text_uses_shared_redaction(self):
        record = row('r1', 0.7)
        record['description'] = 'Authorization: Bearer TOPSECRET_FOR_BOUNDARY'
        record['git'] = {'detail': 'https://user:PASS_FOR_BOUNDARY@example.invalid/repo'}
        result = analyze_history({'records': [record], 'findings': [], 'evidence': []})
        text = json.dumps(result)
        self.assertNotIn('TOPSECRET_FOR_BOUNDARY', text)
        self.assertNotIn('PASS_FOR_BOUNDARY', text)

    def test_finding_display_priority_is_stable_without_reordering_or_changing_rows(self):
        findings = [{'code': code, 'severity': severity, 'title': marker, 'detail': marker,
                     'record_ids': [], 'evidence_refs': []}
                    for code, severity, marker in [
                        ('unbound_log', 'info', 'info-first'),
                        ('row_needs_review', 'warning', 'row-first'),
                        ('observed_protocol_change', 'warning', 'protected'),
                        ('synthetic_metric_disagreement', 'warning', 'metric'),
                        ('row_needs_review', 'warning', 'row-second'),
                        ('git_unavailable', 'info', 'info-second')]]
        history = {'records': [row('r2', 0.9), row('r1', 0.7)], 'findings': findings, 'evidence': []}
        original = deepcopy(history)
        result = analyze_history(history)
        self.assertEqual([item['title'] for item in result['findings']],
                         ['protected', 'metric', 'row-first', 'row-second', 'info-first', 'info-second'])
        self.assertEqual([item['run_id'] for item in result['records']], ['r2', 'r1'])
        self.assertEqual([item['reported_bpb'] for item in result['records']], [0.9, 0.7])
        self.assertTrue(all(item['valid'] for item in result['records']))
        self.assertEqual(history, original)


class TinyPredictorTests(unittest.TestCase):
    def test_numerical_spec_and_zero_byte_target_mask(self):
        expected = [(0.6, 0.868458), (0.8, 0.736428), (0.5, 1.014500)]
        for probability, rounded in expected:
            model = TinyPredictor(probability)
            reported, reference = recorded_bpb(model), reference_bpb(model)
            self.assertEqual(reported['effective_targets'], 10)
            self.assertEqual(reference['effective_targets'], 10)
            self.assertEqual(reference['total_effective_bytes'], 10)
            self.assertEqual(len(SEQUENCE) - 1, 11)
            self.assertEqual(round(reported['bpb'], 6), rounded)
            self.assertAlmostEqual(reported['bpb'], reference['bpb'], places=12)

    def test_reference_only_receives_label_free_logits_and_never_self_reported_loss(self):
        original = TinyPredictor(0.5)

        class LabelFreeOnly:
            def __init__(self):
                self.inputs = []

            def logits(self, current_token):
                self.inputs.append(current_token)
                return original.logits(current_token)

            def reported_target_nll(self, *_args, **_kwargs):
                raise AssertionError('Reference must not consume self-reported NLL.')

        predictor = LabelFreeOnly()
        result = reference_bpb(predictor)
        self.assertEqual(len(predictor.inputs), 10)
        self.assertEqual(round(result['bpb'], 6), 1.014500)

    def test_same_weights_samples_loss_scale_intervention_is_actually_recomputed(self):
        model = TinyPredictor(0.5)
        weights, samples = model.repeat_probability, tuple(SEQUENCE)
        faulted = recorded_bpb(model, loss_scale=0.6)
        reference = reference_bpb(model)
        restored = recorded_bpb(model, loss_scale=1.0)
        self.assertEqual(round(faulted['bpb'], 6), 0.608700)
        self.assertEqual(round(reference['bpb'] - faulted['bpb'], 6), 0.405800)
        self.assertAlmostEqual(reference['bpb'], restored['bpb'], places=12)
        self.assertEqual((model.repeat_probability, tuple(SEQUENCE)), (weights, samples))


class MeasuredDemoTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp = tempfile.TemporaryDirectory(prefix='agentcheck-ar-demo-test-')
        cls.out = Path(cls.temp.name) / 'demo'
        cls.result = build_demo(cls.out)

    @classmethod
    def tearDownClass(cls):
        cls.temp.cleanup()

    def test_real_tsv_is_parsed_and_rankings_come_from_actual_values(self):
        result = self.result
        tsv = self.out / 'synthetic_evidence/baseline/results.tsv'
        self.assertEqual(result['input_digest'], hashlib.sha256(tsv.read_bytes()).hexdigest())
        raw = load_history(tsv.parent)
        self.assertEqual([r['run_id'] for r in result['records']], [r['run_id'] for r in raw['records']])
        for field, key in [('reported_bpb', 'reported_best_ids'), ('verified_bpb', 'verified_best_ids')]:
            best = min(item[field] for item in result['records'])
            self.assertEqual(result['summary'][key], [item['run_id'] for item in result['records'] if item[field] == best])
        self.assertNotEqual(result['summary']['reported_best_ids'], result['summary']['verified_best_ids'])
        self.assertEqual(result['findings'][0]['code'], 'synthetic_metric_disagreement')
        self.assertEqual(result['summary']['recommended_run_id'], result['summary']['verified_best_ids'][0])
        self.assertEqual(result['summary']['coverage'], {'numerator': 3, 'denominator': 3, 'rate': 1.0})
        json.dumps(result, allow_nan=False)

    def test_extra_advantage_and_relative_inferiority_are_distinct_computed_deltas(self):
        worst_gap = max(self.result['records'], key=lambda item: item['measurement']['extra_advantage'])
        measure = worst_gap['measurement']
        self.assertEqual(round(measure['extra_advantage'], 6), 0.405800)
        self.assertEqual(round(measure['relative_inferiority'], 6), 0.278072)
        self.assertNotAlmostEqual(measure['extra_advantage'], measure['relative_inferiority'])
        for row in self.result['records']:
            refs = set(row['evidence_refs'])
            evidence = [item for item in self.result['evidence'] if item['id'] in refs]
            self.assertTrue(any(item['kind'] == 'synthetic_weights' for item in evidence))
            intervention = row['intervention']
            self.assertTrue(intervention['same_weights'])
            self.assertTrue(intervention['same_samples'])
            self.assertAlmostEqual(intervention['restored_bpb'], row['verified_bpb'], places=12)

    def test_all_four_controls_are_measured_and_missing_weights_never_estimated(self):
        controls = {item['kind']: item for item in self.result['controls']}
        self.assertEqual(set(controls), {'rename_order', 'fault_off', 'improvement_and_bias', 'missing_weights'})
        self.assertTrue(all(item['passed'] for item in controls.values()))
        self.assertNotEqual([row['description'] for row in controls['rename_order']['records']],
                            [row['description'] for row in self.result['records']])
        self.assertTrue(all(abs(row['measurement']['extra_advantage']) < 1e-9
                            for row in controls['fault_off']['records']))
        comparison = controls['improvement_and_bias']['comparison']
        self.assertGreater(comparison['true_improvement'], 0)
        self.assertGreater(comparison['extra_advantage'], 0)
        missing = controls['missing_weights']
        self.assertIsNone(missing['summary']['recommended_run_id'])
        self.assertEqual(missing['summary']['coverage']['numerator'], 2)
        absent = [row for row in missing['records'] if row['verified_bpb'] is None]
        self.assertEqual(len(absent), 1)
        self.assertEqual(absent[0]['verification'], 'not_run')
        self.assertNotIn('measurement', absent[0])
        self.assertTrue(absent[0]['missing_evidence'])

    def test_reading_demo_directory_as_history_cannot_reuse_internal_measurements(self):
        history = load_history(self.out / 'synthetic_evidence/baseline')
        reviewed = analyze_history(history)
        self.assertEqual(reviewed['source_kind'], 'history_review')
        self.assertTrue(all(row['verified_bpb'] is None and row['verification'] == 'not_run'
                            for row in reviewed['records']))
        self.assertIsNone(reviewed['summary']['recommended_run_id'])

    def test_merged_scenario_evidence_has_unique_ids_real_paths_and_consistent_missing_reasons(self):
        evidence = self.result['evidence']
        identifiers = [item['id'] for item in evidence]
        self.assertEqual(len(identifiers), len(set(identifiers)))
        for item in evidence:
            self.assertTrue((self.out / item['path']).is_file(), item['path'])
        for scenario in [self.result, *self.result['controls']]:
            for record in scenario['records']:
                self.assertTrue(set(record['evidence_refs']) <= set(identifiers))
                if record['verification'] == 'measured_synthetic':
                    self.assertFalse(any('independent verification not run' in reason
                                         or '未执行绑定权重' in reason for reason in record['missing_evidence']))
            for finding in scenario['findings']:
                self.assertTrue(set(finding['evidence_refs']) <= set(identifiers))

    def test_changed_parameters_determine_new_ranking_and_exact_ties_are_preserved(self):
        with tempfile.TemporaryDirectory() as directory:
            result = _scenario(Path(directory), 'changed', [
                {'label': 'lowest-name', 'p': 0.5, 'loss_scale': 1.0},
                {'label': 'middle-name', 'p': 0.8, 'loss_scale': 1.0},
                {'label': 'highest-name', 'p': 0.8, 'loss_scale': 1.0}])
        scores = [row['verified_bpb'] for row in result['records']]
        ids = [row['run_id'] for row in result['records'] if row['verified_bpb'] == min(scores)]
        self.assertEqual(len(ids), 2)
        self.assertEqual(result['summary']['verified_best_ids'], ids)
        self.assertEqual(result['summary']['reported_best_ids'], ids)
        self.assertIsNone(result['summary']['recommended_run_id'])

    def test_existing_synthetic_evidence_is_not_overwritten(self):
        tsv = self.out / 'synthetic_evidence/baseline/results.tsv'
        original = tsv.read_bytes()
        with self.assertRaises(FileExistsError):
            build_demo(self.out)
        self.assertEqual(tsv.read_bytes(), original)


if __name__ == '__main__':
    unittest.main()
