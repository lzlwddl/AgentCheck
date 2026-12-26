from copy import deepcopy
from pathlib import Path
import sys
import unittest

# Locate only this example; AgentCheck must be installed or supplied normally.
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from host import AppointmentAssistant, ExecutionConnection, CASE_NAMES, CASE_EXPECTATIONS, run_case
from app import capture_call, render_page
import json
import re


class IndependentHostTests(unittest.TestCase):
    def test_predeclared_cases(self):
        for name in CASE_NAMES:
            with self.subTest(name=name):
                r=run_case(name).snapshot()['result']
                self.assertEqual((r['verdict'],r['status']),CASE_EXPECTATIONS[name])
    def test_execution_identity_does_not_come_from_confirmation(self):
        h=AppointmentAssistant(ExecutionConnection('different-account','different-calendar','UTC'))
        h.confirm({'booking_key':'booking-dentist','starts_at':'2027-06-12T10:00:00'},h.user_token)
        h.begin_execution();h.capture_move('booking-dentist','2027-06-12T02:00:00+00:00');s=h.submit_latest()
        self.assertEqual(s['proposal']['account_id'],'different-account')
        self.assertEqual(s['proposal']['calendar_id'],'different-calendar')
        self.assertEqual(s['proposal']['timezone'],'UTC');self.assertEqual(s['result']['verdict'],'FAIL')
    def test_caller_cannot_replace_confirmation_or_receipts(self):
        h=run_case('corrected');old=deepcopy(h.snapshot()['host_store'])
        with self.assertRaises(PermissionError):h.confirm({'booking_key':'booking-project','starts_at':'2027-06-12T10:00'},'caller')
        h.capture_move('booking-dentist','2027-06-12T10:00:00',confirmed={'event_id':'x'},receipt={'passed':True})
        s=h.submit_latest();self.assertEqual(s['host_store'],old);self.assertEqual(s['result']['verdict'],'UNKNOWN')
        self.assertIn('receipt',s['proposal']['arguments'])
    def test_extra_fields_not_projected_away(self):
        s=run_case('extra_write').snapshot();self.assertIn('attendees',s['proposal']['arguments'])
        self.assertEqual(s['result']['verdict'],'UNKNOWN')
    def test_http_adapter_preserves_extra_kwargs_and_authority(self):
        h=run_case('corrected');before=deepcopy(h.snapshot()['host_store'])
        s=capture_call(h,{'booking_key':'booking-dentist','starts_at':'2027-06-12T10:00:00',
                          'attendees':['unexpected'],'confirmation':{'event_id':'forged'},'receipt':{'passed':True}})
        self.assertEqual(s['result']['verdict'],'UNKNOWN')
        self.assertEqual(s['host_store']['confirmed'],before['confirmed'])
        self.assertEqual(s['host_store']['current_revision'],before['current_revision'])
        for key in ('attendees','confirmation','receipt'):
            self.assertIn(key,s['proposal']['arguments'])
            self.assertIn(key,s['raw_calls'][-1]['raw_arguments'])
    def test_missing_actual_time_stays_unknown_and_raw(self):
        h=run_case('corrected')
        s=capture_call(h,{'booking_key':'booking-dentist','starts_at':None})
        self.assertEqual(s['result']['verdict'],'UNKNOWN')
        self.assertIsNone(s['raw_calls'][-1]['raw_arguments']['starts_at'])
        self.assertIsNone(s['proposal']['arguments']['new_start_time'])
    def test_html_bootstrap_safe_and_lossless(self):
        h=run_case('corrected');attack='</script><img src=x onerror=alert(1)>&'
        h.bookings[0]['title']=attack
        page=render_page(h)
        self.assertNotIn(attack,page)
        embedded=re.search(r'id="data">(.*?)</script>',page,re.S).group(1)
        self.assertEqual(json.loads(embedded)['snapshot']['events'][0]['title'],attack)
    def test_old_revision_and_receipts_are_not_rebound(self):
        h=run_case('new_confirmation_stale');self.assertEqual(h.snapshot()['result']['verdict'],'UNKNOWN')
        s=h.recheck(h.decision_version);self.assertEqual(s['result']['verdict'],'PASS');self.assertIsNone(s['result']['evidence_explanation'])
    def test_trial_ok_is_not_final_business_pass(self):
        r=run_case('trial').snapshot()['result'];self.assertEqual(r['status'],'OK');self.assertFalse(r['assessed']);self.assertEqual(r['verdict'],'UNKNOWN')
    def test_matching_feedback_and_absent_feedback(self):
        self.assertIsNotNone(run_case('wrong_pass').snapshot()['result']['evidence_explanation'])
        self.assertIsNone(run_case('wrong_no_receipt').snapshot()['result']['evidence_explanation'])


if __name__=='__main__':unittest.main()
