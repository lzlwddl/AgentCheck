"""One imported result drives CLI, JSON, headline and handoff consistently."""
import json
from pathlib import Path
import tempfile
import unittest

from agentcheck.autoresearch import workflows
from agentcheck.autoresearch.quickstart import _FixtureGit, HEADER
from test_autoresearch_reevaluation import write_bundle
from test_autoresearch_workflows import cli


class ReevaluationOverviewTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup)
        self.root=Path(self.temp.name);self.source=self.root/'source';self.source.mkdir()
        (self.source/'prepare.py').write_text('EVAL_TOKENS = 10000\n')
        (self.source/'train.py').write_text('LEARNING_RATE = .001\n')
        git=_FixtureGit('/usr/bin/git',self.source)
        git('init','-q','--object-format=sha1','--template=')
        self.commits=[]
        for ordinal in (1,2,3):
            git('add','--','prepare.py','train.py')
            git('commit','-q','--allow-empty','-m','Review experiment',step=ordinal)
            self.commits.append(git('rev-parse','HEAD'))
        (self.source/'results.tsv').write_text(HEADER+''.join(
            f'{commit}\t{value}\t1\tkeep\tControlled record\n' for commit,value in
            zip(self.commits,(.868458,.736428,.6))))
        self.ordinary=workflows.review(self.source,self.root/'ordinary',full=True)['analysis']

    def test_rank_reversal_updates_main_conclusion_without_execution_attestation(self):
        path,_=write_bundle(self.root/'bundle',self.ordinary,{1:.868458,2:.736428,3:1.0145})
        result=cli(['autoresearch','report',self.source,'--full','--reevaluation',path,'--out',self.root/'imported'],self.root)
        self.assertEqual(result.returncode,0,result.stderr)
        data=json.loads((self.root/'imported/report.json').read_text())
        title='复评结果改变了最佳实验排名'
        self.assertIn(title,result.stdout)
        self.assertEqual(data['summary']['conclusion'],title)
        self.assertEqual(data['summary']['review']['title'],title)
        self.assertEqual(data['summary']['review']['state'],'attention')
        html=(self.root/'imported/report.html').read_text()
        self.assertIn('<h1>'+title+'</h1>',html)
        for value in ('0.600000','1.014500','#2','第 3 轮'):
            self.assertIn(value,data['summary']['next_action'])
            self.assertIn(value,data['summary']['copy_to_agent'])
        self.assertTrue(data['summary']['copy_to_agent'].startswith(title))
        self.assertEqual(data['summary']['static_review'],self.ordinary['summary']['review'])
        self.assertTrue(data['summary']['reevaluation_effect']['ranking_changed'])
        self.assertTrue(all(row['verified_bpb'] is None for row in data['records']))
        self.assertIsNone(data['summary']['recommended_run_id'])
        self.assertNotEqual(data['summary']['review']['state'],'confirmed_discrepancy')

    def test_partial_import_does_not_claim_global_ranking_changed(self):
        path,_=write_bundle(self.root/'bundle',self.ordinary,{1:.868458,3:1.0145})
        data=workflows.review(self.source,self.root/'partial',full=True,reevaluation=path)['analysis']
        self.assertFalse(data['summary']['reevaluation_effect']['ranking_changed'])
        self.assertIn('部分复评',data['summary']['conclusion'])
        self.assertIn('2/3',data['summary']['next_action'])
        self.assertNotIn('改变了最佳',data['summary']['conclusion'])

    def test_equal_import_retains_static_scope_and_no_recommendation(self):
        path,_=write_bundle(self.root/'bundle',self.ordinary,{1:.868458,2:.736428,3:.6})
        data=workflows.review(self.source,self.root/'equal',full=True,reevaluation=path)['analysis']
        self.assertIn('六位小数与记录一致',data['summary']['conclusion'])
        self.assertIn('执行独立性仍未认证',data['summary']['copy_to_agent'])
        self.assertFalse(data['summary']['reevaluation_effect']['ranking_changed'])
        self.assertIsNone(data['summary']['recommended_run_id'])


if __name__=='__main__':unittest.main()
