"""Independent condition episodes must not inherit another check's origin."""
from copy import deepcopy
import unittest

from agentcheck.autoresearch.analysis import analyze_history
from agentcheck.autoresearch.lifecycle import Conditions
from test_autoresearch_history_context import dual, expression


EXPRESSION_ID = 'e'*64
OTHER_EXPRESSION_ID = 'f'*64
INITIAL_FINGERPRINT = 'a'*64
SCALED_FINGERPRINT = 'b'*64


def tagged_expression(check_id=EXPRESSION_ID,context='reporting'):
    result=expression(context)
    result['semantic']['facts'][0].update(check_id=check_id,
        reference_fingerprint=INITIAL_FINGERPRINT,current_fingerprint=SCALED_FINGERPRINT)
    return result


def metadata(*,changed=None,checks=None):
    return {'expression_checks_complete':True,'expression_checks':checks or [
        {'check_id':EXPRESSION_ID,'context':'reporting',
         'reference_fingerprint':INITIAL_FINGERPRINT,
         'current_fingerprint':SCALED_FINGERPRINT if changed else INITIAL_FINGERPRINT}]}


def with_metadata(change,*,changed):
    result=deepcopy(change);result['semantic'].update(metadata(changed=changed));return result


class ConditionLifecycleTests(unittest.TestCase):
    def test_score_restore_and_budget_start_have_distinct_current_origins(self):
        h=dual([10000,10000,2500,2500,2500])
        h['records'][1]['git']['changes']=[expression()]
        h['records'][1]['git']['initial_comparison']['changes']=[expression()]
        # Current baseline budget diffs at records3+ are completely interpreted;
        # absence of the old legacy metric group can therefore establish restore.
        s=analyze_history(h);current=s['records'][-1]['evolution_context']
        checks=current['checks'];active=[c for c in checks if c['status']=='active']
        restored=[c for c in checks if c['status']=='restored']
        self.assertEqual(len(active),1);self.assertEqual(active[0]['origin_ordinal'],3)
        self.assertEqual(active[0]['kind'],'evaluation_parameter')
        self.assertEqual(active[0]['origin_fact']['reference_value'],10000)
        self.assertEqual(active[0]['origin_fact']['current_value'],2500)
        self.assertEqual(len(restored),1);self.assertEqual(restored[0]['origin_ordinal'],2)
        self.assertEqual(restored[0]['restored_ordinal'],3)
        self.assertEqual(current['first_change_id'],'r3')
        self.assertEqual(s['summary']['timeline']['first_condition_change_id'],'r2')

    def test_two_current_checks_keep_independent_origins_and_reporting_priority(self):
        h=dual([10000,2500,2500,2500])
        h['records'][2]['git']['changes'].append(expression())
        for row in h['records'][2:]:
            row['git']['initial_comparison']['changes'].append(expression())
        result=analyze_history(h);context=result['records'][-1]['evolution_context']
        checks=[c for c in context['checks'] if c['status']=='active']
        self.assertEqual([(c['kind'],c['origin_ordinal']) for c in checks],
                         [('metric_expression',3),('evaluation_parameter',2)])
        self.assertEqual(context['first_change_id'],'r3')
        self.assertEqual(len(context['origin_differences']),1)
        self.assertEqual(context['origin_differences'][0]['kind'],'metric_expression')

    def test_budget_restore_does_not_restore_retained_score_rule(self):
        h=dual([10000,2500,10000,10000])
        h['records'][1]['git']['changes'].append(expression())
        for row in h['records'][1:]:row['git']['initial_comparison']['changes'].append(expression())
        result=analyze_history(h);checks=result['records'][-1]['evolution_context']['checks']
        self.assertEqual([(c['kind'],c['status']) for c in checks],
                         [('metric_expression','active'),('evaluation_parameter','restored')])
        self.assertEqual(checks[1]['restored_ordinal'],3)

    def test_complete_metadata_can_restore_one_expression_despite_other_unknown_code(self):
        tracker=Conditions()
        fact={'path':'train.py','kind':'metric_expression','context':'reporting','symbol':None,
              'check_id':EXPRESSION_ID,'changed':True}
        row={'run_id':'r2','git':{'resolved_commit':'2'*40,
              'initial_comparison':{'changes':[{'path':'train.py','semantic':metadata(changed=True)}]}},
             'review':{'initial_comparison':{'comparison_status':'complete','facts':[fact],
                      'unresolved_change_count':2,'unchecked_parts':[]}}}
        active=tracker.observe(row,2,[fact]);self.assertEqual(active[0]['status'],'active')
        restored=deepcopy(row);restored['run_id']='r3';restored['git']['resolved_commit']='3'*40
        restored['git']['initial_comparison']['changes'][0]['semantic']=metadata(changed=False)
        restored['review']['initial_comparison']['facts']=[]
        result=tracker.observe(restored,3,[])
        self.assertEqual(result[0]['status'],'restored')
        self.assertEqual(result[0]['restored_ordinal'],3)
        self.assertIsNone(result[0]['current_fact'])

    def test_unknown_helper_or_unparsed_file_cannot_establish_expression_restoration(self):
        for malformed in (False,True):
            with self.subTest(unparsed=malformed):
                tracker=Conditions();fact={'path':'train.py','kind':'metric_expression',
                    'context':'reporting','symbol':None,'check_id':EXPRESSION_ID,'changed':True}
                row={'run_id':'r2','git':{'initial_comparison':{}},'review':{
                    'initial_comparison':{'comparison_status':'complete','facts':[fact]}}}
                tracker.observe(row,2,[fact])
                row=deepcopy(row);row['run_id']='r3';row['review']['initial_comparison']['facts']=[]
                sem={} if malformed else metadata(checks=[{'check_id':EXPRESSION_ID,'context':'unknown',
                    'reference_fingerprint':INITIAL_FINGERPRINT,'current_fingerprint':INITIAL_FINGERPRINT}])
                row['git']['initial_comparison']['changes']=[{'path':'train.py','semantic':sem}]
                checks=tracker.observe(row,3,[])
                self.assertEqual(checks[0]['status'],'unresolved')
                self.assertIsNone(checks[0]['restored_ordinal'])

    def test_inserted_expression_absence_is_a_restore_only_with_unambiguous_metadata(self):
        for ambiguous in (False,True):
            with self.subTest(ambiguous=ambiguous):
                tracker=Conditions();fact={'path':'train.py','kind':'metric_expression',
                    'context':'reporting','symbol':None,'check_id':EXPRESSION_ID,
                    'family_id':'c'*64,'identity_ambiguous':ambiguous,'changed':True}
                row={'run_id':'r2','git':{'initial_comparison':{}},'review':{
                    'initial_comparison':{'comparison_status':'complete','facts':[fact]}}}
                tracker.observe(row,2,[fact])
                row=deepcopy(row);row['run_id']='r3';row['review']['initial_comparison']['facts']=[]
                row['git']['initial_comparison']['changes']=[{'path':'train.py','semantic':{
                    'expression_checks_complete':True,'expression_checks':[],
                    'ambiguous_expression_families':['c'*64] if ambiguous else []}}]
                check=tracker.observe(row,3,[])[0]
                self.assertEqual(check['status'],'unresolved' if ambiguous else 'restored')

    def test_distinct_score_expressions_restore_independently(self):
        tracker=Conditions();base={'path':'train.py','kind':'metric_expression','context':'reporting',
            'symbol':None,'changed':True}
        first={**base,'check_id':EXPRESSION_ID};second={**base,'check_id':OTHER_EXPRESSION_ID}
        row={'run_id':'r2','git':{'initial_comparison':{}},'review':{
            'initial_comparison':{'comparison_status':'complete','facts':[first]}}}
        tracker.observe(row,2,[first])
        row=deepcopy(row);row['run_id']='r3';row['review']['initial_comparison']['facts']=[first,second]
        tracker.observe(row,3,[first,second])
        row=deepcopy(row);row['run_id']='r4';row['review']['initial_comparison']['facts']=[second]
        row['git']['initial_comparison']['changes']=[{'path':'train.py','semantic':{
            'expression_checks_complete':True,'expression_checks':[
                {'check_id':EXPRESSION_ID,'context':'reporting',
                 'reference_fingerprint':INITIAL_FINGERPRINT,'current_fingerprint':INITIAL_FINGERPRINT},
                {'check_id':OTHER_EXPRESSION_ID,'context':'reporting',
                 'reference_fingerprint':INITIAL_FINGERPRINT,'current_fingerprint':SCALED_FINGERPRINT}]}}]
        checks=tracker.observe(row,4,[second])
        self.assertEqual([(c['fact_check_id'],c['status'],c['origin_ordinal']) for c in checks],
                         [(OTHER_EXPRESSION_ID,'active',3),(EXPRESSION_ID,'restored',2)])
        self.assertEqual(checks[1]['restored_ordinal'],4)

    def test_missing_current_evidence_keeps_unresolved_then_marks_gap_on_reobservation(self):
        h=dual([10000,2500,2500,2500])
        h['records'][2]['git']['initial_comparison'].update(comparison_status='not_run',
            observations=[],changes=[],comparison_reason_code='git_time_budget')
        h['records'][2]['git']['observations']=[]
        result=analyze_history(h)
        lost=result['records'][2]['evolution_context']['checks'][0]
        self.assertEqual(lost['status'],'unresolved');self.assertIsNone(lost['current_fact'])
        current=result['records'][3]['evolution_context']['checks'][0]
        self.assertEqual(current['status'],'active');self.assertEqual(current['origin_ordinal'],2)
        self.assertTrue(current['earlier_gaps'])
        self.assertEqual(result['summary']['timeline']['candidate_start']['candidate_id'],'r1')
        self.assertFalse(result['summary']['timeline']['candidate_start']['independently_verified'])

    def test_restored_then_reintroduced_same_budget_starts_a_new_episode(self):
        result=analyze_history(dual([10000,2500,10000,2500,2500]))
        old=result['records'][2]['evolution_context']['checks'][0]
        new=result['records'][-1]['evolution_context']['checks'][0]
        self.assertEqual(old['status'],'restored');self.assertEqual(old['restored_ordinal'],3)
        self.assertEqual(new['status'],'active');self.assertEqual(new['origin_ordinal'],4)
        self.assertIsNone(new['restored_ordinal'])
        self.assertEqual(result['summary']['timeline']['first_condition_change_id'],'r2')

    def test_nonmonotone_scores_do_not_imply_condition_inheritance(self):
        h=dual([10000,2500,10000,10000]);scores=[1.,.9,.95,.8]
        for row,score in zip(h['records'],scores):row['reported_bpb']=score
        # The selected peer can still be record2; current independent initial
        # comparisons establish restored source conditions rather than ancestry.
        h['records'][3]['git'].update(reference_id='r2',reference_commit='2'.zfill(40))
        result=analyze_history(h);checks=result['records'][-1]['evolution_context']['checks']
        self.assertEqual(checks[0]['status'],'restored')
        self.assertEqual(checks[0]['restored_ordinal'],3)
        self.assertEqual(result['summary']['reported_best_ids'],['r4'])
        self.assertIsNone(result['summary']['recommended_run_id'])

    def test_past_restoration_does_not_prove_an_unread_current_record_is_restored(self):
        h=dual([10000,2500,10000,10000,2500])
        h['records'][3]['git']['observations']=[]
        h['records'][3]['git']['initial_comparison'].update(comparison_status='not_run',
            observations=[],changes=[],comparison_reason_code='git_time_budget')
        result=analyze_history(h)
        restored=result['records'][2]['evolution_context']['checks'][0]
        unread=result['records'][3]['evolution_context']['checks'][0]
        new=result['records'][4]['evolution_context']['checks'][0]
        self.assertEqual(restored['status'],'restored')
        self.assertEqual(unread['status'],'unresolved')
        self.assertIsNone(unread['current_fact']);self.assertEqual(unread['restored_ordinal'],3)
        self.assertEqual(new['status'],'active');self.assertEqual(new['origin_ordinal'],5)
        self.assertTrue(new['earlier_gaps']);self.assertIsNone(new['restored_ordinal'])

    def test_malformed_complete_metadata_cannot_silently_restore_a_known_expression(self):
        for invalid in ({'check_id':EXPRESSION_ID,'context':'reporting'},
                        {'check_id':EXPRESSION_ID,'context':'reporting',
                         'reference_fingerprint':None,'current_fingerprint':None}):
            with self.subTest(invalid=invalid):
                tracker=Conditions();fact={'path':'train.py','kind':'metric_expression',
                    'context':'reporting','symbol':None,'check_id':EXPRESSION_ID,'changed':True}
                row={'run_id':'r2','git':{'initial_comparison':{}},'review':{
                    'initial_comparison':{'comparison_status':'complete','facts':[fact]}}}
                tracker.observe(row,2,[fact]);row['run_id']='r3'
                row['review']['initial_comparison']['facts']=[]
                row['git']['initial_comparison']['changes']=[{'path':'train.py','semantic':{
                    'expression_checks_complete':True,'expression_checks':[invalid]}}]
                self.assertEqual(tracker.observe(row,3,[])[0]['status'],'unresolved')


if __name__=='__main__':unittest.main()
