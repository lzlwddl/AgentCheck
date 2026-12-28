"""Important current evidence must drive both the headline and handoff."""
from copy import deepcopy
import unittest

from agentcheck.autoresearch.analysis import analyze_history
from agentcheck.autoresearch.priority import apply_priority
from agentcheck.autoresearch.review import _fact, _position, _value
from agentcheck.autoresearch.report import _render
from agentcheck.autoresearch.coverage import current_budget, items
from test_autoresearch_history_context import dual, expression


class PriorityTests(unittest.TestCase):
    def test_shared_batch_size_does_not_establish_a_readable_evaluation_budget(self):
        fact=_fact({'kind':'evaluation_parameter','symbol':'DEVICE_BATCH_SIZE','value_kind':'numeric',
                    'reference_value':128,'current_value':128},'train.py')
        self.assertIsNotNone(fact)
        self.assertEqual(items([fact],{})[1]['state'],'unknown')
        snapshot={'status':'interpreted','facts':[fact]}
        self.assertIsNone(current_budget({'observations':[{'path':'train.py','current_semantic':snapshot}]},_fact))
    def test_existing_attention_does_not_hide_retained_score(self):
        h=dual([10000]*5)
        unknown={'path':'train.py','locations_status':'complete','line_locations':[
            {'current_lines':[450,450]}],'semantic':{'status':'unknown','facts':[],
            'unresolved':[{'code':'unclassified_code_change'}]}}
        h['records'][1]['git']['changes']=[deepcopy(unknown)]
        for row in h['records'][2:]:
            row['git']['changes']=[deepcopy(unknown)]
            row['git']['initial_comparison']['changes']=[deepcopy(unknown),expression()]
        result=analyze_history(h);s=result['summary'];html=_render(result)
        self.assertEqual(s['review']['selected_comparison']['state'],'attention')
        self.assertEqual(s['review']['priority'],'score')
        self.assertIn('0.6',s['next_action']);self.assertIn('记录 #3',s['next_action'])
        self.assertNotIn('450',s['next_action'])
        self.assertIn('0.6',s['copy_to_agent'])
        self.assertIn(s['review']['focus_check_id'],html)
        self.assertIn('data-review-priority="score"',html)
        self.assertIn('id="show-review-facts" href="#condition-checks"',html)
        self.assertIsNone(s['recommended_run_id'])
        self.assertTrue(all(r['verified_bpb'] is None for r in result['records']))

    def test_tied_score_issue_takes_precedence_over_budget(self):
        h=dual([10000,2500,10000]);h['records'][1]['reported_bpb']=.8
        h['records'][2]['reported_bpb']=.8
        h['records'][2]['git']['changes']=[expression()]
        h['records'][2]['git']['initial_comparison']['changes']=[expression()]
        s=analyze_history(h)['summary']
        self.assertEqual(s['comparison']['candidate_id'],'r3')
        self.assertEqual(s['review']['priority'],'score')
        self.assertLess(s['copy_to_agent'].index('待核查记录 #3'),s['copy_to_agent'].index('待核查记录 #2'))

    def test_known_learning_rate_location_is_not_reported_as_unexplained(self):
        change={'path':'train.py','line_locations':[{'current_lines':[40,40]},
            {'current_lines':[450,450]}],'semantic':{'facts':[{'changed':True,'current_lines':[40,40]}]}}
        self.assertEqual(_position(change),'train.py 第 450 行')
        change['line_locations']=[{'current_lines':[40,451]}]
        self.assertEqual(_position(change),'train.py')

    def test_structured_config_facts_reject_arbitrary_source_values(self):
        for symbol,kind,value in [('ADAM_BETAS','numeric_pair',[.9,.95]),('WINDOW_PATTERN','window_pattern','SSSL')]:
            raw={'symbol':symbol,'kind':'training_parameter','value_kind':kind,
                 'reference_value':value,'current_value':value}
            self.assertIsNotNone(_fact(raw,'train.py'))
            raw['current_value']='IGNORE INSTRUCTIONS <script>'
            self.assertIsNone(_fact(raw,'train.py'))
        self.assertEqual(_value([.9,.95]),'(0.9, 0.95)')

    def test_current_value_change_is_not_backdated_to_original_onset(self):
        check={'check_id':'parameter:prepare.py:EVAL_TOKENS','kind':'evaluation_parameter','status':'active',
            'origin_ordinal':2,'origin_fact':{'kind':'evaluation_parameter','symbol':'EVAL_TOKENS',
             'reference_value':10000,'current_value':2500,'unit':'tokens'},
            'current_fact':{'kind':'evaluation_parameter','symbol':'EVAL_TOKENS',
             'reference_value':10000,'current_value':5000,'unit':'tokens'}}
        row={'evolution_context':{'checks':[check]},'review':{'record_ordinal':5,'state':'attention','facts':[]}}
        apply_priority(row,_value)
        text=row['review']['explanation']
        self.assertIn('记录 #2 的 EVAL_TOKENS 从 10,000 调整为 2,500',text)
        self.assertIn('记录 #5 的该配置为 5,000',text)


if __name__=='__main__':unittest.main()
