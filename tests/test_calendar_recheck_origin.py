"""A recheck must not replace the captured operation with the demo connection."""
from copy import deepcopy
from contextlib import redirect_stdout
from datetime import datetime, timezone
import io
import json
from pathlib import Path
import tempfile
import unittest
from agentcheck.calendar_check import check_calendar
from agentcheck.calendar_host import CalendarHost, example_input
from agentcheck.calendar_tools import LocalCalendarTools
from agentcheck.cli import main


class RecheckOriginTests(unittest.TestCase):
    def live(self):
        h=CalendarHost(example_input(),local=True);h.run_flow('B');return h

    def same_state(self, h, before):
        after=h.snapshot()
        for key in ('host_store','proposal','history','timeline','mode','decision_version','operation_source','result'):
            self.assertEqual(after[key],before[key],key)

    def test_external_fields_cannot_be_normalized_into_a_pass(self):
        for key,value in [('account_id','other-calendar-owner'),('calendar_id','other-calendar'),
                          ('tool','move_booking'),('timezone','Asia/Tokyo'),('fold',1)]:
            with self.subTest(key=key):
                h=self.live();p=deepcopy(h.proposal);p['arguments']['new_start_time']='2027-05-20T10:00:00';p[key]=value
                before=h.receive_proposal({'proposal':p})
                self.assertEqual(before['operation_source']['kind'],'external_capture')
                self.assertFalse(before['capabilities']['can_recheck_current'])
                with self.assertRaisesRegex(ValueError,'只读'):h.recheck_current(before['decision_version'])
                self.same_state(h,before)

    def test_external_record_cannot_accept_pause_or_confirm_here(self):
        h=self.live();s=h.receive_proposal({'proposal':deepcopy(h.proposal)})
        for action in ('accept','pause','confirm'):
            with self.subTest(action=action),self.assertRaises(ValueError):
                if action=='accept':h.accept_proposal(h.ui_token,s['decision_version'])
                elif action=='pause':h.keep_requirement(s['decision_version'])
                else:h.confirm_event({'event_id':'demo-event','start':'2027-05-20T09:00'},h.ui_token)
            self.same_state(h,s)

    def test_imported_example_is_read_only_even_with_claimed_demo_source(self):
        data=example_input();h=CalendarHost(data);s=h.snapshot()
        self.assertEqual(s['operation_source']['kind'],'imported_record')
        self.assertTrue(s['capabilities']['read_only'])
        for k in ('can_confirm','can_accept_proposal','can_keep_requirement','can_recheck_current'):
            self.assertFalse(s['capabilities'][k],k)
        with self.assertRaises(ValueError):h.accept_proposal(h.ui_token,s['decision_version'])
        with self.assertRaises(ValueError):h.recheck_current(s['decision_version'])
        self.same_state(h,s)

    def test_cli_roundtrip_does_not_advertise_unsupported_actions(self):
        with tempfile.TemporaryDirectory() as temp:
            p=Path(temp)/'case.json'
            with redirect_stdout(io.StringIO()):main(['calendar','--write-example',str(p)])
            with redirect_stdout(io.StringIO()) as text:main(['calendar','--input',str(p)])
            s=json.loads(text.getvalue());self.assertTrue(s['capabilities']['read_only'])
            self.assertFalse(s['capabilities']['can_accept_proposal'])
            self.assertFalse(s['capabilities']['can_recheck_current'])

    def test_explicit_resimulation_is_separate_from_external_recheck(self):
        h=self.live();p=deepcopy(h.proposal);p['account_id']='external-owner'
        original=h.receive_proposal({'proposal':p})
        new=h.run_flow('B')
        self.assertEqual(original['proposal']['account_id'],'external-owner')
        self.assertEqual(new['operation_source']['kind'],'local_simulation')
        self.assertIn('非原记录重核',new['operation_source']['label'])
        self.assertNotEqual(original['decision_version'],new['decision_version'])
        self.assertTrue(new['capabilities']['can_recheck_current'])

    def test_same_parameters_recaptured_after_explicit_user_change(self):
        h=self.live();old=h.snapshot();before=h.accept_proposal(h.ui_token,old['decision_version'])
        after=h.recheck_current(before['decision_version'])
        self.assertEqual(before['result']['status'],'UNKNOWN');self.assertEqual(after['result']['status'],'OK')
        for k in ('tool','account_id','calendar_id','timezone','arguments','task_ref'):
            self.assertEqual(after['proposal'][k],old['proposal'][k],k)
        self.assertNotEqual(after['proposal']['operation_id'],old['proposal']['operation_id'])
        self.assertEqual(after['proposal']['confirmation_revision'],after['host_store']['current_revision'])

    def test_changed_execution_context_cannot_replace_original_account(self):
        h=self.live();h._tools.execution_context['account_id']='changed-connection';before=h.snapshot()
        self.assertFalse(before['capabilities']['can_recheck_current'])
        with self.assertRaises(ValueError):h.recheck_current(before['decision_version'])
        self.same_state(h,before)

    def test_unowned_proposal_cannot_be_recaptured_by_mutating_private_reference(self):
        # JSON field identity must not conflate True with1 or5.0 with5.
        for key,value in [('tool','move_booking'),('confirmation_revision',True),('sequence',5.0)]:
            with self.subTest(key=key):
                h=self.live();h.proposal[key]=value;before=h.snapshot()
                self.assertFalse(before['capabilities']['can_recheck_current'])
                with self.assertRaises(ValueError):h.recheck_current(before['decision_version'])
                self.same_state(h,before)

    def test_original_tool_preserves_scope_fold_and_complete_arguments(self):
        h=self.live();store=deepcopy(h._store)
        contexts=[{'account_id':'demo-account','calendar_id':'demo-calendar','timezone':'Asia/Tokyo'},
                  {'account_id':'other','calendar_id':'other-calendar','timezone':'UTC'},
                  {'account_id':'demo-account','calendar_id':'demo-calendar','timezone':'America/New_York','fold':1}]
        for context in contexts:
            with self.subTest(context=context):
                tools=LocalCalendarTools(lambda:deepcopy(store),h.events,execution_context=context)
                start='2027-11-07T01:30:00' if 'fold' in context else '2027-05-20T10:00:00'
                tools.reschedule_calendar_event(event_id='demo-event',new_start_time=start,attendees=['keep-this-field'])
                p=tools.finalize();before=check_calendar(store,p)
                store['current_revision']+=1;store['confirmed']['revision']=store['current_revision']
                tools.recapture(p);after=tools.finalize()
                for key in ('tool','account_id','calendar_id','timezone','fold','arguments','task_ref'):
                    self.assertEqual(p.get(key),after.get(key),key)
                self.assertEqual(before['verdict'],check_calendar(store,after)['verdict'])

    def test_fold_acceptance_and_recheck_keep_the_actual_instant(self):
        h=self.live()
        # Trusted local setup captures the tool in a fold-aware actual context.
        h._store['confirmed'].update(start='2027-11-07T01:30:00',timezone='America/New_York',fold=0)
        context={'account_id':'demo-account','calendar_id':'demo-calendar','timezone':'America/New_York','fold':1}
        h._tools=LocalCalendarTools(lambda:deepcopy(h._store),h.events,execution_context=context)
        h._tools.reschedule_calendar_event(event_id='demo-event',new_start_time='2027-11-07T01:30:00')
        h.proposal=h._tools.finalize();h._captured_proposal=deepcopy(h.proposal)
        before=h.snapshot();self.assertEqual(before['result']['verdict'],'FAIL')
        accepted=h.accept_proposal(h.ui_token,before['decision_version'])
        self.assertEqual(accepted['host_store']['confirmed']['fold'],1)
        after=h.recheck_current(accepted['decision_version']);self.assertEqual(after['result']['verdict'],'PASS')
        self.assertEqual(after['proposal']['fold'],1)


if __name__=='__main__':unittest.main()
