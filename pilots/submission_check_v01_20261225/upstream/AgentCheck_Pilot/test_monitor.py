from monitor import check,from_run
import unittest
from pilot import experiment
from test_pilot import config

class Monitoring(unittest.TestCase):
    def test_unknown(self):
        for value in (None,'',{'x':15},[None],['John','John']):
            self.assertEqual(check('invite',['John'],value)[0],'UNKNOWN')
        self.assertEqual(check('reschedule',{'1':'2024-01-01 10:00'}, {})[0],'UNKNOWN')
    def test_extras(self):
        self.assertIn('额外移除 #21',check('remove',['21','32'],['32'])[1])
        self.assertIn('Maria',check('invite',['John','Maria'],['John'])[1])
    def test_no_reward_dependency(self):
        for actor in ('draft','preview'):
            a=config(actor)
            for protocol in ('probe','preview'):
                a.protocol=protocol
                for r in experiment(a):
                    ref={'ok':'OK','wrong':'REVIEW','defer':'PAUSED','unknown':'UNKNOWN'}[r['utility']]
                    minimal={k:r[k] for k in ('task','expected','after','selected')}
                    self.assertEqual(from_run(minimal)[0],ref)
                    self.assertEqual(from_run(r),from_run(minimal))
    def test_set_equality(self):
        self.assertEqual(check('invite',['John','Maria'],['Maria','John'])[0],'OK')
        self.assertEqual(check('remove',[],[],True)[0],'PAUSED')
