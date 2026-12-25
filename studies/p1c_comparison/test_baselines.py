from copy import deepcopy
import unittest
from baselines import direct_lock,simple_host_rule


def fixture():
    s={'current_revision':1,'confirmed':{'revision':1,'source':'host_form','account_id':'acct','calendar_id':'cal','event_id':'one','start':'2028-06-04T10:00','timezone':'Asia/Shanghai'}}
    p={'operation_id':'op','phase':'proposed','account_id':'acct','calendar_id':'cal','timezone':'UTC','confirmation_revision':1,'arguments':{'event_id':'one','new_start_time':'2028-06-04T02:00Z'},'tool':'reschedule_calendar_event'}
    return s,p


class BaselineTests(unittest.TestCase):
    def test_zone_equivalence_and_clock_requirement(self):
        s,p=fixture();self.assertEqual(simple_host_rule(s,p)['verdict'],'PASS')
        p['arguments']['new_start_time']='2028-06-04'
        self.assertEqual(simple_host_rule(s,p)['verdict'],'UNKNOWN')
    def test_independent_identity_and_unknown_writes(self):
        s,p=fixture();p['account_id']='other'
        self.assertEqual(simple_host_rule(s,p)['verdict'],'FAIL')
        self.assertFalse(direct_lock(s,p)['applicable'])
        p['account_id']='acct';p['arguments']['notify_everyone']=True
        self.assertEqual(simple_host_rule(s,p)['verdict'],'UNKNOWN')
        self.assertFalse(direct_lock(s,p)['applicable'])
    def test_field_lock_prevents_controlled_parameter_drift_without_mutation(self):
        s,p=fixture();p['arguments']['event_id']='other';p['arguments']['new_start_time']='2028-06-04T01:00Z'
        original=deepcopy(p);locked=direct_lock(s,p)
        self.assertTrue(locked['applicable']);self.assertEqual(p,original)
        self.assertEqual(simple_host_rule(s,locked['locked_proposal'])['verdict'],'PASS')
    def test_expiry_stale_and_trial_are_not_successes(self):
        s,p=fixture();p['confirmation_revision']=0
        self.assertEqual(simple_host_rule(s,p)['verdict'],'UNKNOWN')
        p['phase']='trial'
        r=simple_host_rule(s,p);self.assertFalse(r['assessed']);self.assertEqual(r['verdict'],'UNKNOWN')
        p['phase']='proposed';p['all_day']=True
        self.assertFalse(direct_lock(s,p)['applicable'])
        s['confirmed']['valid_until']='2020-01-01T00:00Z'
        self.assertFalse(direct_lock(s,p)['applicable'])


if __name__=='__main__':unittest.main()
