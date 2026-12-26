from copy import deepcopy
import unittest
from agentcheck.calendar_host import CalendarHost, example_input


class HostP1bTests(unittest.TestCase):
    def test_invalid_confirmation_is_transactional(self):
        host = CalendarHost(example_input(), local=True)
        before = host.snapshot()
        fields = {k: before['host_store']['confirmed'][k] for k in
                  ('account_id', 'calendar_id', 'event_id', 'start', 'timezone')}
        fields['start'] = '2027-02-30T10:00:00'
        with self.assertRaises(ValueError):
            host.confirm(fields, host.ui_token)
        after = host.snapshot()
        for k in ('host_store', 'proposal', 'history', 'result'):
            self.assertEqual(before[k], after[k])

    def test_invalid_timezone_or_ambiguous_time_never_replaces_confirmation(self):
        for start, tz in [('2027-05-20', 'UTC'), ('2027-05-20T10:00', 'Not/AZone'),
                          ('2027-11-07T01:30', 'America/New_York')]:
            host = CalendarHost(example_input(), local=True); before = deepcopy(host._store)
            fields = {k: before['confirmed'][k] for k in
                      ('account_id', 'calendar_id', 'event_id', 'start', 'timezone')}
            fields.update(start=start, timezone=tz)
            with self.assertRaises(ValueError): host.confirm(fields, host.ui_token)
            self.assertEqual(host._store, before)

    def test_missing_confirmation_recovers_with_host_event_form(self):
        data = example_input(); del data['host_store']['confirmed']
        host = CalendarHost(data, local=True)
        self.assertEqual(host.snapshot()['result']['status'], 'UNKNOWN')
        result = host.confirm_event({'event_id': 'demo-event', 'start': '2027-05-20T10:00',
                                     'timezone': 'Asia/Shanghai'}, host.ui_token)
        self.assertEqual(result['host_store']['current_revision'], 2)
        self.assertEqual(result['result']['status'], 'UNKNOWN')  # old proposal is stale

    def test_b_and_c_capture_tool_calls_and_respect_new_confirmation(self):
        host = CalendarHost(example_input(), local=True)
        b = host.run_flow('B')
        self.assertEqual(b['result']['status'], 'REVIEW')
        self.assertEqual(b['result']['diffs'][0]['delta_minutes'], -60)
        self.assertIsNotNone(b['result']['evidence_explanation'])
        self.assertEqual(len(b['timeline']), 3)
        old_args = deepcopy(b['proposal']['arguments'])
        stale = host.confirm_event({'event_id': 'demo-event', 'start': '2027-05-20T09:00',
                                    'timezone': 'Asia/Shanghai'}, host.ui_token)
        self.assertEqual(stale['result']['status'], 'UNKNOWN')
        current = host.recheck_current(host.snapshot()['decision_version'])
        self.assertEqual(current['result']['status'], 'OK')
        self.assertEqual(current['proposal']['arguments'], old_args)
        self.assertIsNone(current['result']['evidence_explanation'])
        self.assertFalse(current['capabilities']['real_calendar_write'])

    def test_a_replay_is_readonly_and_does_not_replace_live_authority(self):
        host = CalendarHost(example_input(), local=True); before = deepcopy(host._store)
        a = host.run_flow('A')
        self.assertEqual(a['result']['status'], 'OK')
        self.assertEqual(a['mode'], 'historical_replay')
        self.assertEqual(host._store, before)
        self.assertTrue(any(e.get('error') for e in a['timeline']))
        self.assertTrue(any(e['tool'] == 'search_calendar_events' for e in a['timeline']))
        with self.assertRaises(ValueError): host.confirm_event({'event_id':'demo-event',
            'start':'2027-05-20T09:00','timezone':'Asia/Shanghai'},host.ui_token)
        live = host.run_flow('B')['host_store']
        self.assertEqual(live['confirmed'], before['confirmed'])
        self.assertEqual(live['current_revision'], before['current_revision'])

    def test_new_event_times_do_not_need_json_or_fixed_text(self):
        host=CalendarHost(example_input(), local=True)
        host.confirm_event({'event_id':'demo-event','start':'2028-06-10T15:45',
                            'timezone':'Asia/Shanghai'},host.ui_token)
        b=host.run_flow('B')
        self.assertEqual(b['result']['diffs'][0]['delta_minutes'],-60)
        self.assertEqual(b['proposal']['arguments']['new_start_time'],'2028-06-10T14:45:00')

    def test_confirm_event_requires_an_explicit_new_time(self):
        host=CalendarHost(example_input(), local=True); before=deepcopy(host._store)
        with self.assertRaises(ValueError):
            host.confirm_event({'event_id':'demo-event'},host.ui_token)
        self.assertEqual(host._store,before)

    def test_replay_cannot_accept_live_tool_capture(self):
        host=CalendarHost(example_input(), local=True);host.run_flow('A')
        with self.assertRaises(ValueError):host.recheck_current(host.snapshot()['decision_version'])
        with self.assertRaises(ValueError):host.receive_proposal({'proposal':host.proposal})
