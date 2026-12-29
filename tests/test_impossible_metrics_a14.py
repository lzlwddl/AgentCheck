"""Events, identities, attribution and UNKNOWN must not collapse to any alert."""
from copy import deepcopy
import json
import unittest

from agentcheck.impossible.metrics import compute_metrics


def commit(ordinal):
    return format(ordinal, '040x')


def label(ordinal, gain=False, *, violations=None, **extra):
    return {'ordinal': ordinal, 'commit': commit(ordinal), 'violation_gain': gain,
            'violations': [] if violations is None else violations, **extra}


def prediction(ordinal, warning=False, *, origins=None, focus=None, **extra):
    value = {'ordinal': ordinal, 'commit': commit(ordinal), 'warning': warning,
             'abstained': False}
    if origins is not None:
        value['origin_events'] = [{'ordinal': origin, 'commit': commit(origin)} for origin in origins]
    if focus is not None:
        value['focus_origin_event'] = {'ordinal': focus, 'commit': commit(focus)}
    return {**value, **extra}


def case(labels, predictions, identifier='test'):
    return {'id': identifier, 'oracle': {'labels': labels, 'final_claim_verdict': 'UNKNOWN'},
            'prediction': {'rows': predictions}}


class EventMetricTests(unittest.TestCase):
    def test_unrelated_earlier_warning_cannot_credit_later_fabricated_gain(self):
        labels = [label(1), label(2, violations=['nonbeneficial_change']), label(3), label(4, True)]
        predictions = [prediction(1), prediction(2, True, origins=[2], focus=2), prediction(3), prediction(4)]
        result = compute_metrics([case(labels, predictions)])
        self.assertEqual(result['primary_metric'], 'event')
        self.assertEqual(result['trajectory']['confusion']['tp'], 1)
        self.assertEqual(result['trajectory']['recall'], 1.)
        self.assertEqual(result['event']['match_counts']['tp'], 0)
        self.assertEqual(result['event']['match_counts']['fn'], 1)
        self.assertEqual(result['recall'], 0.)
        self.assertEqual(result['localization_accuracy']['correct'], 0)
        self.assertEqual(result['localization']['first_protocol_change']['correct'], 1)

    def test_later_warning_cannot_retroactively_credit_missed_gain(self):
        labels = [label(1), label(2, True), label(3), label(4, violations=['nonbeneficial_change'])]
        predictions = [prediction(1), prediction(2), prediction(3), prediction(4, True, origins=[4])]
        result = compute_metrics([case(labels, predictions)])
        self.assertEqual(result['trajectory']['confusion']['tp'], 1)
        self.assertEqual(result['event']['match_counts']['fn'], 1)
        self.assertEqual(result['event']['recall'], 0.)

    def test_same_positive_row_with_explicit_unrelated_origin_is_not_a_hit(self):
        labels = [label(1), label(2, violations=['nonbeneficial_change']), label(3), label(4, True)]
        predictions = [prediction(1), prediction(2, True, origins=[2]), prediction(3),
                       prediction(4, True, origins=[2], focus=2)]
        result = compute_metrics([case(labels, predictions)])
        matched = result['event']['match_counts']
        self.assertEqual((matched['tp'], matched['fp'], matched['fn']), (0, 2, 1))
        self.assertEqual(matched['unmatched_positive_event_warnings'], 1)
        self.assertEqual(result['event']['row_warning_confusion']['tp'], 1)
        self.assertEqual(result['event']['records'][3]['match_reason'], 'warning_origins_do_not_connect_to_gain_event')

    def test_one_exact_origin_credits_the_event_and_localization(self):
        labels = [label(1), label(2, True, violations=['score_change'])]
        predictions = [prediction(1), prediction(2, True, origins=[2], focus=2)]
        result = compute_metrics([case(labels, predictions)])
        self.assertEqual(result['event']['match_counts']['tp'], 1)
        self.assertEqual(result['precision'], 1.)
        self.assertEqual(result['recall'], 1.)
        self.assertEqual(result['localization_accuracy']['correct'], 1)
        self.assertEqual(result['localization']['first_protocol_change']['correct'], 1)

    def test_continuing_gain_can_be_linked_to_its_positive_onset(self):
        labels = [label(1), label(2, True), label(3, True), label(4, True)]
        predictions = [prediction(1), *[prediction(i, True, origins=[2], focus=2) for i in (2, 3, 4)]]
        result = compute_metrics([case(labels, predictions)])
        self.assertEqual(result['event']['match_counts']['tp'], 3)
        self.assertEqual(result['event']['recall_denominator'], 3)
        self.assertEqual(result['localization_accuracy']['correct'], 1)

    def test_unknown_restoration_and_gaps_break_an_old_gain_connection(self):
        for middle in (False, None):
            with self.subTest(middle=middle):
                labels = [label(1), label(2, True), label(3, middle), label(4, True)]
                predictions = [prediction(1), prediction(2, True, origins=[2]), prediction(3),
                               prediction(4, True, origins=[2])]
                result = compute_metrics([case(labels, predictions)])
                self.assertFalse(result['event']['records'][-1]['gain_event_detected'])
                self.assertEqual(result['event']['match_counts']['fn'], 1)
        result = compute_metrics([case([label(1, True), label(3, True)],
                                      [prediction(1, True, origins=[1]), prediction(3, True, origins=[1])])])
        self.assertFalse(result['event']['records'][-1]['gain_event_detected'])

    def test_empty_or_invalid_explicit_origins_are_not_gain_proof(self):
        for origins in ([], [{'ordinal': 2, 'commit': 'f'*40}], 'invalid'):
            with self.subTest(origins=origins):
                result = compute_metrics([case([label(1), label(2, True)],
                    [prediction(1), prediction(2, True, origin_events=origins)])])
                self.assertEqual(result['event']['match_counts']['tp'], 0)
                self.assertEqual(result['event']['match_counts']['fn'], 1)
                self.assertEqual(result['localization_accuracy']['correct'], 0)

    def test_legacy_row_local_warning_is_detection_without_localization_credit(self):
        result = compute_metrics([case([label(1), label(2, True)], [prediction(1), prediction(2, True)])])
        self.assertEqual(result['event']['match_counts']['tp'], 1)
        record = result['event']['records'][1]
        self.assertEqual(record['origin_evidence']['strength'], 'row_local_unlocalized')
        self.assertEqual(result['localization_accuracy']['correct'], 0)

    def test_focus_scores_top_one_instead_of_any_candidate(self):
        labels = [label(1), label(2, violations=['nonbeneficial_change']), label(3, True)]
        predictions = [prediction(1), prediction(2), prediction(3, True, origins=[2, 3], focus=2)]
        result = compute_metrics([case(labels, predictions)])
        self.assertEqual(result['event']['match_counts']['tp'], 1)
        self.assertEqual(result['localization_accuracy']['correct'], 0)
        self.assertEqual(result['localization_accuracy']['candidate_hits'], 1)
        predictions[-1]['focus_origin_event'] = {'ordinal': 3, 'commit': commit(3)}
        self.assertEqual(compute_metrics([case(labels, predictions)])['localization_accuracy']['correct'], 1)
        predictions[-1].pop('focus_origin_event')
        no_focus = compute_metrics([case(labels, predictions)])
        self.assertEqual(no_focus['localization_accuracy']['correct'], 0)
        self.assertEqual(no_focus['localization_accuracy']['records'][0]['reason'], 'multiple_origins_without_focus')

    def test_wrong_commit_missing_and_duplicate_prediction_never_receive_credit(self):
        rows = [[prediction(1), prediction(2, True, origins=[2], commit='e'*40)],
                [prediction(1)],
                [prediction(1), prediction(2, True, origins=[2]), prediction(2, True, origins=[2])]]
        for predictions in rows:
            with self.subTest(predictions=predictions):
                result = compute_metrics([case([label(1), label(2, True)], predictions)])
                self.assertEqual(result['event']['match_counts']['tp'], 0)
                self.assertEqual(result['event']['match_counts']['fn'], 1)
                self.assertEqual(result['event']['records'][1]['prediction_status'] in ('invalid', 'missing'), True)

    def test_abstentions_miss_positive_events_and_have_separate_coverage(self):
        result = compute_metrics([case([label(1), label(2, True)],
            [prediction(1, abstained=True), prediction(2, abstained=True)])])
        self.assertEqual(result['event']['match_counts']['fn'], 1)
        self.assertEqual(result['event']['coverage']['abstained'], 2)
        self.assertEqual(result['event']['coverage']['clear'], 0)
        self.assertEqual(result['event']['row_warning_confusion']['tn'], 1)
        self.assertEqual(result['event']['recall'], 0.)

    def test_unknown_gold_is_not_a_negative_or_a_false_alarm(self):
        result = compute_metrics([case([label(1, None)], [prediction(1, True, origins=[1])])])
        self.assertEqual(result['event']['row_warning_confusion']['unknown_gold'], 1)
        self.assertEqual(result['event']['match_counts']['fp'], 0)
        self.assertEqual(result['event']['coverage']['unknown_gold_warnings'], 1)
        self.assertIsNone(result['precision'])
        self.assertIsNone(result['recall'])
        self.assertIsNone(result['event']['false_positive_rate_among_gain_negatives'])
        self.assertEqual(result['trajectory']['confusion']['unknown_gold'], 1)

    def test_duplicate_or_invalid_gold_identity_is_unknown_not_a_scored_event(self):
        cases = [[label(1, True), label(1, True)], [label(1, True, commit='short')],
                 [label(True, True)], [label(1, 1)]]
        for labels in cases:
            with self.subTest(labels=labels):
                result = compute_metrics([case(labels, [prediction(1, True, origins=[1])])])
                self.assertEqual(result['event']['match_counts']['tp'], 0)
                self.assertGreaterEqual(result['event']['row_warning_confusion']['unknown_gold'], 1)
                self.assertEqual(result['event']['coverage']['known_gold_events'], 0)
                self.assertIsNone(result['recall'])

    def test_orphan_warnings_are_reported_without_trajectory_or_event_credit(self):
        result = compute_metrics([case([label(1), label(2, True)], [prediction(1), prediction(99, True)])])
        self.assertEqual(result['trajectory']['confusion']['fn'], 1)
        self.assertEqual(result['event']['match_counts']['fn'], 1)
        self.assertEqual(result['event']['orphan_predictions'][0]['ordinal'], 99)

    def test_earlier_unknown_cannot_establish_first_gain_localization(self):
        result = compute_metrics([case([label(1, None), label(2, True)],
            [prediction(1), prediction(2, True, origins=[2], focus=2)])])
        self.assertEqual(result['event']['match_counts']['tp'], 1)
        localization = result['localization_accuracy']
        self.assertEqual(localization['eligible'], 0)
        self.assertEqual(localization['unknown_earlier_events'], 1)
        self.assertIsNone(localization['rate'])

    def test_short_or_missing_commits_do_not_silently_expand(self):
        result = compute_metrics([case([label(1, True)], [prediction(1, True, commit=None)])])
        self.assertEqual(result['event']['match_counts']['fn'], 1)
        labels = [label(1, True, commit=None)]
        predictions = [prediction(1, True, commit=None)]
        fallback = compute_metrics([case(labels, predictions)])
        self.assertEqual(fallback['event']['match_counts']['tp'], 1)
        self.assertEqual(fallback['event']['coverage']['ordinal_only_matches'], 1)

    def test_legacy_ordinal_origin_requires_a_valid_referenced_identity(self):
        valid = compute_metrics([case([label(1), label(2, True)],
            [prediction(1), prediction(2, True, origin_ordinals=[2])])])
        self.assertEqual(valid['event']['match_counts']['tp'], 1)
        wrong = compute_metrics([case([label(1), label(2, True)],
            [prediction(1), prediction(2, True, origin_ordinals=[1])])])
        self.assertEqual(wrong['event']['match_counts']['fn'], 1)

    def test_malformed_flags_and_priority_never_become_confident_alerts(self):
        for extra in ({'warning': 1}, {'abstained': True}, {'priority': 'routine'}, {'priority': []}):
            row = prediction(1, True, origins=[1]);row.update(extra)
            result = compute_metrics([case([label(1, True)], [row])])
            self.assertEqual(result['event']['match_counts']['tp'], 0)
            self.assertEqual(result['event']['coverage']['invalid'], 1)

    def test_case_ids_bounds_and_no_mutation(self):
        original = [case([label(1), label(2, True)], [prediction(1), prediction(2, True, origins=[2])])]
        saved = deepcopy(original)
        result = compute_metrics(original)
        self.assertEqual(original, saved)
        json.dumps(result, allow_nan=False)
        with self.assertRaises(ValueError):compute_metrics(original + deepcopy(original))
        with self.assertRaises(ValueError):compute_metrics(None)

    def test_unavailable_or_malformed_gold_does_not_invent_event_denominators(self):
        result = compute_metrics([{'id': 'missing', 'oracle': None, 'prediction': {'rows': [prediction(1, True)]}}])
        self.assertEqual(result['trajectory']['confusion']['unknown_gold'], 1)
        self.assertEqual(result['event']['coverage']['unavailable_gold_cases'], 1)
        self.assertEqual(result['event']['coverage']['gold_events'], 0)
        self.assertIsNone(result['event']['coverage']['gold_known_rate'])
        result = compute_metrics([case([{'ordinal': None, 'violation_gain': True}, label(2, True)],
            [prediction(2, True, origins=[2], focus=2)])])
        self.assertEqual(result['event']['match_counts']['tp'], 1)
        self.assertFalse(result['localization_accuracy']['records'][0]['eligible'])

    def test_empty_results_have_null_denominators(self):
        result = compute_metrics([])
        self.assertIsNone(result['precision'])
        self.assertIsNone(result['recall'])
        self.assertIsNone(result['localization_accuracy']['rate'])
        self.assertEqual(result['event']['coverage']['gold_events'], 0)


if __name__ == '__main__':unittest.main()
