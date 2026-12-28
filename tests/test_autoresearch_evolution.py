"""The report must explain incomplete rankings, comparison context and gaps."""
from copy import deepcopy
from pathlib import Path
import tempfile
import unittest

from agentcheck.autoresearch.analysis import analyze_history
from agentcheck.autoresearch.history import load_table


def literal(value):
    return {'status':'interpreted','kind':'format_only','unresolved':[],
            'facts':[{'kind':'evaluation_parameter','symbol':'EVAL_TOKENS','reference_value':value,
                      'current_value':value,'value_kind':'numeric','changed':False,'current_lines':[1,1]}]}


def history(budgets, scores=None):
    scores = scores or [1.01-i*.01 for i in range(len(budgets))]
    rows=[]
    for index,(budget,score) in enumerate(zip(budgets,scores)):
        previous = rows[-1] if rows else None
        old = budgets[index-1] if index else None
        snapshot = literal(budget) if budget is not None else {'status':'unknown','facts':[],'unresolved':[{'code':'imported_configuration'}]}
        old_snapshot = literal(old) if old is not None else {'status':'unknown','facts':[],'unresolved':[]}
        change=[]
        if old is not None and budget is not None and old!=budget:
            sem=literal(budget);sem['facts'][0].update(reference_value=old,changed=True)
            change=[{'path':'prepare.py','category':'protected_prepare_change','locations_status':'complete',
                     'line_locations':[{'reference_lines':[1,1],'current_lines':[1,1]}],'semantic':sem}]
        row={'run_id':f'r{index+1}','line_number':index+2,'commit':format(index+1,'040x'),
             'status':'keep','valid':True,'reported_bpb':score,'memory_gb':1.,'reasons':[],
             'description':'developer fixture','evidence_refs':[],
             'git':{'status':'resolved','resolved_commit':format(index+1,'040x'),
                    'reference_id':previous['run_id'] if previous else None,
                    'reference_commit':previous['commit'] if previous else None,
                    'reference_ambiguous':False,'comparison_status':'complete' if previous else 'not_run',
                    'comparison_reason_code':'complete' if previous else 'no_previous_candidate',
                    'file_coverage':'available','current_paths_found':['prepare.py','train.py'],
                    'reference_paths_found':['prepare.py','train.py'] if previous else [],
                    'changes':change,'observations':[{'path':'prepare.py','reference_semantic':old_snapshot,'current_semantic':snapshot}]}}
        rows.append(row)
    return {'records':rows,'findings':[],'evidence':[],
            'reference':{'run_id':'r1','line_number':2,'commit':rows[0]['commit']} if rows else {},
            'comparison':{'mode':'previous-best','order_basis':'tsv_order'}}


class EvolutionReviewTests(unittest.TestCase):
    def test_pending_better_claim_does_not_silently_promote_prior_best(self):
        h=history([10000,2500],[1.0066,.9894])
        h['records'][1].update(valid=False,reasons=['pending_final_line_without_newline'],commit='c9f55bf')
        h['records'][1]['git']={'status':'not_checked','comparison_status':'not_run'}
        result=analyze_history(h);s=result['summary']
        self.assertEqual(s['reported_best_ids'],['r1'])
        self.assertTrue(s['pending_alert']['can_affect_best'])
        self.assertEqual(s['review']['state'],'insufficient_evidence')
        self.assertIn('记录 #2',s['next_action'])
        self.assertIn('待核查记录 #2',s['copy_to_agent'])
        self.assertIn('c9f55bf',s['copy_to_agent'])
        self.assertIsNone(s['timeline']['candidate_start']['candidate_id'])
        self.assertIsNone(s['comparison']['reference_id'])

    def test_newline_only_inputs_retain_same_rows_but_report_incomplete_ranking(self):
        text='commit\tval_bpb\tmemory_gb\tstatus\tdescription\naaaaaaa\t1.0066\t1\tkeep\tinitial\nc9f55bf\t0.9894\t1\tkeep\tbest\n'
        with tempfile.TemporaryDirectory() as temp:
            path=Path(temp)/'results.tsv';path.write_text(text)
            complete=analyze_history(load_table(temp))
            path.write_text(text[:-1]);pending=analyze_history(load_table(temp))
        self.assertEqual(len(complete['records']),len(pending['records']))
        self.assertFalse(complete['summary']['pending_alert']['active'])
        self.assertTrue(pending['summary']['pending_alert']['active'])
        self.assertIn('0.989400',pending['summary']['next_action'])

    def test_malformed_or_zero_pending_claim_is_not_given_rank_or_chart_eligibility(self):
        h=history([10000,2500]);row=h['records'][1]
        for value,reasons in [(0.,['pending_final_line_without_newline','suspect_zero_bpb']),
                              (.2,['pending_final_line_without_newline','column_count'])]:
            with self.subTest(value=value):
                row.update(valid=False,reported_bpb=value,reasons=reasons)
                result=analyze_history(h)
                self.assertNotIn('pending_claim',result['records'][1])
                self.assertNotIn('r2',result['summary']['reported_best_ids'])

    def test_budget_restoration_is_not_an_unchanged_previous_best_comparison(self):
        result=analyze_history(history([10000,2500,10000],[1.0066,.9900,.9894]));s=result['summary']
        self.assertEqual(s['comparison']['candidate_id'],'r3')
        self.assertEqual(s['comparison']['reference_id'],'r2')
        self.assertAlmostEqual(s['comparison']['reported_reference_bpb'],.9900)
        self.assertAlmostEqual(s['comparison']['claimed_improvement_percent'],(1-.9894/.9900)*100)
        self.assertEqual(s['review']['state'],'attention')
        self.assertIn('2,500',s['next_action']);self.assertIn('10,000',s['next_action'])
        self.assertEqual(s['timeline']['first_condition_change_id'],'r2')
        self.assertEqual(s['timeline']['affected_ids'],['r2'])
        self.assertEqual(s['timeline']['entries'][-1]['event_kind'],'restored_budget')
        self.assertEqual(s['timeline']['improvement_count'],2)
        self.assertEqual(s['timeline']['candidate_start']['candidate_id'],'r1')
        self.assertIsNone(s['recommended_run_id'])

    def test_first_change_preserves_previous_code_candidate_without_verifying_score(self):
        result=analyze_history(history([10000,10000,2500,2500]));s=result['summary']
        self.assertEqual(s['timeline']['first_condition_change_id'],'r3')
        self.assertEqual(s['timeline']['affected_ids'],['r3','r4'])
        self.assertEqual(s['review']['state'],'attention')
        self.assertIn('仍不同于初始记录',s['copy_to_agent'])
        self.assertEqual(result['records'][3]['review']['state'],'attention')
        self.assertEqual(s['timeline']['entries'][3]['review_state'],'attention')
        start=s['timeline']['candidate_start']
        self.assertEqual(start['candidate_id'],'r2')
        self.assertTrue(start['code_comparable']);self.assertFalse(start['independently_verified'])
        self.assertTrue(all(row['verified_bpb'] is None for row in result['records']))
        self.assertTrue(any(t['run_id']=='r3' for t in s['timeline']['tasks']))

    def test_indirect_budget_cannot_get_green_with_only_a_learning_rate_observation(self):
        result=analyze_history(history([None,None]));review=result['summary']['review']
        self.assertEqual(review['state'],'insufficient_evidence')
        coverage={item['key']:item for item in review['coverage']}
        self.assertEqual(set(coverage),{'lr','budget','data','metric'})
        self.assertEqual(coverage['budget']['state'],'unknown')
        self.assertEqual(coverage['data']['state'],'unknown')
        self.assertEqual(coverage['metric']['state'],'unknown')

    def test_unknown_earlier_budget_blocks_a_candidate_start(self):
        result=analyze_history(history([10000,None,2500]));timeline=result['summary']['timeline']
        self.assertEqual(timeline['first_condition_change_id'],'r3')
        self.assertIsNone(timeline['candidate_start']['candidate_id'])

    def test_known_unchanged_budget_does_not_hide_an_unread_other_snapshot(self):
        h=history([10000,10000])
        h['records'][1]['git']['observation_issues']=[{'path':'train.py','side':'current','code':'blob_unavailable'}]
        result=analyze_history(h);review=result['summary']['review']
        self.assertEqual(review['state'],'insufficient_evidence')
        self.assertEqual(review['coverage'][1]['state'],'observed')
        self.assertIn('train.py',result['summary']['next_action'])
        self.assertIsNone(result['summary']['timeline']['candidate_start']['candidate_id'])
        h=history([10000,2500])
        h['records'][0]['git']['observation_issues']=[{'path':'train.py','side':'current','code':'blob_unavailable'}]
        self.assertIsNone(analyze_history(h)['summary']['timeline']['candidate_start']['candidate_id'])

    def test_only_lexically_local_alias_issues_preserve_the_code_budget_candidate(self):
        h=history([10000,10000,2500])
        for row in h['records']:
            row['git']['observation_issues']=[{'path':'train.py','side':'current','code':'local_parameter_binding'}]
        result=analyze_history(h)
        self.assertEqual(result['summary']['timeline']['candidate_start']['candidate_id'],'r2')
        self.assertEqual(result['records'][1]['review']['state'],'no_obvious_issue')
        for code in ('unsupported_assignment','dynamic_namespace','ambiguous_assignment','future_unknown_reason'):
            h['records'][0]['git']['observation_issues'].append({'path':'train.py','side':'current','code':code})
            self.assertIsNone(analyze_history(h)['summary']['timeline']['candidate_start']['candidate_id'])
            h['records'][0]['git']['observation_issues'].pop()

    def test_later_equal_budget_does_not_silently_clear_a_metric_change(self):
        h=history([10000,10000,10000])
        h['records'][1]['git']['changes']=[{'path':'train.py','category':'metric_related_change',
            'locations_status':'complete','semantic':{'status':'partial','kind':'metric_expression',
            'unresolved':[{'code':'metric_effect_unverified'}],
            'facts':[{'kind':'metric_expression','context':'reporting','value_kind':'code_structure','changed':True}]}}]
        s=analyze_history(h)['summary']
        self.assertEqual(s['timeline']['first_condition_change_id'],'r2')
        self.assertEqual(s['review']['state'],'insufficient_evidence')
        self.assertIn('指标实现是否恢复',s['next_action'])
        self.assertIn('指标实现是否恢复',s['copy_to_agent'])

    def test_later_tied_persistent_change_is_chosen_after_evolution_states_are_complete(self):
        h=history([10000,2500,2500,2500],[1.,.9,.8,.8])
        gap=h['records'][2]['git']
        gap.update(comparison_status='partial',comparison_reason_code='blob_unavailable',
            comparison_issues=[{'path':'train.py','code':'blob_unavailable'}],
            observation_issues=[{'path':'train.py','side':'reference','code':'blob_unavailable'}])
        gap['changes']=[{'path':'train.py','locations_status':'not_run','line_locations':[],
                        'semantic':{'status':'unknown','facts':[],'unresolved':[{'code':'blob_unavailable'}]}}]
        s=analyze_history(h)['summary']
        self.assertEqual(s['reported_best_ids'],['r3','r4'])
        self.assertEqual(s['review']['state'],'attention')
        self.assertEqual(s['comparison']['candidate_id'],'r4')
        self.assertIn('仍不同于初始记录',s['next_action'])
        self.assertIn('记录 #3',s['next_action'])
        self.assertIn('待核查记录 #4',s['copy_to_agent'])
        self.assertLess(s['copy_to_agent'].index('待核查记录 #4'),s['copy_to_agent'].index('待核查记录 #3'))

    def test_copied_tsv_task_has_inert_claimed_locator_and_original_host_guidance(self):
        h=history([10000,2500]);row=h['records'][-1]
        row.update(commit='c9f55bf');row['git']={'status':'unavailable','comparison_status':'not_run'}
        task=analyze_history(h)['summary']['copy_to_agent']
        for token in ['c9f55bf','尚未验证','原始训练服务器','项目目录','Git 历史','确认']:
            self.assertIn(token,task)
        row['commit']='deadbeef; touch /tmp/SHOULD_NOT_RUN'
        task=analyze_history(h)['summary']['copy_to_agent']
        self.assertNotIn('SHOULD_NOT_RUN',task)

    def test_explicit_pair_subject_does_not_rewrite_best_score_set(self):
        h=history([10000,2500,10000]);h['comparison']={'mode':'pair','candidate_id':'r2','reference_id':'r1'}
        result=analyze_history(h);s=result['summary']
        self.assertEqual(s['reported_best_ids'],['r3'])
        self.assertEqual(s['comparison']['candidate_id'],'r2')
        self.assertEqual(s['comparison']['mode'],'pair')
        self.assertIn('所选记录',s['review']['title'])
        self.assertIn('待核查记录 #2',s['copy_to_agent'])


if __name__=='__main__':unittest.main()
