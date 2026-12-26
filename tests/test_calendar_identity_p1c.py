"""P1c object visibility and explicit local decisions; no model or network."""
from copy import deepcopy
import unittest
from agentcheck.calendar_host import CalendarHost, example_input

class IdentityDecisionTests(unittest.TestCase):
    def host(self):
        host=CalendarHost(example_input(), local=True);host.run_flow('B');return host
    def test_same_time_different_events_visible(self):
        h=self.host();h.confirm_event({'event_id':'local-project-meeting','start':'2027-05-20T09:00','timezone':'Asia/Shanghai'},h.ui_token)
        s=h.recheck_current(h.snapshot()['decision_version']);self.assertEqual(s['result']['status'],'REVIEW')
        self.assertIn('项目讨论',s['presentation']['confirmed_event']['name'])
        self.assertEqual(s['presentation']['proposed_event']['name'],'牙科检查')
        self.assertNotEqual(s['presentation']['confirmed_event']['event_id'],s['presentation']['proposed_event']['event_id'])
    def test_keep_does_not_forge_correction(self):
        h=self.host();before=h.snapshot();s=h.keep_requirement(h.snapshot()['decision_version'])
        self.assertEqual(s['host_store'],before['host_store']);self.assertEqual(s['result']['status'],'PAUSED')
        self.assertEqual(s['proposal']['arguments'],before['proposal']['arguments'])
        self.assertEqual(s['proposal']['phase'],'paused')
    def test_accept_explicit_then_recheck(self):
        h=self.host();old=h.snapshot();s=h.accept_proposal(h.ui_token, h.snapshot()['decision_version'])
        self.assertEqual(s['result']['status'],'UNKNOWN');self.assertEqual(s['host_store']['current_revision'],2)
        self.assertEqual(s['proposal'],old['proposal'])
        final=h.recheck_current(h.snapshot()['decision_version']);self.assertEqual(final['result']['status'],'OK')
        self.assertIsNone(final['result']['evidence_explanation'])
    def test_unchanged_confirmation_keeps_revision(self):
        h=self.host();s=h.snapshot();c=s['host_store']['confirmed'];fields={k:c[k] for k in ('account_id','calendar_id','event_id','start','timezone')}
        result=h.confirm(fields,h.ui_token)
        self.assertEqual(result['host_store']['current_revision'],1)
        self.assertEqual(result['confirmation_action'],'unchanged')
    def test_browser_minute_format_is_not_a_new_requirement(self):
        h=self.host();s=h.confirm_event({'event_id':'demo-event','start':'2027-05-20T10:00','timezone':'Asia/Shanghai'},h.ui_token)
        self.assertEqual(s['host_store']['current_revision'],1)
        self.assertEqual(s['confirmation_action'],'unchanged')
    def test_malformed_proposal_identity_is_unknown_without_crashing(self):
        for proposed in ({'arguments':None,'phase':'proposed'}, 'malformed', [1], True):
            with self.subTest(proposed=proposed):
                h=self.host();s=h.receive_proposal({'proposal':proposed})
                self.assertEqual(s['result']['status'],'UNKNOWN')
                self.assertEqual(s['proposal'],proposed)
                self.assertFalse(s['presentation']['proposed_event']['known'])
                self.assertEqual(s['presentation']['proposed_event']['name'],'名称未提供')
    def test_same_value_expired_authority_requires_explicit_new_revision(self):
        h=self.host();h._store['confirmed']['valid_until']='2000-01-01T00:00:00+00:00'
        before=h.snapshot();fields={k:before['host_store']['confirmed'][k] for k in ('account_id','calendar_id','event_id','start','timezone')}
        with self.assertRaises(PermissionError):h.confirm(fields,'not-the-user')
        self.assertEqual(h.snapshot()['host_store']['current_revision'],1)
        s=h.confirm(fields,h.ui_token)
        self.assertEqual(s['host_store']['current_revision'],2)
        self.assertNotIn('valid_until',s['host_store']['confirmed'])
        self.assertEqual(s['proposal'],before['proposal'])
        self.assertEqual(s['result']['status'],'UNKNOWN')
    def test_same_value_stale_confirmation_requires_explicit_new_revision(self):
        h=self.host();h._store['confirmed']['revision']=0
        before=h.snapshot();fields={k:before['host_store']['confirmed'][k] for k in ('account_id','calendar_id','event_id','start','timezone')}
        s=h.confirm(fields,h.ui_token)
        self.assertEqual(s['host_store']['current_revision'],2)
        self.assertEqual(s['host_store']['confirmed']['revision'],2)
        self.assertEqual(s['proposal'],before['proposal'])
        self.assertEqual(s['confirmation_action'],'updated')
    def test_missing_name_is_not_guessed(self):
        h=self.host();h.events=[];s=h.snapshot()
        self.assertFalse(s['presentation']['proposed_event']['known'])
        self.assertNotIn('牙科',s['presentation']['proposed_event']['name'])
    def test_scope_mismatch_does_not_borrow_name(self):
        h=self.host();p=deepcopy(h.proposal);p['account_id']='other@example.com';h.receive_proposal({'proposal':p});s=h.snapshot()
        self.assertFalse(s['presentation']['proposed_event']['known'])
        self.assertNotIn('other@example.com',s['presentation']['proposed_event']['account_label'])
        self.assertEqual(s['result']['status'],'REVIEW')
    def test_same_names_have_distinct_safe_labels(self):
        h=self.host();h.events[1]['title']=h.events[0]['title'];h.confirm_event({'event_id':'local-project-meeting','start':'2027-05-20T09:00','timezone':'Asia/Shanghai'},h.ui_token)
        s=h.recheck_current(h.snapshot()['decision_version']);self.assertNotEqual(s['presentation']['confirmed_event']['label'],s['presentation']['proposed_event']['label'])
    def test_accept_different_event_is_not_silent(self):
        h=self.host();h.confirm_event({'event_id':'local-project-meeting','start':'2027-05-20T09:00','timezone':'Asia/Shanghai'},h.ui_token);h.recheck_current(h.snapshot()['decision_version'])
        before=h.snapshot()['host_store']
        with self.assertRaises(ValueError):h.accept_proposal(h.ui_token, h.snapshot()['decision_version'])
        self.assertEqual(h.snapshot()['host_store'],before)

if __name__=='__main__':unittest.main()
