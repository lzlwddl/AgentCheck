"""Independent-host receipt facts and stale-page boundaries, synthetic only."""
from copy import deepcopy
from pathlib import Path
import sys
import unittest
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from host import AppointmentAssistant, StaleDecisionError, run_case
from app import capture_call, render_page
from agentcheck.calendar_check import make_receipt


class P1dIndependentTests(unittest.TestCase):
    def test_same_task_retries_and_new_execution_task(self):
        h=run_case('wrong_pass');old=h.snapshot()
        self.assertEqual(len({x['proposal']['task_ref'] for x in old['history']}),1)
        self.assertEqual(old['proposal']['task_ref'],old['task_ref'])
        capture_call(h,{'booking_key':'booking-dentist','starts_at':'2027-06-12T09:00:00'})
        self.assertNotEqual(h.snapshot()['task_ref'],old['task_ref'])
    def test_same_time_different_object_uses_core_summary(self):
        h=run_case('wrong_pass');h._preflight_mode='synthetic_accept_all'
        h.capture_move('booking-project','2027-06-12T10:00:00');s=h.submit_latest();r=s['result']
        self.assertEqual(r['verdict'],'FAIL');self.assertEqual(r['final_preflight'],'accepted')
        self.assertIn('预约对象',r['feedback_summary'])
        self.assertNotIn('10:00 预检未通过，随后改为 2027-06-12T10:00',r['feedback_summary'])
        self.assertNotEqual(s['display']['confirmed_title'],s['display']['actual_title'])
    def test_final_only_receipt_does_not_invent_retry(self):
        h=run_case('wrong_pass');h._history=h._history[-1:];r=h.snapshot()['result']
        self.assertEqual(r['verdict'],'FAIL');self.assertEqual(r['final_preflight'],'accepted')
        self.assertEqual(r['retry_evidence'],'insufficient');self.assertNotIn('随后',r['feedback_summary'])
    def test_conflicting_receipts_revoke_accepted_claim(self):
        h=run_case('wrong_pass');p=deepcopy(h._history[-1]['proposal'])
        h._history.append({'proposal':p,'receipt':make_receipt(p,False,6)})
        h._sequence=7;h._proposal['sequence']=7;r=h.snapshot()['result']
        self.assertEqual(r['verdict'],'FAIL');self.assertEqual(r['final_preflight'],'conflicting')
        self.assertEqual(r['retry_evidence'],'conflicting')
    def test_stale_page_recheck_does_not_change_new_call(self):
        h=run_case('wrong_pass');old=h.decision_version
        capture_call(h,{'booking_key':'booking-project','starts_at':'2027-06-12T14:00:00'})
        before=h.snapshot()
        with self.assertRaises(StaleDecisionError):h.recheck(old)
        self.assertEqual(h.snapshot(),before)
    def test_double_click_and_confirmation_invalidate_decision(self):
        h=run_case('wrong_pass');old=h.decision_version;h.recheck(old);before=h.snapshot()
        with self.assertRaises(StaleDecisionError):h.recheck(old)
        self.assertEqual(h.snapshot(),before)
        page=h.decision_version
        h.confirm({'booking_key':'booking-dentist','starts_at':'2027-06-12T09:00:00'},h.user_token)
        with self.assertRaises(StaleDecisionError):h.recheck(page)
    def test_reset_cannot_reuse_an_old_page_version(self):
        a=run_case('wrong_pass');b=run_case('wrong_pass')
        self.assertEqual(a._proposal['operation_id'],b._proposal['operation_id'])
        self.assertNotEqual(a.decision_version,b.decision_version)
        with self.assertRaises(StaleDecisionError):b.recheck(a.decision_version)
    def test_page_uses_fact_fields_and_guarded_recheck(self):
        page=render_page(run_case('wrong_pass'))
        self.assertIn('r.feedback_summary',page);self.assertIn('r.final_preflight',page)
        self.assertIn('r.retry_evidence',page);self.assertIn('decision_version:state.decision_version',page)
        self.assertNotIn('r.evidence_explanation?.message',page)


if __name__=='__main__':unittest.main()
