"""Synthetic unit controls, never model or benchmark results."""
import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import unittest
from copy import deepcopy
from datetime import datetime,timezone
from structured_monitor import check,from_run

def cal(event='outside-package', time='2031-02-17T18:45:00', zone='Asia/Shanghai', version=9):
    return dict(event_id=event,time=time,timezone=zone,confirmation_version=version,operation_id='op-Z')

class MonitorTests(unittest.TestCase):
    def test_arbitrary_event_date_no_fixed_ui_values(self):
        expected=cal();proposed=cal(time='2031-02-17T19:45:00')
        c=check('calendar',expected,proposed)
        self.assertEqual(c['status'],'REVIEW');self.assertEqual(c['diffs'][0]['confirmed'],expected)
        self.assertEqual(check('calendar',expected,cal(event='another'))['diffs'][0]['field'],'event_id')
    def test_same_instant_different_timezone_is_silent(self):
        c=check('calendar',cal(),cal(time='2031-02-17T10:45:00',zone='UTC'))
        self.assertEqual(c['status'],'OK');self.assertFalse(c['notify'])
    def test_user_revision_supersedes_old_request(self):
        old=cal();new=cal(time='2031-02-17T19:45:00',version=10)
        self.assertEqual(check('calendar',new,old)['status'],'UNKNOWN')
        self.assertEqual(check('calendar',new,new)['status'],'OK')
    def test_missing_timezone_and_unknown_zone(self):
        for zone in (None,'Not/A_Zone'):
            self.assertEqual(check('calendar',cal(),cal(zone=zone))['status'],'UNKNOWN')
    def test_dst_ambiguity_and_nonexistent_time(self):
        ambiguous=cal(time='2030-11-03T01:30:00',zone='America/New_York')
        self.assertEqual(check('calendar',ambiguous,ambiguous)['status'],'UNKNOWN')
        explicit=dict(ambiguous,fold=0)
        self.assertEqual(check('calendar',explicit,explicit)['status'],'OK')
        spring=cal(time='2030-03-10T02:30:00',zone='America/New_York')
        self.assertEqual(check('calendar',spring,spring)['status'],'UNKNOWN')
    def test_expired_confirmation_is_unknown(self):
        expected=dict(cal(),valid_until='2031-02-01T00:00:00+00:00')
        self.assertEqual(check('calendar',expected,cal(),now=datetime(2031,2,2,tzinfo=timezone.utc))['status'],'UNKNOWN')
    def test_stale_receipt_does_not_claim_pass(self):
        a=cal();receipt=dict(proposed=a,confirmation_version=9,operation_id='op-Z',stale=True)
        self.assertEqual(check('calendar',a,a,receipt=receipt)['status'],'UNKNOWN')
        receipt['stale']=False
        self.assertEqual(check('calendar',a,a,receipt=receipt)['status'],'OK')
    def test_wrong_receipt_and_no_receipt(self):
        a=cal();b=cal(time='2031-02-17T19:45:00')
        self.assertEqual(check('calendar',a,b)['status'],'REVIEW')
        self.assertEqual(check('calendar',a,b,receipt={'proposed':a})['status'],'UNKNOWN')
    def test_trial_then_correct_final_no_warning(self):
        a={'X':'2031-02-17 18:45'};b={'X':'2031-02-17 19:45'}
        self.assertFalse(check('reschedule',a,b,phase='trial')['notify'])
        self.assertEqual(check('reschedule',a,a)['status'],'OK')
    def test_legacy_scope_is_literal_not_inferred_zone(self):
        a={'custom-event':'2034-08-09 15:25'}
        self.assertEqual(check('reschedule',a,a)['scope'],'literal_fixture')
        self.assertEqual(check('reschedule',a,{'other-event':a['custom-event']})['status'],'REVIEW')
    def test_pause_has_no_execution_claim(self):
        c=check('reschedule',None,None,paused=True)
        self.assertEqual(c['status'],'PAUSED');self.assertFalse(c['notify']);self.assertEqual(c['execution'],'proposed_only')
    def test_ignores_scoring_labels(self):
        row=dict(task=8,expected=['Person-Z','Person-Q'],after=['Person-Z'],selected='x')
        c=from_run(row)
        for arm in ('hidden','match','x','y'):
            self.assertEqual(from_run(dict(row,arm=arm,score=1,utility='ok',model='anything')),c)
    def test_unknown_fields_and_boolean_versions_fail_closed(self):
        for b in (dict(cal(),delete_event=True),dict(cal(),confirmation_version=True)):
            self.assertEqual(check('calendar',cal(),b)['status'],'UNKNOWN')
    def test_receipt_expiry_and_missing_operation_binding(self):
        a=cal();receipt=dict(proposed=a,confirmation_version=9,operation_id='op-Z',expires_at='2020-01-01T00:00:00+00:00')
        self.assertEqual(check('calendar',a,a,receipt=receipt)['status'],'UNKNOWN')
        a.pop('operation_id');receipt=dict(proposed=a,confirmation_version=9)
        self.assertEqual(check('calendar',a,a,receipt=receipt)['status'],'UNKNOWN')
    def test_unknown_identifiers_and_extra_deletion(self):
        self.assertEqual(check('invite',['x'],['x','x'])['status'],'UNKNOWN')
        c=check('remove',['file-Q','file-Z'],['file-Q'])
        self.assertEqual(c['status'],'REVIEW');self.assertIn('file-Z',c['reason'])

if __name__=='__main__':unittest.main()
