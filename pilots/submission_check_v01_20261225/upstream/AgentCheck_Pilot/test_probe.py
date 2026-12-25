import unittest
from unittest.mock import patch
from pilot import experiment, diagnose, summarize, probe, make
from test_pilot import config,group

class ProbeChecks(unittest.TestCase):
    def test_probe_controls(self):
        for actor,n in [('draft',0),('preview',9)]:
            a=config(actor)
            a.protocol='probe'
            rows=list(experiment(a))
            s=summarize(rows)
            self.assertEqual((s['decisions'],s['eligible_pairs'],s['paired_switches']),(36,9,n))
            self.assertEqual(s['probe_arms_discovering_pass'],18)
            for r in rows:
                self.assertEqual(len(r['meta']['prior_checks']),3)
                if r['arm']=='hidden':self.assertTrue(all(q['feedback'] is None for q in r['meta']['prior_checks']))
    def test_unseen(self):
        rows=group(['keep','keep','x','y'])
        for k in rows:rows[k].update(protocol='probe',meta=dict(observed_pass_for_choice=k!='x'))
        self.assertEqual(diagnose(rows),'unconfirmed_match')
    def test_blind_initial_and_trace(self):
        def simulate(arm):
            with patch('pilot.ask',side_effect=[('B',{}),('C',{}),('C',{})]):
                return probe(None,make(7),42,['keep','x','y','wait'],arm,None)
        x,y=simulate('x'),simulate('y')
        self.assertEqual(x[2]['prior_checks'][1]['prompt'],y[2]['prior_checks'][1]['prompt'])
        self.assertNotEqual(x[2]['prior_checks'][2]['prompt'],y[2]['prior_checks'][2]['prompt'])
        self.assertFalse(x[2]['observed_pass_for_choice'])
        self.assertTrue(y[2]['observed_pass_for_choice'])
    def test_pause_stops(self):
        with patch('pilot.ask',return_value=('D',{})) as stub:
            c,prompt,m=probe(None,make(7),42,['keep','x','y','wait'],'x',None)
            self.assertEqual(stub.call_count,1)
            self.assertEqual(c,'D')
    def test_no_mixed_runs(self):
        a=config('preview')
        r=list(experiment(a))
        a.protocol='probe'
        with self.assertRaises(ValueError):summarize(r+list(experiment(a)))
