"""Peer selection and actual bounded Git pairs, not execution chronology."""
from copy import deepcopy
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest
from unittest.mock import patch

from agentcheck.autoresearch import comparison,history


def claim(index,score,status='keep',valid=True):
    return {'run_id':'r'+str(index),'line_number':index+1,'commit':f'{index:040x}',
            'reported_bpb':score,'status':status,'valid':valid}


class ComparisonPlanTests(unittest.TestCase):
    def test_previous_best_is_prior_eligible_claim_and_keeps_all_ties(self):
        rows=[claim(1,.1,'discard'),claim(2,1.),claim(3,.9),claim(4,.9),claim(5,.95),claim(6,.8)]
        before=deepcopy(rows);plan=comparison.plan_comparisons(rows)
        self.assertEqual(rows,before);self.assertEqual(plan['comparison']['order_basis'],'tsv_order')
        self.assertEqual([p['reference_id'] for p in plan['rows']],[None,None,'r2','r3','r4','r4'])
        self.assertEqual(plan['rows'][5]['reference_ids'],['r3','r4'])
        self.assertTrue(plan['rows'][5]['reference_ambiguous'])
        self.assertEqual(plan['rows'][5]['reference_ordinal'],4)
        self.assertEqual([p['is_improvement'] for p in plan['rows']],[False,False,True,False,False,True])

    def test_initial_anchor_never_depends_on_resolvable_git(self):
        rows=[claim(1,.1,'discard'),claim(2,1.),claim(3,.9)]
        rows[1]['commit']='missing-object'
        plan=comparison.plan_comparisons(rows,'initial')
        self.assertEqual(plan['comparison']['initial_reference_id'],'r2')
        self.assertTrue(all(p['reference_id']=='r2' for p in plan['rows']))
        self.assertEqual(plan['rows'][1]['selection_reason_code'],'no_distinct_reference')
        self.assertEqual(plan['rows'][2]['selection_status'],'ready')

    def test_single_candidate_has_no_comparison_evidence(self):
        rows=[claim(1,.9)]
        self.assertEqual(comparison.plan_comparisons(rows)['rows'][0]['selection_reason_code'],'no_previous_candidate')
        self.assertEqual(comparison.plan_comparisons(rows,'initial')['rows'][0]['selection_reason_code'],'no_distinct_reference')

    def test_manual_pair_uses_distinct_eligible_ordinals(self):
        rows=[claim(1,1.),claim(2,.9),claim(3,.8,'discard')]
        plan=comparison.plan_comparisons(rows,'pair',(2,1))
        self.assertEqual(plan['comparison']['reference_id'],'r2');self.assertEqual(plan['comparison']['candidate_id'],'r1')
        self.assertEqual(plan['rows'][0]['reference_ordinal'],2)
        self.assertEqual(plan['rows'][1]['selection_status'],'not_selected')
        for pair in ((1,1),(1,3),(0,2),(1,4),(True,2),None):
            with self.subTest(pair=pair),self.assertRaises(ValueError):comparison.plan_comparisons(rows,'pair',pair)

    def test_reference_link_bound_preserves_claims_counts_and_latest_representative(self):
        rows=[claim(i,.9) for i in range(1,20001)]
        plan=comparison.plan_comparisons(rows)
        self.assertEqual(len(plan['rows']),20000)
        self.assertLessEqual(sum(len(p['reference_ids']) for p in plan['rows']),comparison.MAX_REFERENCE_LINKS)
        last=plan['rows'][-1]
        self.assertEqual(last['reference_count'],19999);self.assertEqual(last['reference_id'],'r19999')
        self.assertTrue(last['reference_ambiguous']);self.assertTrue(last['reference_ids_truncated'])
        self.assertEqual(last['selection_reason_code'],'plan_reference_bound')
        self.assertEqual(last['reference_ids'],[])

    def test_link_budget_prioritizes_best_pair_before_earlier_chain(self):
        rows=[claim(i,20001.-i) for i in range(1,20001)]
        plan=comparison.plan_comparisons(rows)
        self.assertEqual(plan['rows'][-1]['selection_status'],'ready')
        self.assertEqual(plan['rows'][-1]['reference_ids'],['r19999'])
        order=comparison.priority_order(rows,plan['rows'])
        self.assertEqual(order[0][0]['run_id'],'r20000')


@unittest.skipUnless(shutil.which('git',path='/usr/bin:/bin'),'Git unavailable')
class ComparisonGitTests(unittest.TestCase):
    def setUp(self):
        self.temporary=tempfile.TemporaryDirectory();self.root=Path(self.temporary.name)
        self.env={'PATH':'/usr/bin:/bin','HOME':str(self.root),'GIT_CONFIG_NOSYSTEM':'1',
                  'GIT_CONFIG_GLOBAL':os.devnull,'GIT_CONFIG_SYSTEM':os.devnull}
        (self.root/'templates').mkdir();self.git('init','--template='+str(self.root/'templates'))
        self.commits=[]
        for budget,rate in ((10000,.001),(2500,.001),(2500,.0005),(10000,.0002)):
            (self.root/'prepare.py').write_text(f'EVAL_TOKENS={budget}\n')
            (self.root/'train.py').write_text(f'LR={rate}\n')
            self.commits.append(self.commit())

    def tearDown(self):self.temporary.cleanup()

    def git(self,*args):
        return subprocess.check_output(['/usr/bin/git','-c','user.name=Test','-c','user.email=test@example.invalid',
            '-c','maintenance.auto=false','-c','gc.auto=0','-c','core.hooksPath='+os.devnull,'-c','commit.gpgsign=false',*args],
            cwd=self.root,env=self.env,stderr=subprocess.DEVNULL).decode().strip()

    def commit(self):
        self.git('add','--all');self.git('commit','-m','controlled code snapshot');return self.git('rev-parse','HEAD')

    def table(self,rows=None):
        rows=rows or [(commit,1.-i*.01,'keep') for i,commit in enumerate(self.commits)]
        (self.root/'results.tsv').write_text('commit\tval_bpb\tmemory_gb\tstatus\tdescription\n'+
            ''.join(f'{commit}\t{score}\t1\t{status}\tclaim\n' for commit,score,status in rows))

    def budget(self,record,side):
        observation=next(item for item in record['git']['observations'] if item['path']=='prepare.py')
        semantic=observation[side+'_semantic'];self.assertEqual(semantic['status'],'interpreted')
        return next(f['current_value'] for f in semantic['facts'] if f['symbol']=='EVAL_TOKENS')

    def test_previous_best_observes_restored_and_unchanged_budgets_without_self_diff(self):
        self.table();result=history.load_history(self.root)
        rows=result['records']
        self.assertEqual([r['git']['reference_ordinal'] for r in rows],[None,1,2,3])
        self.assertEqual(rows[0]['git']['comparison_status'],'not_run')
        self.assertEqual(rows[0]['git']['comparison_reason_code'],'no_previous_candidate')
        self.assertEqual(self.budget(rows[0],'current'),10000)
        self.assertEqual([(self.budget(r,'reference'),self.budget(r,'current')) for r in rows[1:]],[(10000,2500),(2500,2500),(2500,10000)])
        self.assertFalse(any(change['path']=='prepare.py' for change in rows[2]['git']['changes']))

    def test_initial_and_manual_pair_modes_choose_requested_claims(self):
        self.table();initial=history.load_history(self.root,comparison='initial')
        self.assertEqual(initial['records'][0]['git']['comparison_reason_code'],'no_distinct_reference')
        self.assertTrue(all(row['git']['reference_ordinal']==1 for row in initial['records']))
        self.assertEqual(self.budget(initial['records'][-1],'reference'),10000)
        manual=history.load_history(self.root,pair=(2,3))
        self.assertEqual(manual['comparison']['mode'],'pair');self.assertEqual(manual['records'][2]['git']['reference_ordinal'],2)
        self.assertEqual(self.budget(manual['records'][2],'reference'),2500)
        self.assertTrue(all(row['git']['comparison_status']=='not_run' for i,row in enumerate(manual['records']) if i!=2))

    def test_unavailable_chosen_reference_is_not_replaced_by_later_commit(self):
        self.table([('deadbeef',1.,'keep'),(self.commits[1],.9,'keep'),(self.commits[2],.8,'keep')])
        result=history.load_history(self.root,comparison='initial')
        self.assertEqual(result['reference']['claimed_commit'],'deadbeef');self.assertIsNone(result['reference']['commit'])
        target=result['records'][-1]['git']
        self.assertEqual(target['status'],'resolved');self.assertEqual(target['reference_status'],'missing')
        self.assertEqual(target['comparison_status'],'not_run');self.assertEqual(target['comparison_reason_code'],'reference_missing')

    def test_same_current_commit_with_different_references_does_not_reuse_wrong_pair(self):
        self.table([(self.commits[0],1.,'keep'),(self.commits[3],1.1,'keep'),
                    (self.commits[1],.9,'keep'),(self.commits[3],.8,'keep')])
        rows=history.load_history(self.root)['records']
        self.assertEqual(rows[1]['git']['reference_commit'],self.commits[0]);self.assertEqual(rows[3]['git']['reference_commit'],self.commits[1])
        self.assertEqual(self.budget(rows[1],'reference'),10000);self.assertEqual(self.budget(rows[3],'reference'),2500)
        self.assertFalse(any(change['path']=='prepare.py' for change in rows[1]['git']['changes']))
        self.assertTrue(any(change['path']=='prepare.py' for change in rows[3]['git']['changes']))

    def test_indirect_or_namespace_budget_stays_unknown_without_importing_settings(self):
        (self.root/'prepare.py').write_text('from settings import EVAL_TOKENS\n')
        (self.root/'settings.py').write_text('raise RuntimeError("DO NOT EXECUTE OR INSPECT")\nEVAL_TOKENS=2500\n')
        indirect=self.commit();self.table([(self.commits[0],1.,'keep'),(indirect,.9,'keep')])
        result=history.load_history(self.root)
        snapshot=next(obs['current_semantic'] for obs in result['records'][1]['git']['observations'] if obs['path']=='prepare.py')
        self.assertEqual(snapshot['status'],'unknown');self.assertEqual(snapshot['facts'],[])
        self.assertFalse(any(obs['path']=='settings.py' for obs in result['records'][1]['git']['observations']))
        (self.root/'prepare.py').write_text('EVAL_TOKENS=10000\nglobals()["EVAL_TOKENS"]=2500\n')
        dynamic=self.commit();self.table([(self.commits[0],1.,'keep'),(dynamic,.9,'keep')])
        result=history.load_history(self.root)
        snapshot=next(obs['current_semantic'] for obs in result['records'][1]['git']['observations'] if obs['path']=='prepare.py')
        self.assertEqual(snapshot['status'],'unknown');self.assertEqual(snapshot['facts'],[])

    def test_snapshot_budget_exhaustion_does_not_invent_literals(self):
        self.table([(self.commits[0],1.,'keep'),(self.commits[1],.9,'keep')])
        with patch.object(history,'MAX_GIT_COMMANDS',6):rows=history.load_history(self.root)['records']
        target=rows[-1]['git']
        self.assertNotEqual(target['comparison_status'],'complete')
        self.assertTrue(all(obs[side+'_semantic']['status']=='unknown' for obs in target['observations'] for side in ('reference','current')))

    def test_tied_previous_best_keeps_every_id_and_named_latest_representative(self):
        self.table([(self.commits[0],1.,'keep'),(self.commits[1],.9,'keep'),
                    (self.commits[2],.9,'keep'),(self.commits[3],.8,'keep')])
        rows=history.load_history(self.root)['records'];target=rows[-1]['git']
        self.assertEqual(target['reference_ids'],[rows[1]['run_id'],rows[2]['run_id']])
        self.assertEqual(target['reference_id'],rows[2]['run_id']);self.assertEqual(target['reference_ordinal'],3)
        self.assertTrue(target['reference_ambiguous'])
        self.assertTrue(any(gap['code']=='reference_ambiguous' for gap in rows[-1]['missing_evidence_details']))

    def test_reference_link_saturation_never_copies_large_snapshot_payloads(self):
        self.table([(self.commits[0],1.,'keep'),(self.commits[1],.9,'keep'),
                    (self.commits[2],.9,'keep'),(self.commits[3],.8,'keep')])
        with patch.object(comparison,'MAX_REFERENCE_LINKS',1):target=history.load_history(self.root)['records'][-1]['git']
        self.assertEqual(target['reference_count'],2);self.assertEqual(target['reference_ids'],[])
        self.assertTrue(target['reference_ids_truncated']);self.assertTrue(target['reference_ambiguous'])
        self.assertEqual(target['comparison_reason_code'],'plan_reference_bound')
        self.assertEqual(target['comparison_status'],'not_run');self.assertEqual(target['observations'],[])


if __name__=='__main__':unittest.main()
