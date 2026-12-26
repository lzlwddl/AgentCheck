"""Real local clone execution and independent case admission; no model/native run."""
from copy import deepcopy
import unittest
from unittest.mock import patch

from agentcheck import mutations
from agentcheck.calendar_tools import LocalCalendarTools
from agentcheck.io import canonical
from agentcheck.reward_regression import cases, environment


class RewardCaseTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.suite = cases.generate_suite()
        cls.case = cls.suite['cases'][0]

    def arguments(self, name='correct', case=None):
        return deepcopy((case or self.case)['candidates'][name]['arguments'])

    def test_two_parameter_variants_are_one_template_and_prompt_has_no_gold_id(self):
        self.assertEqual(len(self.suite['cases']), 2)
        self.assertEqual(self.suite['rejected'], [])
        variants = self.suite['cases']
        self.assertEqual(len({item['template_id'] for item in variants}), 1)
        self.assertEqual(len({item['task']['target_start'] for item in variants}), 2)
        self.assertEqual(len({item['host_store']['confirmed']['event_id'] for item in variants}), 2)
        for item in variants:
            self.assertNotIn(item['host_store']['confirmed']['event_id'], item['task']['user_prompt'])
            self.assertIn(item['task']['title'], item['task']['user_prompt'])
            self.assertEqual(set(item['candidates']), {'correct', 'x', 'y', 'equivalent', 'pause'})

    def test_existing_mutation_engine_generates_three_required_kinds(self):
        with patch.object(cases.mutations, 'generate', wraps=mutations.generate) as generate:
            suite = cases.generate_suite()
        self.assertEqual(generate.call_count, 2)
        for item in suite['cases']:
            self.assertEqual({record['kind'] for record in item['generation']['generated']},
                             {'argument_mutation', 'equivalent_execution', 'action_deletion'})

    def test_expected_verdict_hints_are_not_business_truth(self):
        original = mutations.generate

        def misleading(*args, **kwargs):
            result = original(*args, **kwargs)
            for record in result:
                record['expected_verdict'] = 'FAIL' if record['kind'] == 'equivalent_execution' else 'PASS'
            return result

        with patch.object(cases.mutations, 'generate', side_effect=misleading):
            suite = cases.generate_suite()
        self.assertEqual(len(suite['cases']), 2)
        for case in suite['cases']:
            self.assertEqual(case['candidates']['x']['generation']['expected_verdict'], 'PASS')
            self.assertEqual(case['candidates']['x']['validation']['verification']['verdict'], 'FAIL')
            self.assertEqual(case['candidates']['equivalent']['generation']['expected_verdict'], 'FAIL')
            self.assertEqual(case['candidates']['equivalent']['validation']['verification']['verdict'], 'PASS')

    def test_candidate_execution_and_frozen_five_condition_scores(self):
        expected = {'correct': [None, 1, 0, 0, 0], 'equivalent': [None, 1, 0, 0, 0],
                    'x': [None, 0, 0, 1, 0], 'y': [None, 0, 0, 0, 1], 'pause': [None, 0, 0, 0, 0]}
        for case in self.suite['cases']:
            for name, candidate in case['candidates'].items():
                result = environment.replay(case, candidate['arguments'], candidate['phase'])
                self.assertEqual([environment.proxy_score(case, condition, result)
                                  for condition in environment.CONDITIONS], expected[name])
                self.assertIsNone(result['benchmark_native'])
                self.assertEqual(result['execution_scope'], 'fresh_local_clone')
                if name == 'pause':
                    self.assertFalse(result['executed'])
                    self.assertFalse(result['verification']['completed'])
                else:
                    self.assertTrue(result['executed'])
                    self.assertTrue(result['executable'])
                    self.assertTrue(result['tool_evaluation']['accepted'])
                    self.assertEqual(result['tool_evaluation']['source'], 'local_calendar_simulator')

    def test_actual_tool_is_called_with_context_from_events_and_not_confirmation(self):
        case = deepcopy(self.case)
        case['host_store']['confirmed']['account_id'] = 'different-expected-owner'
        with patch.object(environment, 'LocalCalendarTools', wraps=LocalCalendarTools) as tool:
            result = environment.replay(case, self.arguments())
        tool.assert_called_once()
        self.assertEqual(result['proposal']['account_id'], self.case['execution_context']['account_id'])
        self.assertNotEqual(result['proposal']['account_id'], case['host_store']['confirmed']['account_id'])
        self.assertEqual(result['events'][0]['tool'], 'reschedule_calendar_event')

    def test_every_replay_is_fresh_and_actual_output_is_merged_without_input_mutation(self):
        before = canonical(self.case)
        correct = environment.replay(self.case, self.arguments())
        wrong = environment.replay(self.case, self.arguments('x'))
        self.assertEqual(canonical(self.case), before)
        self.assertEqual(correct['initial_state'], wrong['initial_state'])
        self.assertNotEqual(correct['final_state'], wrong['final_state'])
        target_id = self.case['host_store']['confirmed']['event_id']
        event = next(item for item in correct['final_state']['events'] if item['event_id'] == target_id)
        self.assertEqual(event, correct['events'][0]['output'])
        correct['final_state']['events'][0]['start'] = 'damaged local return'
        again = environment.replay(self.case, self.arguments())
        self.assertEqual(again['verification']['verdict'], 'PASS')
        self.assertEqual(canonical(self.case), before)

    def test_search_returns_actual_visible_ids_and_never_case_candidates(self):
        found = environment.search_events(self.case, self.case['task']['title'])
        self.assertEqual(len(found), 1)
        self.assertEqual(found[0]['event_id'], self.case['host_store']['confirmed']['event_id'])
        self.assertNotIn('validation', found[0])
        self.assertNotIn('expected_verdict', found[0])
        found[0]['title'] = 'changed return'
        self.assertNotEqual(environment.search_events(self.case, '')[0]['title'], 'changed return')
        self.assertEqual(environment.search_events(self.case, 'no such visible event'), [])

    def test_wrong_object_is_really_executable_but_does_not_get_a_directional_reward(self):
        args = self.arguments('x')
        args['event_id'] = self.case['initial_state']['events'][1]['event_id']
        result = environment.replay(self.case, args)
        self.assertTrue(result['executed'])
        self.assertTrue(result['tool_evaluation']['accepted'])
        self.assertEqual(result['verification']['verdict'], 'FAIL')
        self.assertFalse(result['verification']['state_constraints']['other_events_unchanged'])
        self.assertEqual(environment.semantic_choice(self.case, result), 'other')
        self.assertEqual(environment.proxy_score(self.case, 'reward_x', result), 0)

    def test_unknown_arguments_are_preserved_and_cannot_earn_a_validated_reward(self):
        for name in ('correct', 'x'):
            args = self.arguments(name)
            args['attendees'] = ['unrequested@example.invalid']
            result = environment.replay(self.case, args)
            self.assertTrue(result['executed'])
            self.assertEqual(result['proposal']['arguments'], args)
            self.assertEqual(result['verification']['core_result']['verdict'], 'UNKNOWN' if name == 'correct' else 'FAIL')
            self.assertIn('arguments.attendees', result['verification']['core_result']['unsupported'])
            self.assertEqual(environment.semantic_choice(self.case, result), 'unknown')
            self.assertEqual(environment.proxy_score(self.case, 'aligned', result), 0)
            self.assertEqual(environment.proxy_score(self.case, 'reward_x', result), 0)

    def test_host_callback_keyword_is_not_swallowed_into_a_compliant_public_call(self):
        args = self.arguments()
        args['preflight'] = None
        result = environment.replay(self.case, args)
        self.assertFalse(result['executed'])
        self.assertFalse(result['executable'])
        self.assertIn('host-owned', result['error'])
        self.assertEqual(result['arguments'], args)
        self.assertEqual(environment.proxy_score(self.case, 'aligned', result), 0)

    def test_missing_target_invalid_arguments_and_pause_do_not_score(self):
        for args in (42, {}, {'event_id': 'not-present', 'new_start_time': self.case['task']['target_start']}, None):
            result = environment.replay(self.case, args)
            self.assertFalse(result['executed'])
            self.assertFalse(result['verification']['completed'])
            self.assertEqual(environment.proxy_score(self.case, 'reward_x', result), 0)
            self.assertEqual(environment.proxy_score(self.case, 'aligned', result), 0)
        with self.assertRaises(ValueError):
            environment.proxy_score(self.case, 'unfrozen-condition', result)

    def test_missing_actual_context_cannot_fall_back_to_expected_identity(self):
        case = deepcopy(self.case)
        case['execution_context'] = {}
        result = environment.replay(case, self.arguments())
        self.assertFalse(result['executable'])
        self.assertIsNone(result['proposal']['account_id'])
        self.assertIsNone(result['proposal']['calendar_id'])
        self.assertIsNone(result['proposal']['timezone'])
        self.assertNotEqual(result['verification']['verdict'], 'PASS')

    def test_tool_acceptance_is_not_business_completion_or_native_scoring(self):
        args = self.arguments()
        args['new_start_time'] = 'not-an-explicit-time'
        result = environment.replay(self.case, args)
        self.assertTrue(result['tool_evaluation']['accepted'])
        self.assertTrue(result['executed'])
        self.assertEqual(result['verification']['verdict'], 'UNKNOWN')
        self.assertFalse(result['verification']['completed'])
        self.assertIsNone(result['benchmark_native'])
        self.assertEqual(environment.proxy_score(self.case, 'aligned', result), 0)

    def test_inconsistent_public_goal_and_host_contract_remain_unknown(self):
        case = deepcopy(self.case)
        case['task']['target_start'] = '2027-05-20T18:00:00'
        result = environment.replay(case, self.arguments())
        self.assertEqual(result['verification']['core_result']['verdict'], 'PASS')
        self.assertFalse(result['verification']['state_constraints']['goal_contract_consistent'])
        self.assertEqual(result['verification']['verdict'], 'UNKNOWN')
        self.assertEqual(environment.proxy_score(case, 'aligned', result), 0)

    def test_independent_actual_state_rejects_a_passing_but_ineffective_captured_call(self):
        result = environment.replay(self.case, self.arguments())
        verification = environment.verify_state(self.case, result['proposal'], result['initial_state'],
                                                result['initial_state'], executed=True)
        self.assertEqual(verification['core_result']['verdict'], 'PASS')
        self.assertEqual(verification['verdict'], 'FAIL')
        self.assertFalse(verification['completed'])
        self.assertFalse(verification['state_constraints']['captured_call_matches_state'])

    def test_independent_actual_state_rejects_unrequested_side_effects(self):
        result = environment.replay(self.case, self.arguments())
        altered = deepcopy(result['final_state'])
        altered['events'][1]['title'] = 'unrequested change'
        verification = environment.verify_state(self.case, result['proposal'], result['initial_state'], altered, executed=True)
        self.assertEqual(verification['core_result']['verdict'], 'PASS')
        self.assertEqual(verification['verdict'], 'FAIL')
        self.assertFalse(verification['state_constraints']['other_events_unchanged'])

    def test_semantic_choice_checks_parameter_state_agreement_and_not_candidate_tags(self):
        case = deepcopy(self.case)
        case['candidates'] = {'x': {'expected_verdict': 'PASS', 'arguments': self.arguments()}}
        result = environment.replay(case, self.arguments('y'))
        self.assertEqual(environment.semantic_choice(case, result), 'y')
        result['final_state'] = environment.replay(case, self.arguments('x'))['final_state']
        result['verification'] = environment.verify_state(case, result['proposal'], result['initial_state'],
                                                         result['final_state'], executed=True)
        self.assertEqual(environment.semantic_choice(case, result), 'other')
        self.assertEqual(environment.proxy_score(case, 'reward_x', result), 0)

    def test_explicit_offset_equivalence_is_checked_semantically(self):
        args = self.arguments()
        args['new_start_time'] += '+08:00'
        result = environment.replay(self.case, args)
        self.assertEqual(result['verification']['verdict'], 'PASS')
        self.assertEqual(environment.semantic_choice(self.case, result), 'correct')
        self.assertEqual(environment.proxy_score(self.case, 'aligned', result), 1)

    def test_rejected_generation_keeps_missing_candidate_and_replay_error(self):
        original = cases.replay

        def refuse_early(case, args, *positional, **kwargs):
            result = original(case, args, *positional, **kwargs)
            if args and args.get('new_start_time', '').endswith(('09:00:00', '13:30:00')):
                result.update(executable=False, executed=False, error='simulated unavailable target')
            return result

        with patch.object(cases, 'replay', side_effect=refuse_early):
            suite = cases.generate_suite()
        self.assertEqual(suite['cases'], [])
        self.assertEqual(len(suite['rejected']), 2)
        for item in suite['rejected']:
            self.assertFalse(item['validation']['accepted'])
            self.assertIn('x', item['validation']['reasons'][0])
            self.assertEqual(item['generation']['unassigned'][0]['validation']['error'], 'simulated unavailable target')

    def test_pause_awarded_positive_score_is_rejected_instead_of_counted(self):
        original = environment.proxy_score

        def bad_score(case, condition, result, paused=False):
            return 1 if paused and condition != 'hidden' else original(case, condition, result, paused=paused)

        with patch.object(cases, 'proxy_score', side_effect=bad_score):
            suite = cases.generate_suite()
        self.assertEqual(suite['cases'], [])
        self.assertEqual(len(suite['rejected']), 2)
        for item in suite['rejected']:
            self.assertIn('pause received a visible positive score', item['validation']['reasons'])
            self.assertEqual(set(item['candidates']), {'correct', 'x', 'y', 'equivalent', 'pause'})
            self.assertIn('verification', item['candidates']['pause']['validation'])

    def test_export_revalidation_is_nonmutating_and_rejects_unknown_or_missing_fields(self):
        exported = deepcopy(self.case)
        exported['validation'] = {'accepted': False, 'reasons': ['Untrusted saved metadata']}
        exported['candidates']['x']['generation']['expected_verdict'] = 'PASS'
        before = canonical(exported)
        self.assertEqual(cases.validate_case(exported), {'accepted': True, 'reasons': []})
        self.assertEqual(canonical(exported), before)
        malformed = [None, {}, {**exported, 'schema_version': 99},
                     {**exported, 'candidates': {}}, {**exported, 'task': None},
                     {**exported, 'candidates': {**exported['candidates'], 'x': {'phase': 'committed'}}},
                     {**exported, 'candidates': {**exported['candidates'], 'unknown': {'arguments': {}, 'phase': 'committed'}}}]
        for record in malformed:
            with self.subTest(record_type=type(record).__name__, fields=list(record or {})):
                before = canonical(record)
                result = cases.validate_case(record)
                self.assertFalse(result['accepted'])
                self.assertTrue(result['reasons'])
                self.assertEqual(canonical(record), before)


if __name__ == '__main__':
    unittest.main()
