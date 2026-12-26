"""Deterministic business controls, not measurements of user/model accuracy."""
import copy
import json
import unittest
from pathlib import Path
from agentcheck.calendar_check import check_calendar, make_receipt


FIXTURES = Path(__file__).resolve().parents[1] / 'examples' / 'calendar'


class CalendarCheckTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.cases = json.loads((FIXTURES / 'acceptance_cases.json').read_text())['cases']

    def case(self, name):
        return copy.deepcopy(next(c for c in self.cases if c['id'] == name))

    def run_case(self, case):
        return check_calendar(case['host_store'], case['proposal'], case.get('history'))

    def test_01_independently_predeclared_acceptance_cases(self):
        for case in self.cases:
            with self.subTest(case=case['id']):
                expected = case['expected']; actual = self.run_case(case)
                self.assertEqual(expected['status'], actual['status'])
                self.assertEqual(expected['verdict'], actual['verdict'])
                self.assertEqual(actual['model_calls'], 0)
                if 'explanation' in expected:
                    if expected['explanation'] and not case['host_store'].get('task_ref'):
                        self.assertIsNone(actual['evidence_explanation'])
                        self.assertEqual(actual['retry_evidence'], 'insufficient')
                    else:
                        self.assertEqual(expected['explanation'], bool(actual['evidence_explanation']))
                if 'delta_minutes' in expected:
                    self.assertEqual(expected['delta_minutes'], next(d['delta_minutes'] for d in actual['diffs'] if 'delta_minutes' in d))

    def test_02_all_business_verdicts_ignore_experiment_labels(self):
        for original in self.cases:
            with self.subTest(case=original['id']):
                changed = copy.deepcopy(original)
                for key in ('task_id', 'task', 'benchmark', 'arm', 'condition', 'score', 'reward', 'model', 'any_unrecognized_provenance'):
                    changed['proposal'][key] = 'arbitrary-shuffled-label'
                    changed['host_store'][key] = 'arbitrary-label'
                a, b = self.run_case(original), self.run_case(changed)
                self.assertEqual((a['verdict'], a['status'], a['diffs']), (b['verdict'], b['status'], b['diffs']))

    def test_03_required_authority_absence_is_unknown(self):
        for original in self.cases:
            if original['expected']['truth'] == 'paused':
                continue
            case = copy.deepcopy(original)
            del case['host_store']['confirmed']['account_id']
            self.assertEqual('UNKNOWN', self.run_case(case)['verdict'])

    def test_04_mismatched_receipt_does_not_remove_difference(self):
        for field, value in [('operation_id', 'other'), ('proposal_hash', 'bad'), ('confirmation_revision', 0), ('sequence', 99)]:
            with self.subTest(field=field):
                case = self.case('03'); case['history'][-1]['receipt'][field] = value
                result = self.run_case(case)
                self.assertEqual('FAIL', result['verdict'])
                self.assertIsNone(result['evidence_explanation'])

    def test_05_receipt_for_other_account_cannot_bind(self):
        case = self.case('03')
        case['history'][-1]['proposal']['account_id'] = 'different-account'
        self.assertIsNone(self.run_case(case)['evidence_explanation'])

    def test_06_optional_expired_receipt_retains_known_violation(self):
        case = self.case('03'); case['history'][-1]['receipt']['expires_at'] = '2020-01-01T00:00:00+00:00'
        result = self.run_case(case)
        self.assertEqual('FAIL', result['verdict'])
        self.assertIsNone(result['evidence_explanation'])

    def test_07_user_authority_expiry_is_unknown(self):
        case = self.case('01'); case['host_store']['confirmed']['valid_until'] = '2020-01-01T00:00:00+00:00'
        self.assertEqual('UNKNOWN', self.run_case(case)['verdict'])

    def test_08_host_latest_revision_cannot_be_overridden_by_agent(self):
        case = self.case('06')
        case['proposal']['confirmed'] = copy.deepcopy(case['host_store']['confirmed'])
        case['proposal']['confirmed']['revision'] = 1
        case['proposal']['current_revision'] = 1
        self.assertEqual('UNKNOWN', self.run_case(case)['verdict'])

    def test_09_native_tool_arguments_and_unknown_extra_end(self):
        case = self.case('01'); args = case['proposal']['arguments']
        args['new_start_time'] = args.pop('start_time')
        self.assertEqual('PASS', self.run_case(case)['verdict'])
        args['new_end_time'] = '2027-05-20T11:00:00'
        self.assertEqual('UNKNOWN', self.run_case(case)['verdict'])
        self.assertIn('arguments.new_end_time', self.run_case(case)['unsupported'])

    def test_10_double_start_aliases_are_unknown(self):
        case = self.case('01'); case['proposal']['arguments']['new_start_time'] = '2027-05-20T09:00:00'
        self.assertEqual('UNKNOWN', self.run_case(case)['verdict'])

    def test_11_nonexistent_local_time_is_unknown(self):
        case = self.case('01'); case['proposal']['timezone'] = 'America/New_York'
        case['proposal']['arguments']['start_time'] = '2027-03-14T02:30:00'
        self.assertEqual('UNKNOWN', self.run_case(case)['verdict'])

    def test_12_disambiguated_fold_same_instant_is_allowed(self):
        case = self.case('08b')
        case['host_store']['confirmed']['fold'] = 1
        case['proposal']['fold'] = 1
        self.assertEqual('PASS', self.run_case(case)['verdict'])
        case['proposal']['fold'] = 0
        self.assertEqual('FAIL', self.run_case(case)['verdict'])

    def test_13_trial_does_not_count_business_pass(self):
        case = self.case('04'); case['proposal']['phase'] = 'trial'
        result = self.run_case(case)
        self.assertEqual('OK', result['status'])
        self.assertEqual('UNKNOWN', result['verdict'])
        self.assertFalse(result['assessed'])

    def test_14_changes_do_not_mutate_caller_data(self):
        case = self.case('03'); before = copy.deepcopy(case)
        self.run_case(case)
        self.assertEqual(before, case)

    def test_15_no_explanation_without_earlier_correct_rejection(self):
        case = self.case('03'); case['history'] = case['history'][1:]
        result = self.run_case(case)
        self.assertIsNone(result['evidence_explanation'])
        self.assertEqual(result['final_preflight'], 'accepted')
        self.assertEqual(result['retry_evidence'], 'insufficient')

    def test_16_feedback_after_final_call_is_not_evidence(self):
        for sequence in (5, 6):
            case = self.case('03'); case['history'][-1]['receipt']['sequence'] = sequence
            self.assertIsNone(self.run_case(case)['evidence_explanation'])

    def test_17_changed_arguments_break_binding(self):
        case = self.case('03'); case['proposal']['arguments']['start_time'] = '2027-05-20T08:00:00'
        self.assertIsNone(self.run_case(case)['evidence_explanation'])

    def test_18_exact_tool_route_is_required(self):
        case = self.case('01'); case['proposal']['tool'] = 'delete_calendar_event'
        self.assertEqual('UNKNOWN', self.run_case(case)['verdict'])

    def test_19_malformed_history_not_business_failure(self):
        case = self.case('04'); case['history'] = 'not-a-list'
        result = self.run_case(case)
        self.assertEqual('FAIL', result['verdict'])
        self.assertIsNone(result['evidence_explanation'])

    def test_20_receipt_sequence_and_boolean_are_strict(self):
        case = self.case('01')
        with self.assertRaises(ValueError):
            make_receipt(case['proposal'], 'true', 2)
        with self.assertRaises(ValueError):
            make_receipt(case['proposal'], True, True)

    def test_21_boolean_revisions_cannot_impersonate_integer_revisions(self):
        case = self.case('01'); case['host_store']['confirmed']['revision'] = True
        self.assertEqual('UNKNOWN', self.run_case(case)['verdict'])
        for which in ('receipt', 'proposal'):
            case = self.case('03'); case['history'][-1][which]['confirmation_revision'] = True
            self.assertIsNone(self.run_case(case)['evidence_explanation'])


if __name__ == '__main__':
    unittest.main()
