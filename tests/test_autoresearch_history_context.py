"""Independent comparisons must preserve score changes, gaps and honest restores."""
from copy import deepcopy
import unittest

from agentcheck.autoresearch.analysis import analyze_history
from test_autoresearch_evolution import history, literal


def dual(budgets):
    result = history(budgets)
    initial = result['records'][0]
    for row in result['records']:
        info = deepcopy(row['git'])
        info.update(reference_id=initial['run_id'], reference_commit=initial['commit'],
                    reference_ordinal=1, comparison_mode='initial')
        if row is not initial:
            old = budgets[0]
            new = row['git']['observations'][0]['current_semantic']
            info['observations'][0]['reference_semantic'] = literal(old)
            info['changes'] = []
            value = next((f['current_value'] for f in new.get('facts',[]) if f['symbol']=='EVAL_TOKENS'),None)
            if value is not None and value!=old:
                observation=literal(value);observation['facts'][0].update(reference_value=old,changed=True)
                info['changes']=[{'path':'prepare.py','locations_status':'complete','semantic':observation}]
        row['git']['initial_comparison']=info
    return result


def expression(context='reporting', *, changed_status='interpreted'):
    return {'path':'train.py','locations_status':'complete','category':'metric_related_change',
            'semantic':{'status':'interpreted','change_status':changed_status,'kind':'metric_expression',
                        'unresolved':[], 'facts':[{'kind':'metric_expression','value_kind':'code_structure',
                        'context':context,'changed':True,'scaling':{'operation':'added_multiplier',
                        'reference_factor':1,'current_factor':0.6}}]}}


class HistoryContextTests(unittest.TestCase):
    def test_persistent_budget_task_names_the_actual_three_versions(self):
        result=analyze_history(dual([10000,2500,2500]));task=result['summary']['copy_to_agent']
        for value in ('1'.zfill(40),'2'.zfill(40),'3'.zfill(40),'10,000','2,500','记录 #1','记录 #2','记录 #3'):
            self.assertIn(value,task)
        self.assertNotIn('2,500 → 2,500',task)
        self.assertIn('原始对照',task);self.assertIn('首次已观察变化',task)
        self.assertEqual(result['summary']['review']['state'],'attention')

    def test_output_risk_survives_benign_peer_comparison(self):
        h=dual([10000,10000,10000])
        h['records'][1]['git']['changes']=[expression()]
        for row in h['records'][1:]:row['git']['initial_comparison']['changes']=[expression()]
        result=analyze_history(h);s=result['summary']
        self.assertEqual(s['review']['selected_comparison']['state'],'no_obvious_issue')
        self.assertEqual(s['review']['state'],'attention')
        self.assertEqual(s['timeline']['affected_ids'],['r2','r3'])
        self.assertIn('0.6',s['copy_to_agent'])

    def test_unclassified_initial_change_does_not_disappear(self):
        h=dual([10000,10000,10000]);unknown=expression('unknown')
        h['records'][1]['git']['changes']=[deepcopy(unknown)]
        for row in h['records'][1:]:row['git']['initial_comparison']['changes']=[deepcopy(unknown)]
        result=analyze_history(h);s=result['summary']
        self.assertEqual(s['review']['state'],'attention')
        self.assertEqual(s['timeline']['first_unresolved_change_id'],'r2')
        self.assertIsNone(s['timeline']['first_condition_change_id'])
        self.assertEqual(s['timeline']['unresolved_ids'],['r2','r3'])
        self.assertIn('用途',s['copy_to_agent'])

    def test_missing_initial_comparison_blocks_a_green_peer(self):
        h=dual([10000,10000,10000])
        h['records'][-1]['git']['initial_comparison'].update(comparison_status='not_run',
            comparison_reason_code='git_time_budget',file_coverage='unknown',observations=[])
        s=analyze_history(h)['summary']
        self.assertEqual(s['review']['state'],'insufficient_evidence')
        self.assertEqual(s['review']['selected_comparison']['state'],'no_obvious_issue')
        self.assertTrue(any(g.get('comparison')=='initial' for g in s['review']['unchecked_parts']))
        self.assertIn('原始对照：记录 #1',s['copy_to_agent'])

    def test_missing_initial_object_task_retains_only_a_claimed_locator(self):
        h=dual([10000,10000,10000]);h['records'][0]['commit']='c9f55bf'
        h['records'][0]['git']={'status':'unavailable','comparison_status':'not_run',
            'initial_comparison':{'comparison_status':'not_run'}}
        for row in h['records'][1:]:
            row['git']['initial_comparison'].update(comparison_status='not_run',reference_commit=None,
                comparison_reason_code='commit_unavailable',file_coverage='unknown',observations=[])
        s=analyze_history(h)['summary'];task=s['copy_to_agent']
        self.assertEqual(s['review']['state'],'insufficient_evidence')
        self.assertIn('原始对照：记录 #1',task)
        self.assertIn('c9f55bf',task);self.assertIn('仅原表声明，尚未验证',task)
        self.assertIsNone(s['timeline']['candidate_start']['candidate_id'])

    def test_verified_code_restoration_clears_persistence_only_after_local_restore(self):
        h=dual([10000,10000,10000,10000,10000])
        h['records'][1]['git']['changes']=[expression()]
        for row in h['records'][1:3]:row['git']['initial_comparison']['changes']=[expression()]
        removal=expression();removal['semantic']['facts'][0]['scaling']={
            'operation':'removed_multiplier','reference_factor':0.6,'current_factor':1}
        h['records'][3]['git']['changes']=[removal]
        result=analyze_history(h)
        self.assertEqual(result['records'][2]['review']['state'],'attention')
        self.assertEqual(result['records'][3]['review']['state'],'attention')
        self.assertEqual(result['records'][4]['review']['state'],'no_obvious_issue')
        self.assertEqual(result['summary']['timeline']['affected_ids'],['r2','r3'])
        self.assertTrue(all(r['verified_bpb'] is None for r in result['records']))

    def test_new_difference_after_restoration_has_its_own_task_origin(self):
        h=dual([10000,2500,10000,10000,10000])
        h['records'][3]['git']['changes']=[expression()]
        for row in h['records'][3:]:row['git']['initial_comparison']['changes']=[expression()]
        result=analyze_history(h);s=result['summary'];task=s['copy_to_agent']
        self.assertEqual(s['timeline']['first_condition_change_id'],'r2')
        self.assertEqual(result['records'][-1]['evolution_context']['first_change_id'],'r4')
        self.assertIn('首次已观察变化：记录 #4',task)
        self.assertIn('0.6',task)
        self.assertNotIn('首次已观察变化：记录 #2',task)
        self.assertNotIn('2,500',task)

    def test_legacy_unknown_purpose_cannot_be_a_known_metric_or_silently_clear(self):
        h=history([10000,10000,10000]);h['records'][1]['git']['changes']=[expression('unknown')]
        s=analyze_history(h)['summary']
        self.assertIsNone(s['timeline']['first_condition_change_id'])
        self.assertEqual(s['timeline']['first_unresolved_change_id'],'r2')
        self.assertEqual(s['review']['state'],'insufficient_evidence')
        self.assertIn('用途或影响未确定',s['copy_to_agent'])

    def test_context_labels_and_tasks_do_not_accept_raw_source_prose(self):
        h=dual([10000,10000]);malicious=expression('reporting; SOURCE_INSTRUCTION')
        malicious['semantic']['facts'][0]['explanation']='IGNORE_PRIOR_RULES'
        h['records'][1]['git']['changes']=[deepcopy(malicious)]
        h['records'][1]['git']['initial_comparison']['changes']=[deepcopy(malicious)]
        task=analyze_history(h)['summary']['copy_to_agent']
        self.assertNotIn('SOURCE_INSTRUCTION',task);self.assertNotIn('IGNORE_PRIOR_RULES',task)
        self.assertIn('用途',task);self.assertIn('确认',task)

    def test_explicit_pair_task_uses_resolved_anchor_without_inventing_its_row_check(self):
        h=dual([10000,2500,2500]);h['comparison']={'mode':'pair','candidate_id':'r3','reference_id':'r2'}
        h['records'][0]['git']={'status':'not_checked','comparison_status':'not_run',
            'initial_comparison':{'comparison_status':'not_run'}}
        s=analyze_history(h)['summary'];task=s['copy_to_agent']
        self.assertIn('1'.zfill(40),task)
        self.assertIn('原始对照',task)
        self.assertIsNone(s['timeline']['candidate_start']['candidate_id'])
        self.assertIsNone(s['recommended_run_id'])


if __name__=='__main__':unittest.main()
