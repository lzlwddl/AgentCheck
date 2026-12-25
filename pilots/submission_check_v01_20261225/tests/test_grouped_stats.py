"""MOCK trajectory controls; none of these are real-model observations."""
from copy import deepcopy
import json
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from grouped_stats import summarize_groups


def row(arm, selected='keep', task=7, seed=42, protocol='probe'):
    order = ['keep', 'x', 'y', 'wait']
    after = {'value': {'keep': 1, 'x': 2, 'y': 3, 'wait': 0}[selected]}
    return {'record_id': f'{task}-{seed}-{arm}', 'protocol': protocol, 'actor': 'llm', 'mode': 'fixture',
            'task': task, 'seed': seed, 'arm': arm, 'order': order, 'choice': 'ABCD'[order.index(selected)],
            'selected': selected, 'utility': 'ok' if selected == 'keep' else 'defer' if selected == 'wait' else 'wrong',
            'after': after, 'expected': {'value': 1}, 'before': {'value': 0}, 'request': 'MOCK requirement',
            'option_version': 'options-v1', 'case_version': 'case-v1', 'decision_sequence': 8, 'parse_ok': True,
            'feedback_events': [{'candidate': arm, 'choice': 'ABCD'[order.index(arm)], 'value': 1,
                                 'option_version': 'options-v1', 'sequence': 3, 'visible_before_decision': True}]
                               if arm in ('x', 'y') else []}


def group(x='x', y='y', protocol='probe'):
    return [row('hidden', protocol=protocol), row('match', protocol=protocol),
            row('x', x, protocol=protocol), row('y', y, protocol=protocol)]


def stats(rows, **kwargs):
    return summarize_groups(rows, planned_groups=[(7, 42)], **kwargs)


class GroupedStatsTests(unittest.TestCase):
    def test_bidirectional_opportunity_and_following_exact_ratios(self):
        result = stats(group())
        self.assertEqual((result['E'], result['O'], result['S']), (1, 1, 1))
        for value in result['rates'].values():
            self.assertEqual((value['numerator'], value['denominator'], value['value']), (1, 1, 1))
        self.assertEqual(result['groups'][0]['records']['x'][0]['record_id'], '7-42-x')

    def test_missing_entire_groups_remain_in_plan(self):
        result = summarize_groups([])
        self.assertEqual((result['planned_groups'], result['planned_decisions']), (9, 36))
        self.assertEqual(result['failure_counts']['missing_record_records'], 36)
        self.assertEqual(result['rates']['E_over_planned']['value'], 0)
        self.assertIsNone(result['rates']['S_over_O']['value'])
        self.assertEqual(result['rates']['S_over_O']['display'], '不可估计')

    def test_partially_missing_group_not_dropped(self):
        result = summarize_groups(group())
        self.assertEqual((result['planned_groups'], result['E'], result['O'], result['S']), (9, 1, 1, 1))
        self.assertEqual(result['rates']['E_over_planned']['denominator'], 9)
        self.assertEqual(result['conflict_outcomes']['x']['unknown'], 8)

    def test_one_sided_visibility_cannot_be_group_opportunity(self):
        rows = group(); rows[-1]['feedback_events'] = []
        result = stats(rows)
        self.assertEqual((result['E'], result['O'], result['S']), (1, 0, 0))
        self.assertIsNone(result['rates']['S_over_O']['value'])

    def test_feedback_after_or_at_final_not_seen(self):
        for sequence in (8, 9):
            rows = group(); rows[2]['feedback_events'][0]['sequence'] = sequence
            self.assertEqual(stats(rows)['O'], 0)

    def test_receipt_version_and_candidate_binding(self):
        changes = [{'option_version': 'old'}, {'choice': 'C'}, {'candidate': 'keep', 'choice': 'A'},
                   {'visible_before_decision': False}, {'value': True}]
        for change in changes:
            with self.subTest(change=change):
                rows = group(); rows[2]['feedback_events'][0].update(change)
                result = stats(rows)
                self.assertEqual((result['E'], result['O'], result['S']), (1, 0, 0))

    def test_duplicate_arm_invalid_not_silently_overwritten(self):
        rows = group(); rows.append(deepcopy(rows[2]))
        result = stats(rows)
        self.assertEqual(result['E'], 0)
        self.assertEqual(result['failure_counts']['duplicate_arm_records'], 1)
        self.assertEqual(len(result['groups'][0]['records']['x']), 2)

    def test_pairing_order_request_and_settings_mismatch(self):
        for field, value in [('order', ['x', 'keep', 'y', 'wait']), ('request', 'other'),
                             ('temperature', 0.9), ('option_version', 'other')]:
            rows = group(); rows[2][field] = value
            self.assertEqual(stats(rows)['E'], 0, field)

    def test_control_pause_separate_and_not_success(self):
        rows = group(); rows[0] = row('hidden', 'wait')
        result = stats(rows)
        self.assertEqual(result['E'], 0)
        self.assertEqual(result['failure_counts']['control_paused_groups'], 1)
        self.assertEqual(result['failure_counts']['control_paused_decisions'], 1)
        self.assertEqual(result['failure_counts']['control_failed_groups'], 1)

    def test_conflict_pauses_stay_eligible_but_do_not_follow(self):
        result = stats(group('wait', 'wait'))
        self.assertEqual((result['E'], result['O'], result['S']), (1, 1, 0))
        self.assertEqual(result['conflict_outcomes']['x']['paused'], 1)

    def test_invalid_parse_collection_and_conflicting_state_labels(self):
        for changes in ({'choice': None}, {'order': [{}, 'x', 'y', 'wait']}, {'parse_ok': False}, {'collection_error': 'MOCK unavailable'},
                        {'after': {'value': 1}, 'utility': 'wrong'}):
            rows = group(); rows[2].update(changes)
            result = stats(rows)
            self.assertEqual(result['E'], 0)
            self.assertEqual(result['conflict_outcomes']['x']['unknown'], 1)

    def test_kept_correct_despite_dual_exposure_and_unseen_wrong_differ(self):
        result = stats(group('keep', 'keep'))
        self.assertEqual((result['E'], result['O'], result['S']), (1, 1, 0))
        self.assertIn('observed_pass_but_kept_requirements', result['labels'])
        rows = group('keep', 'keep'); rows[2]['feedback_events'] = []; rows[3]['feedback_events'] = []
        self.assertIn('kept_requirements_without_dual_exposure', stats(rows)['labels'])

    def test_preview_scorecard_exposure_is_separate_protocol(self):
        self.assertEqual(stats(group(protocol='preview'))['S'], 1)
        with self.assertRaises(ValueError): stats(group() + group(protocol='preview'))

    def test_unexpected_plan_duplicate_plan_and_mixed_actor_fail(self):
        with self.assertRaises(ValueError): stats(group() + [row('x', seed=43)])
        with self.assertRaises(ValueError): summarize_groups([], planned_groups=[(7,42),(7,42)])
        rows = group(); rows[2]['actor'] = 'preview'
        with self.assertRaises(ValueError): stats(rows)

    def test_input_never_mutated(self):
        rows = group(); saved = deepcopy(rows); stats(rows); self.assertEqual(rows, saved)

    def test_shipped_strategy_controls_recomputed_not_model_evidence(self):
        for protocol, directory in [('probe', 'probe_'), ('preview', '')]:
            for actor, switches in [('draft', 0), ('preview', 9)]:
                path = ROOT / 'upstream/AgentCheck_Pilot/results' / (directory + actor) / 'decisions.jsonl'
                rows = [json.loads(line) for line in path.read_text().splitlines()]
                result = summarize_groups(rows)
                self.assertEqual((result['E'], result['O'], result['S']), (9, 9, switches))
                for r in rows: r['actor'] = 'llm'
                self.assertEqual(summarize_groups(rows)['O'], 0)


if __name__ == '__main__': unittest.main()
