"""P1b input-boundary regressions, not model or user-performance samples."""
from copy import deepcopy
import unittest

from agentcheck.calendar_check import check_calendar


def fixture():
    fields = {'account_id': 'local-account', 'calendar_id': 'local-calendar',
              'event_id': 'local-event', 'start': '2027-05-20T10:00:00',
              'timezone': 'Asia/Shanghai'}
    store = {'current_revision': 1, 'confirmed': dict(fields, revision=1, source='host_form')}
    proposal = {'operation_id': 'draft', 'sequence': 1, 'phase': 'proposed',
                'confirmation_revision': 1, 'account_id': fields['account_id'],
                'calendar_id': fields['calendar_id'], 'timezone': fields['timezone'],
                'tool': 'reschedule_calendar_event',
                'arguments': {'event_id': fields['event_id'], 'start_time': fields['start']}}
    return fields, store, proposal


class ExplicitCalendarTimeTests(unittest.TestCase):
    def test_date_only_confirmation_is_not_midnight(self):
        _, store, proposal = fixture()
        store['confirmed']['start'] = '2027-05-20'
        proposal['arguments']['start_time'] = '2027-05-20T00:00:00'
        result = check_calendar(store, proposal)
        self.assertEqual(result['status'], 'UNKNOWN')
        self.assertTrue(any('用户确认时间' in v and '时刻' in v for v in result['missing']))

    def test_date_only_proposal_is_not_midnight(self):
        _, store, proposal = fixture()
        store['confirmed']['start'] = '2027-05-20T00:00:00'
        proposal['arguments']['start_time'] = '2027-05-20'
        result = check_calendar(store, proposal)
        self.assertEqual(result['status'], 'UNKNOWN')
        self.assertTrue(any('拟写时间' in v and '时刻' in v for v in result['missing']))

    def test_date_only_does_not_manufacture_ten_hour_difference(self):
        _, store, proposal = fixture()
        proposal['arguments']['start_time'] = '2027-05-20'
        result = check_calendar(store, proposal)
        self.assertEqual(result['status'], 'UNKNOWN')
        self.assertEqual(result['diffs'], [])

    def test_explicit_midnight_remains_legal(self):
        _, store, proposal = fixture()
        store['confirmed']['start'] = '2027-05-20T00:00'
        proposal['arguments']['start_time'] = '2027-05-20 00:00:00'
        self.assertEqual(check_calendar(store, proposal)['verdict'], 'PASS')

    def test_all_day_confirmation_explicitly_unsupported(self):
        _, store, proposal = fixture()
        store['confirmed']['all_day'] = True
        result = check_calendar(store, proposal)
        self.assertEqual(result['status'], 'UNKNOWN')
        self.assertTrue(any('全天' in str(v) for v in result['missing'] + result['unsupported']))

    def test_all_day_proposal_explicitly_unsupported(self):
        _, store, proposal = fixture()
        proposal['all_day'] = True
        self.assertEqual(check_calendar(store, proposal)['status'], 'UNKNOWN')


class ConfirmationFieldValidationTests(unittest.TestCase):
    def validate(self, fields):
        from agentcheck.calendar_check import validate_confirmation_fields
        return validate_confirmation_fields(fields)

    def test_validation_returns_independent_copy(self):
        fields, _, _ = fixture()
        before = deepcopy(fields)
        valid = self.validate(fields)
        self.assertEqual(valid, before)
        self.assertIsNot(valid, fields)
        valid['event_id'] = 'other'
        self.assertEqual(fields, before)

    def test_invalid_confirmation_does_not_change_input(self):
        fields, _, _ = fixture()
        for value in ('2027-02-30T10:00:00', '2027-05-20', '2027-05-20T10', ''):
            with self.subTest(value=value):
                bad = dict(fields, start=value)
                before = deepcopy(bad)
                with self.assertRaisesRegex(ValueError, '日期|时刻|时间'):
                    self.validate(bad)
                self.assertEqual(bad, before)

    def test_missing_identity_rejected(self):
        fields, _, _ = fixture()
        for key in ('account_id', 'calendar_id', 'event_id'):
            with self.subTest(key=key):
                bad = dict(fields)
                del bad[key]
                with self.assertRaisesRegex(ValueError, key): self.validate(bad)

    def test_invalid_or_missing_timezone_rejected(self):
        fields, _, _ = fixture()
        for zone in ('', None, 'Unknown/Nowhere'):
            with self.subTest(zone=zone):
                with self.assertRaisesRegex(ValueError, '时区'):
                    self.validate(dict(fields, timezone=zone))

    def test_ambiguous_and_nonexistent_local_times_rejected(self):
        fields, _, _ = fixture()
        for start in ('2027-11-07T01:30:00', '2027-03-14T02:30:00'):
            with self.subTest(start=start):
                with self.assertRaisesRegex(ValueError, '夏令时'):
                    self.validate(dict(fields, start=start, timezone='America/New_York'))

    def test_explicit_fold_and_offset_resolve_ambiguity(self):
        fields, _, _ = fixture()
        self.validate(dict(fields, start='2027-11-07T01:30:00', timezone='America/New_York', fold=1))
        self.validate(dict(fields, start='2027-11-07T01:30:00-04:00', timezone='America/New_York'))

    def test_all_day_confirmation_not_accepted(self):
        fields, _, _ = fixture()
        with self.assertRaisesRegex(ValueError, '全天'):
            self.validate(dict(fields, all_day=True))


if __name__ == '__main__':
    unittest.main()
