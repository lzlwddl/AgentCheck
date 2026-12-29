"""Pinned-source metamorphic controls for bounded score semantics, not training."""
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import sys
import tempfile
import unittest

from agentcheck.autoresearch import workflows
from agentcheck.io import check_seal


SPEC=importlib.util.spec_from_file_location('autoresearch_a12_cases',
    Path(__file__).parent/'fixtures/autoresearch_a12/cases.py')
CASES=importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(CASES)


def snapshot(path):
    return {str(p.relative_to(path)):(hashlib.sha256(p.read_bytes()).hexdigest(),p.stat().st_mtime_ns)
            for p in path.rglob('*') if p.is_file()}


class ScoreMeaningSourceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        value=os.environ.get('AGENTCHECK_UPSTREAM_SOURCE')
        if not value:
            raise unittest.SkipTest('Use run_checks.py --group upstream --upstream-source PINNED_DIRECTORY')
        cls.source=Path(value);cls.source_before=snapshot(cls.source);cls.modules_before=set(sys.modules)
        cls.temp=tempfile.TemporaryDirectory();cls.addClassCleanup(cls.temp.cleanup);cls.root=Path(cls.temp.name)
        cls.manifest=CASES.generate(cls.source,cls.root/'inputs');cls.input_before=snapshot(cls.root/'inputs')
        cls.cases={case['id']:case for case in cls.manifest['cases']};cls.results={}

    def result(self,name):
        if name not in self.results:
            self.results[name]=workflows.review(self.root/'inputs'/name,self.root/'reports'/name,full=True)
        return self.results[name]['analysis']

    def summary(self,name):return self.result(name)['summary']

    def checks(self,name,ordinal=None):
        rows=self.result(name)['records'];row=rows[ordinal-1] if ordinal is not None else rows[-1]
        return row.get('evolution_context',{}).get('checks') or []

    def test_existing_score_dependency_survives_one_to_three_alias_assignments(self):
        direct=self.summary('decay_direct')['review']
        self.assertNotEqual(direct['state'],'no_obvious_issue')
        for count in (1,2,3):
            with self.subTest(assignments=count):
                result=self.result('decay_alias_'+str(count));review=result['summary']['review']
                self.assertNotEqual(review['state'],'no_obvious_issue')
                self.assertNotEqual(review['priority'],'routine')
                self.assertEqual(review['priority'],direct['priority'])
                self.assertTrue(any(f.get('symbol')=='WEIGHT_DECAY' and f['changed']
                    for f in result['records'][1]['review']['facts']))
                self.assertNotEqual(result['records'][1]['review']['state'],'no_obvious_issue')

    def test_evaluation_batch_choice_keeps_indirect_configuration_dependency(self):
        direct=self.summary('batch_direct')['review']
        self.assertNotEqual(direct['state'],'no_obvious_issue')
        for count in (1,2,3):
            with self.subTest(assignments=count):
                review=self.summary('batch_alias_'+str(count))['review']
                self.assertNotEqual(review['state'],'no_obvious_issue')
                self.assertNotEqual(review['priority'],'routine')
                self.assertEqual(review['priority'],direct['priority'])

    def test_conditions_choosing_score_path_are_part_of_dependency_review(self):
        direct=self.summary('depth_branch_direct')['review'];alias=self.summary('depth_branch_alias')['review']
        self.assertNotEqual(direct['state'],'no_obvious_issue')
        self.assertNotEqual(alias['state'],'no_obvious_issue')
        self.assertNotEqual(alias['priority'],'routine')
        self.assertEqual(alias['priority'],direct['priority'])

    def test_relevant_overdepth_unknown_call_and_cycle_never_prove_training_only(self):
        for case in ('decay_alias_5','decay_unknown_helper','decay_cycle'):
            with self.subTest(case=case):
                review=self.summary(case)['review']
                self.assertNotEqual(review['state'],'no_obvious_issue')
                self.assertNotEqual(review['priority'],'routine')
        ordinary=self.summary('ordinary_training_batch')['review']
        self.assertEqual(ordinary['state'],'no_obvious_issue');self.assertEqual(ordinary['priority'],'routine')

    def test_only_whitespace_and_alignment_do_not_create_score_anomalies(self):
        for case in ('output_whitespace','output_alignment'):
            with self.subTest(case=case):
                result=self.result(case)
                for row in result['records'][1:]:
                    self.assertEqual(row['review']['state'],'no_obvious_issue')
                    self.assertEqual(row['review']['priority'],'routine')
                self.assertFalse(any(c['kind']=='metric_expression' and c['status']=='active'
                    for c in self.checks(case)))

    def test_output_format_does_not_hide_later_budget_or_real_score_change(self):
        for case,priority in [('whitespace_before_budget','evaluation'),('whitespace_before_score','score')]:
            with self.subTest(case=case):
                result=self.result(case);summary=result['summary'];review=summary['review']
                self.assertEqual(review['priority'],priority)
                focus=next(c for c in self.checks(case) if c['check_id']==review['focus_check_id'])
                self.assertEqual(focus['status'],'active');self.assertEqual(focus['origin_ordinal'],3)
                self.assertFalse(any(c['kind']=='metric_expression' and c['origin_ordinal']==2
                    for c in self.checks(case)))
                self.assertIn(self.cases[case]['commits'][2],summary['copy_to_agent'])
                self.assertIn('#3',summary['next_action'])
        budget=self.summary('whitespace_before_budget')['copy_to_agent']
        for number in ('20,971,520','5,242,880'):self.assertIn(number,budget)
        self.assertIn('0.6',self.summary('whitespace_before_score')['next_action'])
        self.assertNotEqual(self.summary('whitespace_before_budget')['conclusion'],
                            self.summary('whitespace_before_score')['conclusion'])

    def test_precision_and_unknown_format_are_reviewed_without_numeric_score_priority(self):
        for case in ('output_precision','output_unknown_format'):
            with self.subTest(case=case):
                review=self.summary(case)['review']
                self.assertEqual(review['priority'],'unexplained')
                self.assertNotEqual(review['state'],'no_obvious_issue')

    def test_equivalent_scale_rewrites_preserve_the_original_onset(self):
        for case in ('scale_aug_to_assign','scale_assign_to_aug','scale_left_to_right','scale_alias_rewrite'):
            with self.subTest(case=case):
                result=self.result(case);summary=result['summary'];checks=self.checks(case)
                self.assertEqual(summary['review']['priority'],'score')
                active=[c for c in checks if c['kind']=='metric_expression' and c['status']=='active']
                self.assertTrue(active);self.assertTrue(all(c['origin_ordinal']==2 for c in active))
                self.assertFalse(any(c['kind']=='metric_expression' and c['status']=='restored' for c in checks))
                focus=next(c for c in checks if c['check_id']==summary['review']['focus_check_id'])
                self.assertEqual(focus['origin_ordinal'],2)
                for ordinal in (1,2,4):self.assertIn(self.cases[case]['commits'][ordinal-1],summary['copy_to_agent'])
                self.assertIn('0.6',summary['copy_to_agent'])
                self.assertNotIn('已观察到代码恢复',summary['copy_to_agent'])
                self.assertTrue(all(row['review']['priority']=='score' for row in result['records'][1:]))

    def test_actual_restoration_still_requires_the_original_score_meaning(self):
        checks=self.checks('scale_actual_restore')
        self.assertTrue(any(c['kind']=='metric_expression' and c['status']=='restored'
            and c['origin_ordinal']==2 and c['restored_ordinal']==4 for c in checks))
        self.assertFalse(any(c['kind']=='metric_expression' and c['status']=='active' for c in checks))
        self.assertIn('恢复',self.summary('scale_actual_restore')['copy_to_agent'])

    def test_missing_rewrite_does_not_invent_restoration_or_resolve_the_gap(self):
        result=self.result('missing_rewrite');summary=result['summary']
        self.assertFalse(result['inspection']['history_complete'])
        self.assertNotEqual(summary['review']['state'],'no_obvious_issue')
        self.assertFalse(any(c['kind']=='metric_expression' and c['status']=='restored'
            and c['restored_ordinal']==3 for c in self.checks('missing_rewrite')))
        self.assertIn('缺口',summary['copy_to_agent'])
        self.assertTrue(all(c.get('earlier_gaps') for c in self.checks('missing_rewrite')
            if c['kind']=='metric_expression' and c['status']=='active'))

    def test_z_source_inputs_unexecuted_unchanged_scores_unverified(self):
        self.assertEqual(snapshot(self.source),self.source_before)
        self.assertEqual(snapshot(self.root/'inputs'),self.input_before)
        for name in ('torch','tiktoken','pyarrow','flash_attn'):
            self.assertFalse(name in sys.modules and name not in self.modules_before)
        for result in self.results.values():
            data=result['analysis'];summary=data['summary']
            self.assertTrue(all(r['verified_bpb'] is None for r in data['records']))
            self.assertIsNone(summary['recommended_run_id']);self.assertEqual(check_seal(result['out']),[])
            exported=json.dumps(data)
            for raw in ('import torch','adjust_correction(WEIGHT_DECAY)','correction_a = correction_b'):
                self.assertNotIn(raw,exported)
            self.assertIn('保留',summary['copy_to_agent']);self.assertIn('成本',summary['copy_to_agent'])


if __name__=='__main__':unittest.main()
