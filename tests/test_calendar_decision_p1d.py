"""Displayed decisions cannot silently target a newer operation (local only)."""
from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
import unittest
from agentcheck.calendar_host import CalendarHost, StaleDecision, example_input


class DecisionVersionTests(unittest.TestCase):
    def host(self):
        h = CalendarHost(example_input()); h.run_flow('B'); return h

    def unchanged_state(self, h, before):
        after = h.snapshot()
        for key in ('host_store', 'proposal', 'history', 'timeline', 'decision_version'):
            self.assertEqual(after[key], before[key])

    def test_old_page_accept_never_confirms_unseen_time(self):
        h = self.host(); old = h.snapshot()
        h.confirm_event({'event_id':'demo-event','start':'2027-05-20T15:00','timezone':'Asia/Shanghai'},h.ui_token)
        current = h.run_flow('B')
        self.assertEqual(current['proposal']['arguments']['new_start_time'],'2027-05-20T14:00:00')
        with self.assertRaises(StaleDecision) as caught:
            h.accept_proposal(h.ui_token, old['decision_version'])
        self.unchanged_state(h,current)
        self.assertEqual(caught.exception.snapshot['host_store'],current['host_store'])

    def test_old_page_keep_and_recheck_only_refresh(self):
        for action in ('keep_requirement','recheck_current'):
            with self.subTest(action=action):
                h=self.host();old=h.snapshot();current=h.run_flow('B')
                with self.assertRaises(StaleDecision):getattr(h,action)(old['decision_version'])
                self.unchanged_state(h,current)

    def test_reused_operation_id_still_invalidates_decision(self):
        h=self.host();old=h.snapshot();current=h.run_flow('B')
        self.assertEqual(old['proposal']['operation_id'],current['proposal']['operation_id'])
        self.assertEqual(old['host_store']['confirmed'],current['host_store']['confirmed'])
        self.assertEqual(old['host_store']['current_revision'],current['host_store']['current_revision'])
        self.assertNotEqual(old['decision_version'],current['decision_version'])

    def test_new_proposal_under_same_confirmation_invalidates(self):
        h=self.host();old=h.snapshot();p=deepcopy(h.proposal)
        p['arguments']['new_start_time']='2027-05-20T08:00:00'
        current=h.receive_proposal({'proposal':p})
        with self.assertRaises(StaleDecision):h.accept_proposal(h.ui_token,old['decision_version'])
        self.unchanged_state(h,current)

    def test_pause_changes_phase_and_consumes_decision(self):
        h=self.host();old=h.snapshot();s=h.keep_requirement(old['decision_version'])
        self.assertEqual(s['proposal']['phase'],'paused')
        with self.assertRaises(StaleDecision):h.accept_proposal(h.ui_token,old['decision_version'])
        self.unchanged_state(h,s)

    def test_double_accept_has_one_effect(self):
        h=self.host();version=h.snapshot()['decision_version']
        first=h.accept_proposal(h.ui_token,version)
        self.assertEqual(first['host_store']['confirmed']['start'],'2027-05-20T09:00:00')
        with self.assertRaises(StaleDecision):h.accept_proposal(h.ui_token,version)
        self.unchanged_state(h,first)

    def test_concurrent_accepts_are_atomic(self):
        h=self.host();version=h.snapshot()['decision_version']
        def act(_):
            try:h.accept_proposal(h.ui_token,version);return 'saved'
            except StaleDecision:return 'stale'
        with ThreadPoolExecutor(2) as pool:out=list(pool.map(act,range(2)))
        self.assertCountEqual(out,['saved','stale'])
        self.assertEqual(h.snapshot()['host_store']['current_revision'],2)

    def test_missing_or_forged_version_does_not_act(self):
        for action in ('keep_requirement','recheck_current','accept_proposal'):
            h=self.host();before=h.snapshot()
            for version in (None,'',42,'invented'):
                with self.assertRaises(StaleDecision):
                    if action=='accept_proposal':h.accept_proposal(h.ui_token,version)
                    else:getattr(h,action)(version)
                self.unchanged_state(h,before)

    def test_noop_confirmation_does_not_invalidate_display(self):
        h=self.host();old=h.snapshot();c=old['host_store']['confirmed']
        h.confirm({k:c[k] for k in ('account_id','calendar_id','event_id','start','timezone')},h.ui_token)
        self.assertEqual(h.snapshot()['decision_version'],old['decision_version'])


if __name__=='__main__':unittest.main()
