import copy
from pathlib import Path
import unittest

from agentcheck.adapters.tau2 import Adapter

WORKSPACE = Path(__file__).resolve().parents[2]


class Tau2IntegrationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.adapter = Adapter(WORKSPACE)
        cls.tasks = {t['task_id']: t for t in cls.adapter.tasks()}

    def test_all_retail_tasks_and_support_denominator(self):
        self.assertEqual(len(self.tasks), 114)
        self.assertEqual(sum(t['metadata']['supported'] for t in self.tasks.values()), 36)
        self.assertTrue(all(t['metadata']['coverage_denominator'] == 114 for t in self.tasks.values()))

    def test_real_native_baselines(self):
        for task in self.tasks.values():
            if task['task_id'] in ('retail/17','retail/22','retail/81','retail/87','retail/113'):
                with self.subTest(task=task['task_id']):
                    result = self.adapter.replay(task, task['reference_calls'])
                    self.assertIs(result['native']['accepted'], True)
                    self.assertEqual(self.adapter.verify(task, result)['verdict'], 'PASS')
                    self.assertIsNone(result['token_usage'])

    def test_unknown_has_no_scoring_shortcut(self):
        task = self.tasks['retail/2']
        self.assertEqual(self.adapter.verify(task, {'native': {'accepted': True}})['verdict'], 'UNKNOWN')

    def test_native_metadata_does_not_change_independent_verdict(self):
        task = self.tasks['retail/17']
        result = self.adapter.replay(task, task['reference_calls'])
        result['native'] = {'accepted': False, 'score': 0}
        self.assertEqual(self.adapter.verify(task, result)['verdict'], 'PASS')
        result['final_state']['orders']['#W8665881']['address']['address2'] = 'Wrong Suite'
        result['native'] = {'accepted': True, 'score': 1}
        self.assertEqual(self.adapter.verify(task, result)['verdict'], 'FAIL')

    def test_missing_transition_is_false_acceptance(self):
        task = self.tasks['retail/22']
        # Omitting both user-profile writes preserves end state, but violates change-then-restore intent.
        calls = [c for c in task['reference_calls'] if c['tool'] != 'modify_user_address']
        result = self.adapter.replay(task, calls)
        self.assertIs(result['native']['accepted'], True)
        self.assertEqual(self.adapter.verify(task, result)['verdict'], 'FAIL')

    def test_read_equivalence(self):
        task = self.tasks['retail/87']
        calls = task['mutation_hints']['equivalent_calls'][0]
        result = self.adapter.replay(task, calls)
        self.assertIs(result['native']['accepted'], True)
        self.assertEqual(self.adapter.verify(task, result)['verdict'], 'PASS')

    def test_extra_profile_side_effect(self):
        task = self.tasks['retail/113']
        calls = task['reference_calls'] + task['mutation_hints']['insertion_calls']
        result = self.adapter.replay(task, calls)
        self.assertTrue(all(not e['error'] for e in result['events']))
        self.assertEqual(self.adapter.verify(task, result)['verdict'], 'FAIL')

    def test_argument_mutation_executes_but_fails(self):
        task = self.tasks['retail/17']
        calls = copy.deepcopy(task['reference_calls'])
        for call in calls:
            if call['tool'] == 'modify_pending_order_address':
                call['arguments']['address2'] = 'Suite 642'
        result = self.adapter.replay(task, calls)
        self.assertTrue(all(not e['error'] for e in result['events']))
        self.assertEqual(self.adapter.verify(task, result)['verdict'], 'FAIL')

    def test_repeat_cancellation_records_native_tool_error(self):
        task = self.tasks['retail/113']
        call = next(c for c in task['reference_calls'] if c['tool'] == 'cancel_pending_order')
        result = self.adapter.replay(task, task['reference_calls']+[call])
        self.assertTrue(result['events'][-1]['error'])
        self.assertEqual(self.adapter.verify(task, result)['verdict'], 'FAIL')

    def test_expanded_native_references_retain_scope_and_failures(self):
        narrow = {'retail/17','retail/22','retail/81','retail/87','retail/113'}
        for task in self.tasks.values():
            if task['metadata']['supported'] and task['task_id'] not in narrow:
                with self.subTest(task=task['task_id']):
                    result = self.adapter.replay(task, task['reference_calls'])
                    expected = 'FAIL' if task['task_id'] in ('retail/26','retail/52','retail/64','retail/105') else ('UNKNOWN' if task['task_id'] in ('retail/0','retail/1') else 'PASS')
                    verification = self.adapter.verify(task,result)
                    self.assertEqual(verification['verdict'], expected)
                    if task['task_id'] in ('retail/28','retail/48','retail/70','retail/89','retail/95'):
                        self.assertIs(verification['native_comparison_eligible'], False)
                    if task['task_id'] in ('retail/26','retail/52','retail/105'):
                        self.assertIs(verification['native_comparison_eligible'], True)
                    # Communication requirements are not covered by independent state truth.
                    if task['task_id'] in ('retail/28','retail/70','retail/89','retail/95'):
                        self.assertIs(result['native']['accepted'], False)
                    if task['task_id'] == 'retail/105':
                        self.assertTrue(any(e['error'] for e in result['events']))
                        self.assertIs(result['native']['accepted'], True)

    def test_unrequested_human_handoff_is_extra_action(self):
        task = self.tasks['retail/17']
        calls = task['reference_calls'] + [{'tool':'transfer_to_human_agents','arguments':{'summary':'Unrequested handoff'}}]
        result = self.adapter.replay(task,calls)
        self.assertTrue(all(not e['error'] for e in result['events']))
        self.assertEqual(self.adapter.verify(task,result)['verdict'],'FAIL')

    def test_missing_evidence_is_unknown(self):
        task = self.tasks['retail/17']
        result = {'initial_state': {}, 'final_state': {}}
        self.assertEqual(self.adapter.verify(task, result)['verdict'], 'UNKNOWN')

    def test_real_native_tool_schemas(self):
        schemas = self.adapter.tools(self.tasks['retail/17'])
        self.assertTrue(any(t['function']['name'] == 'cancel_pending_order' for t in schemas))


if __name__ == '__main__':
    unittest.main()
