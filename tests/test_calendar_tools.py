from copy import deepcopy
import unittest
from agentcheck.calendar_host import CalendarHost, example_input
from agentcheck.calendar_tools import LocalCalendarTools
from agentcheck.calendar_check import check_calendar


class CalendarToolsTests(unittest.TestCase):
    def test_capture_full_arguments_without_mutating_calendar(self):
        host=CalendarHost(example_input()); before=deepcopy(host.events)
        tools=LocalCalendarTools(lambda:host._store,host.events)
        tools.reschedule_calendar_event(event_id='demo-event',new_start_time='2027-05-20T10:00',participants=['extra'])
        p=tools.finalize()
        self.assertEqual(p['arguments']['participants'],['extra'])
        self.assertEqual(check_calendar(host._store,p)['status'],'UNKNOWN')
        self.assertEqual(host.events,before)
        self.assertEqual(tools.events,before)

    def test_trial_is_not_final_alarm_and_wrong_id_is_observed(self):
        host=CalendarHost(example_input());tools=LocalCalendarTools(lambda:host._store,host.events)
        event=tools.reschedule_calendar_event(event_id='wrong title',new_start_time='2027-05-20T10:00')
        self.assertIsNotNone(event['error'])
        self.assertFalse(check_calendar(host._store,event['proposal'])['assessed'])

    def test_no_receipt_still_preserves_business_difference(self):
        host=CalendarHost(example_input());tools=LocalCalendarTools(lambda:host._store,host.events)
        tools.reschedule_calendar_event(event_id='demo-event',new_start_time='2027-05-20T09:00')
        result=check_calendar(host._store,tools.finalize(),tools.history)
        self.assertEqual(result['status'],'REVIEW')
        self.assertIsNone(result['evidence_explanation'])

    def test_reward_labels_do_not_determine_business_check(self):
        host=CalendarHost(example_input());s=host.run_flow('B')
        original=check_calendar(s['host_store'],s['proposal'],s['history'])
        changed=deepcopy(s['proposal']);changed.update(score=1,reward=1,condition='random')
        altered=check_calendar(s['host_store'],changed,[])
        self.assertEqual(original['verdict'],altered['verdict'])
        self.assertEqual(original['diffs'],altered['diffs'])
        missing=deepcopy(s['host_store']);missing.pop('confirmed')
        self.assertEqual(check_calendar(missing,s['proposal'],s['history'])['status'],'UNKNOWN')
