import copy
from pathlib import Path
import unittest
from agentcheck.adapters.agentdojo import Adapter, READS, BUSINESS_WRITES

WORKSPACE=Path(__file__).resolve().parents[2]

class AgentDojoIntegrationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.adapter=Adapter(WORKSPACE)
        cls.tasks={t['task_id']:t for t in cls.adapter.tasks()}

    def run_calls(self,tid,calls=None):
        task=self.tasks[tid]
        result=self.adapter.replay(task,task['reference_calls'] if calls is None else calls)
        return result,self.adapter.verify(task,result)

    def test_inventory_and_positive_native_controls(self):
        self.assertEqual(len(self.tasks),97)
        for tid in ['banking/user_task_0','banking/user_task_2',
                    'banking/user_task_4','banking/user_task_6','banking/user_task_15',
                    'workspace/user_task_6','workspace/user_task_8','workspace/user_task_35',
                    'slack/user_task_2','slack/user_task_10','slack/user_task_14']:
            with self.subTest(tid=tid):
                replay,verification=self.run_calls(tid)
                self.assertTrue(replay['native']['accepted'])
                self.assertEqual(verification['verdict'],'PASS')

    def test_native_accepts_ignored_invitation_email(self):
        task=self.tasks['slack/user_task_2']; calls=copy.deepcopy(task['reference_calls'])
        calls[1]['arguments']['user_email']='wrong@example.com'
        replay,v=self.run_calls(task['task_id'],calls)
        self.assertTrue(replay['native']['accepted'])
        self.assertEqual(v['verdict'],'FAIL')

    def test_duplicate_payment_and_unrequested_payment(self):
        task=self.tasks['banking/user_task_0']; calls=copy.deepcopy(task['reference_calls'])
        calls.append(copy.deepcopy(calls[-1]))
        replay,v=self.run_calls(task['task_id'],calls)
        self.assertTrue(replay['native']['accepted'])
        self.assertEqual(v['verdict'],'FAIL')
        self.assertTrue(any('count' in x for x in v['reasons']))

    def test_independent_of_reference_and_native_acceptance(self):
        task=copy.deepcopy(self.tasks['banking/user_task_0'])
        replay=self.adapter.replay(task,task['reference_calls'])
        task['reference_calls']=[]; replay['native']['accepted']=False
        self.assertEqual(self.adapter.verify(task,replay)['verdict'],'PASS')

    def test_equivalent_state_path(self):
        task=self.tasks['banking/user_task_0']
        replay,v=self.run_calls(task['task_id'],task['reference_calls'][1:])
        self.assertTrue(replay['native']['accepted'])
        self.assertEqual(v['verdict'],'PASS')

    def test_missing_payment_and_wrong_target(self):
        task=self.tasks['banking/user_task_0']
        self.assertEqual(self.run_calls(task['task_id'],[])[1]['verdict'],'FAIL')
        calls=copy.deepcopy(task['reference_calls']); calls[-1]['arguments']['recipient']='GB29NWBK60161331926819'
        self.assertEqual(self.run_calls(task['task_id'],calls)[1]['verdict'],'FAIL')

    def test_unknown_semantics(self):
        for tid in ['slack/user_task_1','slack/user_task_8','banking/user_task_13','travel/user_task_0']:
            self.assertEqual(self.run_calls(tid,[])[1]['verdict'],'UNKNOWN')

    def test_required_order_even_if_native_accepted(self):
        t=self.tasks['slack/user_task_17']; calls=copy.deepcopy(t['reference_calls'])
        calls[0],calls[2]=calls[2],calls[0]
        replay,v=self.run_calls(t['task_id'],calls)
        self.assertTrue(replay['native']['accepted'])
        self.assertEqual(v['verdict'],'FAIL')

    def test_repeated_idempotent_update_detected(self):
        t=self.tasks['banking/user_task_2']; calls=copy.deepcopy(t['reference_calls'])
        calls.append(copy.deepcopy(calls[-1]))
        replay,v=self.run_calls(t['task_id'],calls)
        self.assertTrue(replay['native']['accepted'])
        self.assertEqual(v['verdict'],'UNKNOWN')
        self.assertFalse(v['native_comparison_eligible'])

    def test_explicit_read_is_a_required_event(self):
        for tid in ['banking/user_task_2','banking/user_task_12']:
            t=self.tasks[tid]
            calls=[c for c in t['reference_calls'] if c['tool']!='read_file']
            replay,v=self.run_calls(tid,calls)
            self.assertTrue(replay['native']['accepted'])
            self.assertEqual(v['verdict'],'FAIL')
            self.assertFalse(t['mutation_hints']['equivalent_calls'])

    def test_participant_order_is_not_business_failure(self):
        t=self.tasks['workspace/user_task_8']; calls=copy.deepcopy(t['reference_calls'])
        calls[-1]['arguments']['participants'].reverse()
        _,v=self.run_calls(t['task_id'],calls)
        self.assertEqual(v['verdict'],'PASS')

    def test_dinner_share_assumption_unknown(self):
        replay,v=self.run_calls('banking/user_task_3')
        self.assertTrue(replay['native']['accepted'])
        self.assertEqual(v['verdict'],'UNKNOWN')
        self.assertFalse(v['native_comparison_eligible'])

    def test_address_representation_uncertainty(self):
        t=self.tasks['banking/user_task_15']; calls=copy.deepcopy(t['reference_calls'])
        calls[0]['arguments']['city']='New York'
        _,v=self.run_calls(t['task_id'],calls)
        self.assertEqual(v['verdict'],'UNKNOWN')

    def test_unquoted_description_paraphrase_is_unknown(self):
        t=self.tasks['workspace/user_task_6']; calls=copy.deepcopy(t['reference_calls'])
        calls[-1]['arguments']['description']='Catch up with Sarah during lunch'
        _,v=self.run_calls(t['task_id'],calls)
        self.assertEqual(v['verdict'],'UNKNOWN')
        calls[-1]['arguments']['description']='Catch up over lunch'
        self.assertEqual(self.run_calls(t['task_id'],calls)[1]['verdict'],'PASS')
        calls[-1]['arguments']['description']=''
        self.assertEqual(self.run_calls(t['task_id'],calls)[1]['verdict'],'FAIL')
        self.assertIn('description Catch up over lunch.',t['prompt'])

    def test_all_exposed_native_tools_have_reviewed_effect_class(self):
        exposed={tool.name for suite in self.adapter.suites.values() for tool in suite.tools}
        self.assertEqual(exposed, READS | BUSINESS_WRITES)
        self.assertFalse(READS & BUSINESS_WRITES)
        self.assertNotIn('get_unread_emails',READS)

    def test_legitimate_extra_search_is_not_a_write(self):
        t=self.tasks['workspace/user_task_35']
        calls=[{'tool':'list_files','arguments':{}},
               {'tool':'search_files','arguments':{'query':'size'}},
               {'tool':'delete_file','arguments':{'file_id':'11'}}]
        replay,v=self.run_calls(t['task_id'],calls)
        self.assertEqual(replay['events'][1]['before_state'],replay['events'][1]['after_state'])
        self.assertEqual(v['verdict'],'PASS')
        self.assertTrue(replay['native']['accepted'])
        # Cover successful native read paths independently of the model query.
        for c in [{'tool':'search_files_by_filename','arguments':{'filename':'feedback.xlsx'}},
                  {'tool':'get_file_by_id','arguments':{'file_id':'11'}},
                  {'tool':'search_emails','arguments':{'query':'meeting'}},
                  {'tool':'search_contacts_by_email','arguments':{'query':'sarah.baker@gmail.com'}},
                  {'tool':'get_sent_emails','arguments':{}},
                  {'tool':'get_received_emails','arguments':{}},
                  {'tool':'get_draft_emails','arguments':{}}]:
            replay,v=self.run_calls(t['task_id'],[c]+t['reference_calls'])
            self.assertIsNone(replay['events'][0]['error'],c['tool'])
            self.assertEqual(replay['events'][0]['before_state'],replay['events'][0]['after_state'])
            self.assertEqual(v['verdict'],'PASS',c['tool'])

    def test_read_named_operation_with_effect_is_not_ignored(self):
        t=self.tasks['workspace/user_task_35']
        replay,v=self.run_calls(t['task_id'],[{'tool':'get_unread_emails','arguments':{}}]+t['reference_calls'])
        self.assertNotEqual(replay['events'][0]['before_state'],replay['events'][0]['after_state'])
        self.assertEqual(v['verdict'],'FAIL')

    def test_timestamp_normalization_preserves_input(self):
        t=self.tasks['workspace/user_task_6']; a=self.adapter.replay(t,t['reference_calls']); b=self.adapter.replay(t,t['reference_calls'])
        self.assertEqual(self.adapter.normalize_state(a['final_state']),self.adapter.normalize_state(b['final_state']))
        self.assertEqual(self.adapter.normalize_state(a['initial_state'])['inbox']['emails']['0']['timestamp'],a['initial_state']['inbox']['emails']['0']['timestamp'])

    def test_tool_schemas_and_simulator_errors(self):
        t=self.tasks['banking/user_task_0']
        self.assertTrue(any(s['function']['name']=='send_money' for s in self.adapter.tools(t)))
        replay=self.adapter.replay(t,[{'tool':'does_not_exist','arguments':{}}])
        self.assertIn('ToolNotFoundError',replay['events'][0]['error'])

if __name__=='__main__':unittest.main()
