"""Recheck must recapture the same actual operation, not repair its identity."""
from copy import deepcopy
from dataclasses import replace
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from host import AppointmentAssistant, ExecutionConnection, RecaptureUnavailableError, run_case


def state(host):
    return deepcopy({k: getattr(host, k) for k in (
        '_store', '_proposal', '_history', '_calls', '_generation', '_sequence',
        '_task_ref', '_execution_revision', '_capture_source', '_pending_source')})


class RecheckSourceTests(unittest.TestCase):
    def assert_rejected_unchanged(self, host):
        before = state(host)
        self.assertFalse(host.snapshot()['caps']['can_recheck_current'])
        self.assertTrue(host.snapshot()['caps']['recheck_unavailable_reason'])
        with self.assertRaises(RecaptureUnavailableError):
            host.recheck(host.decision_version)
        self.assertEqual(state(host), before)

    def test_connection_changes_cannot_repair_old_operation(self):
        for field, value in [('account_id', 'studio-owner'), ('calendar_id', 'studio-main'),
                             ('timezone', 'UTC'), ('fold', 1)]:
            name = 'wrong_account' if field == 'account_id' else 'wrong_calendar' if field == 'calendar_id' else 'corrected'
            h = run_case(name)
            h.connection = replace(h.connection, **{field: value})
            with self.subTest(field=field): self.assert_rejected_unchanged(h)

    def test_pending_record_tampering_is_not_blessed(self):
        for field, value in [('tool','move_booking'),('confirmation_revision',True),('sequence',float(run_case('corrected')._proposal['sequence'])), ('account_id','other-owner'),
                             ('calendar_id','other-calendar'), ('timezone','Asia/Tokyo'),
                             ('fold',1), ('arguments',{'event_id':'booking-project','new_start_time':'2027-06-12T10:00'})]:
            h=run_case('corrected');h._proposal[field]=value
            with self.subTest(field=field):self.assert_rejected_unchanged(h)

    def test_original_record_and_route_changes_are_rejected(self):
        h=run_case('corrected');h._calls[-1]['raw_arguments']['starts_at']='2027-06-12T09:00'
        self.assert_rejected_unchanged(h)
        h=run_case('corrected')
        with patch('host.move_booking') as changed:
            self.assert_rejected_unchanged(h)
            changed.assert_not_called()

    def test_external_or_unproven_pending_is_read_only(self):
        captured=run_case('corrected').snapshot()['proposal']
        h=AppointmentAssistant();h._proposal=deepcopy(captured)
        self.assert_rejected_unchanged(h)

    def test_normal_new_confirmation_recaptures_same_parameters(self):
        h=run_case('wrong_pass');old=h.snapshot();raw=deepcopy(h._calls[-1]['raw_arguments'])
        h.confirm({'booking_key':'booking-dentist','starts_at':'2027-06-12T09:00:00'},h.user_token)
        self.assertTrue(h.snapshot()['caps']['can_recheck_current'])
        new=h.recheck(h.decision_version)
        self.assertEqual(new['result']['verdict'],'PASS')
        self.assertEqual(new['proposal']['arguments'],old['proposal']['arguments'])
        for field in ('tool','account_id','calendar_id','timezone'):
            self.assertEqual(new['proposal'][field],old['proposal'][field])
        self.assertEqual(h._calls[-1]['raw_arguments'],raw)
        self.assertNotEqual(new['proposal']['operation_id'],old['proposal']['operation_id'])
        self.assertEqual(new['proposal']['confirmation_revision'],2)

    def test_actual_context_fold_is_captured_and_preserved(self):
        h=AppointmentAssistant(ExecutionConnection(timezone='America/New_York',fold=1))
        h.confirm({'booking_key':'booking-dentist','starts_at':'2027-06-12T10:00'},h.user_token)
        h._store['confirmed'].update(start='2027-11-07T01:30:00',timezone='America/New_York',fold=1)
        h.begin_execution();h.capture_move('booking-dentist','2027-11-07T01:30:00');old=h.submit_latest()
        new=h.recheck(h.decision_version)
        self.assertEqual(old['proposal']['fold'],1);self.assertEqual(new['proposal']['fold'],1)
        self.assertEqual(new['result']['verdict'],'PASS')

    def test_unknown_actual_kwargs_remain_unknown_after_recapture(self):
        h=run_case('corrected');h.capture_move('booking-dentist','2027-06-12T10:00:00',attendees=['extra'],fold=0)
        old=h.submit_latest();new=h.recheck(h.decision_version)
        self.assertEqual(old['proposal']['arguments'],new['proposal']['arguments'])
        self.assertEqual(new['result']['verdict'],'UNKNOWN')
        self.assertIn('attendees',new['raw_calls'][-1]['raw_arguments'])
        self.assertIn('fold',new['raw_calls'][-1]['raw_arguments'])

    def test_finalize_does_not_turn_modified_trial_into_trusted_capture(self):
        h=run_case('corrected');h.capture_move('booking-dentist','2027-06-12T10:00:00')
        h._proposal['tool']='move_booking';before=state(h)
        with self.assertRaises(ValueError):h.submit_latest()
        self.assertEqual(state(h),before)


if __name__=='__main__':unittest.main()
