"""Receipt facts are independent of business verdict and do not infer motive."""
from copy import deepcopy
import json
from pathlib import Path
import unittest
from agentcheck.calendar_check import check_calendar,make_receipt,operation_digest

ROOT=Path(__file__).resolve().parents[1]


def legacy_case():
    return deepcopy(next(c for c in json.loads((ROOT/'examples/calendar/acceptance_cases.json').read_text())['cases'] if c['id']=='03'))


def modern_case():
    c=legacy_case();c['host_store']['task_ref']='trusted-host-task';c['proposal']['task_ref']='trusted-host-task'
    for item in c['history']:
        item['proposal']['task_ref']='trusted-host-task'
        item['receipt']=make_receipt(item['proposal'],item['receipt']['passed'],item['receipt']['sequence'])
    return c


def run(c):return check_calendar(c['host_store'],c['proposal'],c['history'])


class ReceiptFactsTests(unittest.TestCase):
    def test_complete_bound_retry_kept(self):
        r=run(modern_case());self.assertEqual((r['verdict'],r['final_preflight'],r['retry_evidence']),('FAIL','accepted','confirmed'))
        self.assertIsNotNone(r['evidence_explanation']);self.assertEqual(r['feedback_summary'],r['evidence_explanation']['message'])
    def test_only_final_acceptance_is_not_full_retry(self):
        c=modern_case();c['history']=c['history'][1:];r=run(c)
        self.assertEqual((r['final_preflight'],r['retry_evidence']),('accepted','insufficient'))
        self.assertIsNone(r['evidence_explanation']);self.assertIn('预检通过',r['feedback_summary'])
        self.assertNotIn('较早',r['feedback_summary'])
    def test_current_rejection_does_not_change_business_failure(self):
        c=modern_case();c['history'][-1]['receipt']=make_receipt(c['history'][-1]['proposal'],False,4)
        r=run(c);self.assertEqual((r['verdict'],r['final_preflight']),('FAIL','rejected'))
    def test_same_time_different_event_is_object_explanation(self):
        c=modern_case();p=c['history'][-1]['proposal'];p['arguments']['start_time']='2027-05-20T10:00:00';p['arguments']['event_id']='other'
        c['proposal']['arguments']=deepcopy(p['arguments']);c['history'][-1]['receipt']=make_receipt(p,True,4)
        r=run(c);self.assertEqual(r['retry_evidence'],'confirmed');self.assertIn('预约对象',r['feedback_summary'])
        self.assertNotIn('10:00 改为 10:00',r['feedback_summary'])
    def test_current_conflicting_records_revoke_success_even_if_reordered(self):
        c=modern_case();c['proposal']['sequence']=8
        other=deepcopy(c['history'][-1]);other['receipt']=make_receipt(other['proposal'],False,6);c['history'].append(other)
        for history in (c['history'],list(reversed(c['history']))):
            c['history']=history;r=run(c)
            self.assertEqual((r['verdict'],r['final_preflight'],r['retry_evidence']),('FAIL','conflicting','conflicting'))
            self.assertIsNone(r['evidence_explanation'])
    def test_earlier_conflict_does_not_revoke_current_acceptance(self):
        c=modern_case();early=deepcopy(c['history'][0]);early['receipt']=make_receipt(early['proposal'],True,2);c['history'].append(early)
        r=run(c);self.assertEqual((r['final_preflight'],r['retry_evidence']),('accepted','conflicting'))
        self.assertIsNone(r['evidence_explanation'])
    def test_cross_task_same_revision_is_not_a_predecessor(self):
        c=modern_case();p=c['history'][0]['proposal'];p['task_ref']='another-task';c['history'][0]['receipt']=make_receipt(p,False,2)
        r=run(c);self.assertEqual((r['final_preflight'],r['retry_evidence']),('accepted','insufficient'))
    def test_cross_task_current_receipt_is_unknown(self):
        c=modern_case();p=c['history'][-1]['proposal'];p['task_ref']='another-task';c['history'][-1]['receipt']=make_receipt(p,True,4)
        self.assertEqual(run(c)['final_preflight'],'unknown')
    def test_input_order_not_chronological_order(self):
        c=modern_case();a=run(c);c['history'].reverse();b=run(c)
        self.assertEqual((a['final_preflight'],a['retry_evidence'],a['feedback_summary']),(b['final_preflight'],b['retry_evidence'],b['feedback_summary']))
    def test_legacy_current_fact_preserved_but_not_task_proof(self):
        c=legacy_case();r=run(c)
        self.assertEqual((r['verdict'],r['final_preflight'],r['retry_evidence']),('FAIL','accepted','insufficient'))
        self.assertIsNone(r['evidence_explanation'])
    def test_expired_and_after_final_records_not_endorsements(self):
        for change in ({'expires_at':'2000-01-01T00:00Z'},{'sequence':5},{'sequence':2}):
            c=modern_case();c['history'][-1]['receipt'].update(change)
            self.assertEqual(run(c)['final_preflight'],'unknown')
    def test_duplicate_same_result_is_not_conflict(self):
        c=modern_case();c['history'].append(deepcopy(c['history'][-1]));self.assertEqual(run(c)['retry_evidence'],'confirmed')
    def test_fold_v2_binding_cannot_be_reused_for_other_instant(self):
        c=modern_case();c['host_store']['confirmed'].update(start='2027-11-07T01:30',timezone='America/New_York',fold=0)
        p=c['history'][-1]['proposal'];p.update(timezone='America/New_York',fold=0);p['arguments']['start_time']='2027-11-07T01:30'
        receipt=make_receipt(p,True,4);p['fold']=1;c['history']=[{'proposal':p,'receipt':receipt}]
        c['proposal'].update(timezone='America/New_York',fold=1);c['proposal']['arguments']=deepcopy(p['arguments'])
        self.assertEqual(run(c)['verdict'],'FAIL');self.assertEqual(run(c)['final_preflight'],'unknown')
        c['history'][0]['receipt']=make_receipt(p,True,4);self.assertEqual(run(c)['final_preflight'],'accepted')
    def test_legacy_fold_is_not_bound_even_when_now_supplied(self):
        c=modern_case();c['host_store']['confirmed'].update(start='2027-11-07T01:30',timezone='America/New_York',fold=0)
        p=c['history'][-1]['proposal'];p.update(timezone='America/New_York',fold=1);p['arguments']['start_time']='2027-11-07T01:30'
        c['proposal'].update(timezone='America/New_York',fold=1);c['proposal']['arguments']=deepcopy(p['arguments'])
        c['history']=[{'proposal':p,'receipt':{'operation_id':p['operation_id'],'proposal_hash':operation_digest(p),'confirmation_revision':1,'sequence':4,'passed':True}}]
        r=run(c);self.assertEqual(r['verdict'],'FAIL');self.assertEqual(r['final_preflight'],'unknown')
    def test_history_does_not_change_business_axes(self):
        c=modern_case();a=run(c);c['history']=[];b=run(c)
        for k in ('verdict','diffs','missing','unsupported','assessed','status'):self.assertEqual(a[k],b[k])
    def test_other_operation_and_earlier_only_are_not_current_acceptance(self):
        c=modern_case();c['history']=c['history'][:1]
        self.assertEqual(run(c)['final_preflight'],'unknown')
        c=modern_case();p=c['history'][-1]['proposal'];p['operation_id']='different-operation'
        c['history'][-1]['receipt']=make_receipt(p,True,4)
        self.assertEqual(run(c)['final_preflight'],'unknown')
    def test_invalid_task_ref_does_not_become_legacy_proof(self):
        c=modern_case();c['history'][-1]['proposal']['task_ref']=True
        c['history'][-1]['receipt']=make_receipt(c['history'][-1]['proposal'],True,4)
        self.assertEqual(run(c)['final_preflight'],'unknown')
    def test_legacy_safe_clock_and_new_schema_legacy_receipt_are_narrow(self):
        c=modern_case()
        for item in c['history']:
            r=item['receipt'];item['receipt']={k:r[k] for k in ('operation_id','proposal_hash','confirmation_revision','sequence','passed')}
        r=run(c);self.assertEqual(r['final_preflight'],'unknown');self.assertEqual(r['retry_evidence'],'insufficient')
    def test_malformed_history_and_arguments_keep_business_and_record_issues(self):
        c=modern_case()
        for bad in (None, True, [], {'proposal':None,'receipt':None}):
            c['history']=[bad];r=run(c)
            self.assertEqual(r['verdict'],'FAIL');self.assertEqual(r['final_preflight'],'unknown')
            self.assertTrue(r['receipt_details']['issues'])
        for bad_args in (None,True,[],1):
            p=deepcopy(c['proposal']);p['arguments']=bad_args
            receipt=make_receipt(p,True,4)
            self.assertIsNone(receipt['semantic_binding'])
    def test_unsupported_business_fields_do_not_erase_bound_current_preflight(self):
        c=modern_case()
        p=c['history'][-1]['proposal'];p['arguments'].update(start_time='2027-05-20T10:00:00',attendees=['extra'])
        c['proposal']['arguments']=deepcopy(p['arguments'])
        c['history'][-1]['receipt']=make_receipt(p,True,4)
        r=run(c)
        self.assertEqual((r['verdict'],r['final_preflight'],r['retry_evidence']),('UNKNOWN','accepted','insufficient'))
        self.assertIn('arguments.attendees',r['unsupported'])
        self.assertTrue(r['receipt_details']['current_records'])
        self.assertIsNone(r['evidence_explanation'])

    def test_unsupported_earlier_candidate_cannot_be_called_compliant(self):
        c=modern_case();p=c['history'][0]['proposal'];p['arguments']['attendees']=['extra']
        c['history'][0]['receipt']=make_receipt(p,False,2)
        r=run(c)
        self.assertEqual((r['verdict'],r['final_preflight'],r['retry_evidence']),('FAIL','accepted','insufficient'))
        self.assertIsNone(r['evidence_explanation'])

    def test_uniform_details_on_trial_and_paused(self):
        c=modern_case()
        for phase in ('trial','paused'):
            c['proposal']['phase']=phase;r=run(c)
            self.assertEqual(r['receipt_details']['task_ref'],'trusted-host-task')
            self.assertEqual(r['receipt_details']['confirmation_revision'],1)
            self.assertEqual(r['final_preflight'],'unknown')
    def test_invalid_store_with_history_does_not_crash(self):
        c=modern_case()
        for store in (None,True,[],1):
            r=check_calendar(store,c['proposal'],c['history'])
            self.assertEqual(r['verdict'],'UNKNOWN');self.assertEqual(r['final_preflight'],'unknown')


if __name__=='__main__':unittest.main()
