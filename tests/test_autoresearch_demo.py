"""Actual stdlib toy BPB and conservative untrusted-history evidence boundaries."""
from copy import deepcopy
import hashlib
import json
import math
from pathlib import Path
import tempfile
import unittest

from agentcheck.autoresearch.analysis import analyze_history, chart_role, is_candidate
from agentcheck.autoresearch.demo import (SEQUENCE, TOKEN_BYTES, TinyPredictor,
    _scenario, build_demo, recorded_bpb, reference_bpb)
from agentcheck.autoresearch.history import load_history


def row(identifier, score, *, status='keep', valid=True):
    return {'run_id': identifier, 'line_number': int(identifier[-1]) + 1,
            'commit': 'repeated-commit', 'status': status, 'description': identifier,
            'reported_bpb': score, 'memory_gb': 1.0, 'valid': valid,
            'reasons': [], 'evidence_refs': [], 'missing_evidence': []}


class PR12EvidenceTests(unittest.TestCase):
    def review(self, info, extra=()):
        winner = row('r2', .7)
        winner['git'] = info
        return analyze_history({'records': [row('r1', 1.), winner, *extra],
            'reference': {'run_id': 'r1', 'line_number': 2}, 'findings': [], 'evidence': []})

    def test_zero_supported_files_is_not_negative_evaluation_evidence(self):
        result = self.review({'status': 'resolved', 'comparison_status': 'complete',
            'changes': [], 'file_coverage': 'none', 'reference_paths_found': [], 'current_paths_found': []})
        self.assertIn('未找到支持的评测文件', result['summary']['next_action'])
        self.assertNotIn('未见已识别', result['summary']['next_action'])
        self.assertEqual(result['summary']['review_actions'][0]['kind'], 'no_supported_files')

    def test_unchanged_train_only_names_the_limited_file_scope(self):
        result = self.review({'status': 'resolved', 'comparison_status': 'complete', 'changes': [],
            'file_coverage': 'available', 'reference_paths_found': ['train.py'], 'current_paths_found': ['train.py']})
        text = result['summary']['next_action']
        self.assertIn('train.py', text)
        self.assertIn('其他评测入口', text)
        self.assertNotIn('1/8', text)

    def test_known_locations_and_unchecked_file_are_simultaneously_primary(self):
        change = {'path': 'prepare.py', 'category': 'protected_prepare_change',
            'line_locations': [{'current_lines': [1, 1], 'reference_lines': [1, 1],
                                'category': 'protected_prepare_change', 'reason': '评测准备相关改动'}]}
        result = self.review({'status': 'resolved', 'comparison_status': 'partial',
            'changes': [change], 'file_coverage': 'available',
            'comparison_issues': [{'path': 'train.py', 'code': 'blob_line_bound',
                                  'reason': 'Blob exceeds the 2000 line bound.'}]})
        text = result['summary']['next_action']
        self.assertIn('prepare.py 第 1 行', text)
        self.assertIn('train.py', text)
        self.assertIn('上限', text)
        action = result['summary']['review_actions'][0]
        self.assertEqual(action['observed_facts'][0]['path'], 'prepare.py')
        self.assertEqual(action['unchecked_parts'][0]['path'], 'train.py')
        self.assertEqual(result['summary']['unreviewed_best_ids'], ['r2'])

    def test_indirect_change_requires_manual_inspection(self):
        result = self.review({'status': 'resolved', 'comparison_status': 'complete',
            'file_coverage': 'available', 'changes': [{'path': 'train.py',
                'category': 'ordinary_training_code_change',
                'line_locations': [{'current_lines': [1, 1], 'reference_lines': [1, 1],
                                    'category': 'ordinary_training_code_change'}]}]})
        text = result['summary']['next_action']
        self.assertIn('train.py', text)
        self.assertIn('未直接命中评测关键词', text)
        self.assertNotIn('未见已识别', text)

    def test_tied_known_change_and_missing_comparison_are_both_named(self):
        missing = row('r3', .7)
        missing['git'] = {'status': 'unavailable', 'comparison_status': 'not_run',
                          'comparison_reason_code': 'git_unavailable'}
        result = self.review({'status': 'resolved', 'comparison_status': 'complete',
            'file_coverage': 'available', 'changes': [{'path': 'prepare.py',
                'category': 'protected_prepare_change',
                'line_locations': [{'current_lines': [9, 9], 'reference_lines': [9, 9]}]}]}, [missing])
        self.assertIn('prepare.py 第 9 行', result['summary']['next_action'])
        self.assertIn('记录 #3', result['summary']['next_action'])
        self.assertIn('尚未完成', result['summary']['next_action'])
        self.assertEqual([a['run_id'] for a in result['summary']['review_actions']], ['r2', 'r3'])

    def test_local_commands_only_use_resolved_object_ids_and_supported_paths(self):
        info = {'status': 'resolved', 'comparison_status': 'complete', 'file_coverage': 'available',
            'resolved_commit': 'b' * 40, 'reference_commit': 'a' * 40,
            'changes': [{'path': 'train.py', 'category': 'metric_related_change', 'line_locations': []},
                        {'path': 'x;echo unsafe', 'category': 'metric_related_change', 'line_locations': []}]}
        commands = self.review(info)['summary']['review_actions'][0]['inspection_commands']
        self.assertEqual(len(commands), 1)
        self.assertIn('a' * 40, commands[0]['command'])
        self.assertTrue(commands[0]['command'].endswith('-- train.py'))
        info['resolved_commit'] = 'HEAD;echo unsafe'
        self.assertEqual(self.review(info)['summary']['review_actions'][0]['inspection_commands'], [])

    def test_each_unchecked_file_keeps_its_own_reason(self):
        result = self.review({'status': 'resolved', 'comparison_status': 'partial', 'changes': [],
            'file_coverage': 'available', 'comparison_reason_code': 'blob_line_bound',
            'comparison_reason': 'First file exceeds line bound.', 'comparison_issues': [
                {'path': 'train.py', 'code': 'blob_line_bound', 'reason': 'Too many lines.'},
                {'path': 'metrics.py', 'code': 'blob_binary', 'reason': 'Binary blob.'}]})
        parts = result['summary']['review_actions'][0]['unchecked_parts']
        self.assertIn('上限', parts[0]['explanation'])
        self.assertIn('二进制', parts[1]['explanation'])
        self.assertNotIn('上限', parts[1]['explanation'])

    def test_tied_missing_first_keeps_later_known_location_visible(self):
        known = row('r3', .7)
        known['git'] = {'status': 'resolved', 'comparison_status': 'complete',
            'file_coverage': 'available', 'changes': [{'path': 'train.py', 'category': 'metric_related_change',
                'line_locations': [{'current_lines': [5, 5], 'reference_lines': [5, 5]}]}]}
        result = self.review({'status': 'unavailable', 'comparison_status': 'not_run'}, [known])
        self.assertIn('train.py 第 5 行', result['summary']['next_action'])
        self.assertIn('尚未完成', result['summary']['next_action'])
        self.assertEqual([a['run_id'] for a in result['summary']['review_actions']], ['r2', 'r3'])

    def test_demo_has_no_optional_git_warnings_but_reimport_is_unverified(self):
        with tempfile.TemporaryDirectory() as temp:
            result = build_demo(temp)
            self.assertEqual([item['code'] for item in result['findings']], ['synthetic_metric_disagreement'])
            self.assertTrue(all(not item['missing_evidence_details'] for item in result['records']))
            external = analyze_history(load_history(Path(temp) / 'synthetic_evidence' / 'baseline'))
        self.assertTrue(all(item['verification'] == 'not_run' for item in external['records']))
        self.assertTrue(any(item['code'] == 'git_unavailable' for item in external['findings']))
        self.assertIsNone(external['summary']['recommended_run_id'])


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


class HistoryGuidanceTests(unittest.TestCase):
    def review(self, records, reference_id='r1'):
        history = {'records': records, 'findings': [], 'evidence': []}
        if reference_id is not None:
            history['reference'] = {'run_id': reference_id, 'line_number': 2,
                                    'kind': 'first_resolvable_unconfirmed', 'user_confirmed': False}
        original = deepcopy(history)
        result = analyze_history(history)
        self.assertEqual(history, original)
        self.assertIsNone(result['summary']['recommended_run_id'])
        self.assertTrue(all(item['verified_bpb'] is None for item in result['records']))
        return result

    def test_no_valid_candidate_is_not_replaced_by_crash_reference(self):
        result = self.review([row('r1', 0, status='crash'), row('r2', 0.3, status='discard')])
        summary = result['summary']
        self.assertEqual(summary['reported_best_ids'], [])
        self.assertEqual(summary['review_candidate_ids'], [])
        self.assertIsNone(summary['comparison_reference_id'])
        self.assertEqual(summary['review_actions'][0]['kind'], 'no_candidates')
        self.assertIn('没有有效 keep', summary['next_action'])

    def test_missing_git_action_names_real_row_and_score_without_recommendation(self):
        winner = row('r2', 0.73)
        winner.update(commit='abc123456789', line_number=101)
        result = self.review([row('r1', 1.0), winner], reference_id=None)
        action = result['summary']['review_actions'][0]
        self.assertEqual(action['run_id'], 'r2')
        self.assertIsNone(action['reference_id'])
        self.assertIn('第 101 行（abc1234，0.730000 BPB）', action['text'])
        self.assertIn('先找回', action['text'])
        self.assertEqual(result['summary']['unreviewed_best_ids'], ['r2'])

    def test_resolved_but_budget_incomplete_is_not_reported_as_compared(self):
        winner = row('r2', 0.73)
        winner['git'] = {'status': 'resolved', 'comparison_status': 'partial',
                         'comparison_reason_code': 'git_command_budget',
                         'comparison_reason': 'Git command bound reached.', 'changes': []}
        result = self.review([row('r1', 1.0), winner])
        summary = result['summary']
        self.assertIn('资源预算不足', summary['next_action'])
        # PR1.3 keeps technical identity in structured/advanced details while
        # the primary action names the material to recover in plain language.
        self.assertEqual(summary['review_actions'][0]['reference_id'], 'r1')
        self.assertIn('评测材料', summary['next_action'])
        self.assertNotIn('关注文件已比对', summary['next_action'])
        self.assertEqual(summary['review_actions'][0]['kind'], 'comparison_incomplete')
        self.assertEqual(result['records'][1]['git']['status'], 'resolved')

    def test_observed_change_uses_evidence_line_and_unconfirmed_reference(self):
        winner = row('r2', 0.73)
        winner['evidence_refs'] = ['git-line-3']
        winner['git'] = {'status': 'resolved', 'comparison_status': 'complete', 'changes': [{
            'path': 'prepare.py', 'category': 'protected_prepare_change',
            'line_locations': [{'current_lines': [7, 8], 'reference_lines': [5, 6]}]}]}
        result = self.review([row('r1', 1.0), winner])
        action = result['summary']['review_actions'][0]
        self.assertEqual(action['kind'], 'observed_change')
        self.assertIn('prepare.py 第 7–8 行', action['text'])
        self.assertIn('记录 #1 的代码参照', action['text'])
        self.assertEqual(action['evidence_refs'], ['git-line-3'])
        self.assertEqual(action['locations'], [{'path': 'prepare.py', 'current_lines': [7, 8], 'reference_lines': [5, 6]}])
        self.assertEqual(result['summary']['unreviewed_best_ids'], [])

    def test_tied_scores_keep_physical_order_and_name_unfinished_inspection(self):
        complete = row('r2', 0.7)
        complete['git'] = {'status': 'resolved', 'comparison_status': 'complete',
                           'file_coverage': 'available', 'changes': []}
        incomplete = row('r3', 0.7)
        incomplete['git'] = {'status': 'not_checked', 'comparison_status': 'not_run',
                            'comparison_reason_code': 'git_ref_bound'}
        result = self.review([row('r1', 1.0), complete, incomplete])
        summary = result['summary']
        self.assertEqual(summary['reported_best_ids'], ['r2', 'r3'])
        self.assertEqual(summary['review_candidate_ids'], ['r2', 'r3'])
        self.assertEqual(summary['review_start_ids'], ['r2', 'r3', 'r1'])
        self.assertEqual([item['run_id'] for item in summary['review_actions']], ['r2', 'r3'])
        self.assertIn('2 条并列记录最优', summary['next_action'])
        self.assertIn('记录 #3', summary['next_action'])
        self.assertEqual([item['run_id'] for item in result['records']], ['r1', 'r2', 'r3'])

    def test_compared_without_observed_change_still_requires_execution_evidence(self):
        winner = row('r2', 0.73)
        winner['git'] = {'status': 'resolved', 'comparison_status': 'complete', 'file_coverage': 'available', 'changes': [{
            'path': 'train.py', 'category': 'ordinary_training_code_change', 'line_locations': []}]}
        result = self.review([row('r1', 1.0), winner])
        summary = result['summary']
        self.assertEqual(summary['review_actions'][0]['kind'], 'observed_change')
        self.assertIn('实际运行版本', summary['next_action'])
        self.assertIn('实际执行与成绩未验证', summary['review']['scope_note'])
        self.assertEqual(summary['verified_count'], 0)
        winner['git']['changes'] = []
        result = self.review([winner], reference_id='r2')
        self.assertEqual(result['summary']['review_actions'][0]['kind'], 'no_distinct_reference')
        self.assertIsNone(result['summary']['comparison_reference_id'])
        self.assertEqual(result['summary']['review']['state'],'insufficient_evidence')

    def test_analysis_assigns_chart_roles_using_same_candidate_rule(self):
        rows = [row('r1', 1.0), row('r2', 0.73), row('r3', 0), row('r4', .002, status='unknown'),
                row('r5', .12, status='discard'), row('r6', .11, valid=False)]
        for item in rows:
            item['chart_role'] = 'candidate'
        result = self.review(rows, reference_id=None)
        self.assertEqual([item['chart_role'] for item in result['records']],
                         ['candidate', 'candidate', 'excluded', 'excluded', 'discard', 'excluded'])
        self.assertEqual([item['run_id'] for item in result['records'] if is_candidate(item)], ['r1', 'r2'])
        self.assertEqual([chart_role(item) for item in result['records']],
                         [item['chart_role'] for item in result['records']])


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
