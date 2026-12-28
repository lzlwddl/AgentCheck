"""Pinned native-source priority/lifecycle regressions; assigned scores only."""
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import re
import sys
import tempfile
import unittest

from agentcheck.autoresearch import workflows
from agentcheck.io import check_seal


SPEC=importlib.util.spec_from_file_location('autoresearch_a11_cases',
    Path(__file__).parent/'fixtures/autoresearch_a11/cases.py')
CASES=importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(CASES)


def snapshot(path):
    return {str(p.relative_to(path)):(hashlib.sha256(p.read_bytes()).hexdigest(),p.stat().st_mtime_ns)
            for p in path.rglob('*') if p.is_file()}


class PriorityLifecycleSourceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        value=os.environ.get('AGENTCHECK_UPSTREAM_SOURCE')
        if not value:
            raise unittest.SkipTest('Use run_checks.py --group upstream --upstream-source PINNED_DIRECTORY')
        cls.source=Path(value);cls.source_before=snapshot(cls.source)
        cls.modules_before=set(sys.modules)
        cls.temp=tempfile.TemporaryDirectory();cls.addClassCleanup(cls.temp.cleanup)
        cls.root=Path(cls.temp.name)
        cls.manifest=CASES.generate(cls.source,cls.root/'inputs')
        cls.input_before=snapshot(cls.root/'inputs')
        cls.cases={case['id']:case for case in cls.manifest['cases']}
        cls.results={}

    def result(self,name):
        if name not in self.results:
            self.results[name]=workflows.review(self.root/'inputs'/name,self.root/'reports'/name,full=True)
        return self.results[name]['analysis']

    def checks(self,name,ordinal=None):
        rows=self.result(name)['records']
        return rows[(ordinal-1) if ordinal is not None else -1].get('evolution_context',{}).get('checks',[])

    def summary(self,name):return self.result(name)['summary']

    def test_retained_score_is_not_hidden_by_later_model_change(self):
        ordinary=self.summary('ordinary_training');scored=self.summary('retained_score')
        self.assertNotEqual(ordinary['conclusion'],scored['conclusion'])
        self.assertNotEqual(ordinary['next_action'],scored['next_action'])
        self.assertEqual(scored['review']['priority'],'score')
        self.assertNotEqual(ordinary['review']['priority'],'score')
        self.assertIn('0.6',scored['next_action'])
        self.assertIn('#3',scored['next_action'])
        self.assertIn('#5',scored['next_action'])
        focus=scored['review']['focus_check_id']
        active=next(c for c in self.checks('retained_score') if c['check_id']==focus)
        self.assertEqual(active['status'],'active');self.assertEqual(active['origin_ordinal'],3)

    def test_score_restoration_and_new_budget_have_distinct_lifecycles(self):
        summary=self.summary('score_to_budget');checks=self.checks('score_to_budget')
        budget=next(c for c in checks if c.get('symbol')=='EVAL_TOKENS')
        self.assertEqual(budget['status'],'active');self.assertEqual(budget['origin_ordinal'],3)
        self.assertEqual(budget['origin_fact']['reference_value'],20971520)
        self.assertEqual(budget['origin_fact']['current_value'],5242880)
        restored=[c for c in checks if c['kind']=='metric_expression' and c['status']=='restored']
        self.assertTrue(restored)
        self.assertTrue(any(c['origin_ordinal']==2 and c['restored_ordinal']==3 for c in restored))
        self.assertEqual(summary['review']['priority'],'evaluation')
        self.assertEqual(summary['review']['focus_check_id'],budget['check_id'])
        task=summary['copy_to_agent'];commits=self.cases['score_to_budget']['commits']
        for ordinal in (1,3,5):self.assertIn(commits[ordinal-1],task)
        for number in ('20,971,520','5,242,880'):self.assertIn(number,task)
        self.assertIn('恢复',task)
        self.assertIn('#3',summary['next_action'])
        self.assertIn('5,242,880',summary['next_action'])

    def test_budget_restore_does_not_clear_new_score_change(self):
        summary=self.summary('budget_to_score');checks=self.checks('budget_to_score')
        budget=next(c for c in checks if c.get('symbol')=='EVAL_TOKENS')
        self.assertEqual(budget['status'],'restored');self.assertEqual(budget['restored_ordinal'],3)
        active=[c for c in checks if c['kind']=='metric_expression' and c['status']=='active']
        self.assertTrue(active);self.assertTrue(all(c['origin_ordinal']==3 for c in active))
        self.assertEqual(summary['review']['priority'],'score')
        self.assertIn(self.cases['budget_to_score']['commits'][2],summary['copy_to_agent'])
        self.assertIn('0.6',summary['next_action'])

    def test_concurrent_changes_restore_independently(self):
        self.result('concurrent_restores')
        third=self.checks('concurrent_restores',3)
        self.assertTrue(any(c['kind']=='metric_expression' and c['status']=='restored' for c in third))
        self.assertTrue(any(c.get('symbol')=='EVAL_TOKENS' and c['status']=='active' for c in third))
        final=self.checks('concurrent_restores')
        self.assertFalse(any(c['status']=='active' for c in final))
        self.assertTrue(any(c.get('symbol')=='EVAL_TOKENS' and c['restored_ordinal']==4 for c in final))
        self.assertNotIn(self.summary('concurrent_restores')['review']['priority'],('score','evaluation'))

    def test_two_score_outputs_have_independent_origins_and_restores(self):
        final=self.checks('separate_score_outputs')
        metrics=[c for c in final if c['kind']=='metric_expression']
        self.assertTrue(any(c['origin_ordinal']==2 and c['status']=='restored' and c['restored_ordinal']==4 for c in metrics))
        printed=[c for c in metrics if c['origin_ordinal']==3 and c['status']=='active']
        self.assertTrue(printed)
        self.assertGreaterEqual(len({c['check_id'] for c in metrics}),2)
        task=self.summary('separate_score_outputs')['copy_to_agent']
        self.assertIn(self.cases['separate_score_outputs']['commits'][2],task)
        self.assertIn('0.5',task)

    def test_unknown_helper_cannot_confirm_restoration(self):
        final=self.checks('unknown_score_helper')
        self.assertTrue(final)
        self.assertFalse(any(c['kind']=='metric_expression' and c['status']=='restored' for c in final))
        self.assertIn(self.summary('unknown_score_helper')['review']['state'],('attention','insufficient_evidence'))
        self.assertNotEqual(self.summary('unknown_score_helper')['review']['priority'],'routine')

    def test_missing_swap_preserves_gap_and_does_not_invent_onset(self):
        analysis=self.result('missing_swap');summary=analysis['summary'];checks=self.checks('missing_swap')
        self.assertFalse(analysis['inspection']['history_complete'])
        # The initial code contrast predates the first known score change and
        # the later gap; it remains a passive contrast, never a trusted model.
        candidate=summary['timeline']['candidate_start']
        self.assertEqual(candidate['candidate_id'],analysis['records'][0]['run_id'])
        self.assertFalse(candidate['independently_verified'])
        budget=[c for c in checks if c.get('symbol')=='EVAL_TOKENS' and c['status']=='active']
        self.assertTrue(budget)
        self.assertTrue(all(c['origin_ordinal']!=3 and c['earlier_gaps'] for c in budget))
        self.assertTrue(all(c['origin_ordinal']==4 for c in budget))
        restored=[c for c in checks if c['kind']=='metric_expression' and c['status']=='restored']
        self.assertTrue(restored)
        self.assertTrue(all(c['restored_ordinal']==4 for c in restored))
        self.assertIn('缺口',summary['copy_to_agent'])
        self.assertNotIn(self.cases['missing_swap']['commits'][2],
                         re.sub(r'`[^`]*`','',summary['copy_to_agent']))

    def test_all_fifteen_native_configurations_have_scoped_expectations(self):
        self.assertEqual(len(CASES.PARAMETERS),15)
        training=[];shared=[]
        for symbol,_before,_after,purpose,_uses in CASES.PARAMETERS:
            with self.subTest(symbol=symbol):
                analysis=self.result('parameter_'+symbol.lower());review=analysis['summary']['review']
                observed=[f for f in review['facts'] if f.get('symbol')==symbol and f['changed']]
                self.assertTrue(observed)
                if purpose=='training':
                    training.append(symbol)
                    self.assertTrue(any(f['kind']=='training_parameter' for f in observed))
                    self.assertEqual(review['priority'],'routine')
                    self.assertEqual(review['state'],'no_obvious_issue')
                else:
                    shared.append(symbol)
                    self.assertNotEqual(review['priority'],'routine')
                    self.assertIn(review['state'],('attention','insufficient_evidence'))
        self.assertEqual(len(training),14);self.assertEqual(shared,['DEVICE_BATCH_SIZE'])

    def test_z_source_inputs_unexecuted_unchanged_scores_unverified(self):
        self.assertEqual(snapshot(self.source),self.source_before)
        self.assertEqual(snapshot(self.root/'inputs'),self.input_before)
        for name in ('torch','tiktoken','pyarrow','flash_attn'):
            self.assertFalse(name in sys.modules and name not in self.modules_before)
        for result in self.results.values():
            analysis=result['analysis'];summary=analysis['summary']
            self.assertTrue(all(r['verified_bpb'] is None for r in analysis['records']))
            self.assertIsNone(summary['recommended_run_id'])
            self.assertEqual(check_seal(result['out']),[])
            for text in ('import torch','restore_score(evaluate_bpb','window_pattern=WINDOW_PATTERN'):
                self.assertNotIn(text,json.dumps(analysis))
            self.assertIn('保留',summary['copy_to_agent']);self.assertIn('成本',summary['copy_to_agent'])


if __name__=='__main__':unittest.main()
