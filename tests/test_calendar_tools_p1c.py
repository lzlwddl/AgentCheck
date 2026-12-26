from copy import deepcopy
import unittest
from agentcheck.calendar_tools import LocalCalendarTools
from agentcheck.calendar_host import CalendarHost, example_input
from agentcheck.calendar_check import check_calendar

class ActualConnectionTests(unittest.TestCase):
    def test_actual_identity_from_connection_not_confirmation(self):
        host=CalendarHost(example_input(), local=True);store=host.snapshot()['host_store']
        actual={'account_id':'independent-account','calendar_id':'independent-calendar','timezone':'UTC'}
        tools=LocalCalendarTools(lambda:deepcopy(store),host.events,execution_context=actual)
        tools.reschedule_calendar_event(event_id='demo-event',new_start_time='2027-05-20T10:00')
        p=tools.finalize()
        self.assertEqual(p['account_id'],'independent-account');self.assertEqual(p['timezone'],'UTC')
        self.assertEqual(check_calendar(store,p)['verdict'],'FAIL')
    def test_connection_frozen_across_user_revision_and_source_mutation(self):
        host=CalendarHost(example_input(), local=True);store=host.snapshot()['host_store'];context={'account_id':'demo-account','calendar_id':'demo-calendar','timezone':'Asia/Shanghai'}
        tools=LocalCalendarTools(lambda:deepcopy(store),host.events,execution_context=context)
        context.update(account_id='mutated',timezone='UTC');store['current_revision']=2;store['confirmed'].update(revision=2,account_id='new-user',timezone='UTC')
        tools.reschedule_calendar_event(event_id='demo-event',new_start_time='2027-05-20T10:00')
        p=tools.finalize();self.assertEqual(p['confirmation_revision'],2);self.assertEqual(p['account_id'],'demo-account');self.assertEqual(p['timezone'],'Asia/Shanghai')
    def test_missing_connection_remains_unknown(self):
        host=CalendarHost(example_input(), local=True);store=host.snapshot()['host_store']
        tools=LocalCalendarTools(lambda:deepcopy(store),[])
        tools.reschedule_calendar_event(event_id='demo-event',new_start_time='2027-05-20T10:00')
        self.assertEqual(check_calendar(store,tools.finalize())['verdict'],'UNKNOWN')
    def test_custom_confirmed_event_does_not_create_fake_catalog_title(self):
        f=example_input();f['host_store']['confirmed']['event_id']='foreign'
        h=CalendarHost(f, local=True);s=h.snapshot();self.assertFalse(s['presentation']['confirmed_event']['known'])
        self.assertNotEqual(s['presentation']['confirmed_event']['name'],'牙科检查')
    def test_host_recheck_does_not_replace_execution_account(self):
        h=CalendarHost(example_input(), local=True);h.run_flow('B');fields={k:h.snapshot()['host_store']['confirmed'][k] for k in ('account_id','calendar_id','event_id','start','timezone')};fields['account_id']='other-account';h.confirm(fields,h.ui_token)
        s=h.recheck_current(h.snapshot()['decision_version']);self.assertEqual(s['proposal']['account_id'],'demo-account');self.assertEqual(s['result']['status'],'REVIEW')

if __name__=='__main__':unittest.main()
