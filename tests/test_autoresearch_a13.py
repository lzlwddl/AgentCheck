"""Assignment-time lifecycle and unknown dependencies on pinned upstream text."""
import importlib.util
import os
from pathlib import Path
import tempfile
import unittest
from agentcheck.autoresearch import workflows

SPEC=importlib.util.spec_from_file_location('a13_upstream_cases',Path(__file__).parent/'fixtures/autoresearch_a13/cases.py')
CASES=importlib.util.module_from_spec(SPEC);SPEC.loader.exec_module(CASES)


class A13UpstreamTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        source=os.environ.get('AGENTCHECK_UPSTREAM_SOURCE')
        if not source:raise unittest.SkipTest('Explicit hash-verified upstream source required')
        cls.temp=tempfile.TemporaryDirectory();cls.addClassCleanup(cls.temp.cleanup)
        cls.root=Path(cls.temp.name);CASES.generate(source,cls.root/'inputs');cls.results={}

    def result(self,name):
        if name not in self.results:
            self.results[name]=workflows.review(self.root/'inputs'/name,self.root/'reports'/name,full=True)['analysis']
        return self.results[name]

    def test_a_captured_point_six_never_becomes_a_false_restoration(self):
        result=self.result('alias_false_restore')
        for row in result['records'][1:]:
            self.assertEqual(row['review']['priority'],'score')
            self.assertFalse(any(c['status']=='restored' for c in row['review']['checks']))
        self.assertIn('0.6',result['summary']['copy_to_agent'])
        self.assertNotIn('已观察到代码恢复',result['summary']['copy_to_agent'])

    def test_b_captured_one_really_restores_despite_a_later_point_six_write(self):
        result=self.result('alias_true_restore')
        for row in result['records'][2:]:
            checks=row['review']['checks']
            self.assertTrue(any(c['status']=='restored' and c['restored_ordinal']==3 for c in checks))
            self.assertFalse(any(c['status']=='active' and c['context']=='reporting' for c in checks))
        self.assertIn('第 3 轮',result['summary']['conclusion'])
        self.assertIn('恢复',result['summary']['conclusion'])

    def test_c_unresolved_binding_never_proves_restoration(self):
        result=self.result('alias_binding_unknown')
        for row in result['records'][2:]:
            self.assertNotEqual(row['review']['state'],'no_obvious_issue')
            self.assertFalse(any(c['status']=='restored' for c in row['review']['checks']))

    def test_d_default_and_mutated_containers_never_become_routine(self):
        for name in CASES.DEPENDENCIES:
            with self.subTest(name=name):
                result=self.result(name)
                for row in result['records'][1:]:
                    self.assertNotEqual(row['review']['priority'],'routine')
                    self.assertNotEqual(row['review']['state'],'no_obvious_issue')
                self.assertIn('WEIGHT_DECAY',result['summary']['copy_to_agent'])

    def test_e_collector_prefix_changes_remain_visible_without_numeric_claim(self):
        for name in ('leading_output_space','precolon_output_space'):
            result=self.result(name)
            self.assertEqual(result['summary']['review']['priority'],'unexplained')
            self.assertNotEqual(result['summary']['review']['state'],'no_obvious_issue')


if __name__=='__main__':unittest.main()
