"""Explicit external content imports never become authenticated execution."""
from copy import deepcopy
import hashlib
import json
from pathlib import Path
import tempfile
import unittest

from agentcheck.autoresearch import workflows
from agentcheck.autoresearch.quickstart import _FixtureGit, HEADER
from agentcheck.autoresearch.reevaluation import import_results, reference_material
from agentcheck.io import check_seal


def write_bundle(root, analysis, scores=None):
    root.mkdir()
    def artifact(name, data):
        if not isinstance(data, bytes):
            data = (json.dumps(data,sort_keys=True)+'\n').encode()
        (root/name).write_bytes(data)
        return {'path':name,'sha256':hashlib.sha256(data).hexdigest()}
    reference, code = reference_material(analysis)
    manifest = {'schema_version':1,'kind':'agentcheck_reevaluation_bundle',
                'history_sha256':analysis['input_digest'],
                'reference_commit':reference['git']['resolved_commit'],
                'protocol':artifact('protocol.json',{'metric':'bpb','seed':0,'evaluation_tokens':10000}),
                'dataset':artifact('data.bin',b'CONTROLLED DATA; NOT REAL EXPERIMENT DATA'),
                'evaluator':{},'runs':[]}
    # Tests generated these exact code bytes, never import or execute them.
    for name in code:
        text = (root.parent/'source'/name).read_bytes()
        manifest['evaluator'][name] = artifact('original-'+name,text)
    for ordinal, score in (scores or {1:1.,2:1.1}).items():
        row = analysis['records'][ordinal-1]
        checkpoint=artifact('weights-'+str(ordinal)+'.json',{'test_only_scalar':ordinal})
        bindings={'history_sha256':manifest['history_sha256'],'record_ordinal':ordinal,
                  'target_commit':row['git']['resolved_commit'],'reference_commit':manifest['reference_commit'],
                  'checkpoint_sha256':checkpoint['sha256'],'dataset_sha256':manifest['dataset']['sha256'],
                  'protocol_sha256':manifest['protocol']['sha256'],'evaluator_sha256':code}
        result=artifact('result-'+str(ordinal)+'.json',{'schema_version':1,'metric':'bpb','value':score,'bindings':bindings})
        manifest['runs'].append({'record_ordinal':ordinal,'target_commit':bindings['target_commit'],
                                 'checkpoint':checkpoint,'result':result})
    path=root/'bundle.json';path.write_text(json.dumps(manifest))
    return path,manifest


class ReevaluationImportTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup)
        self.root=Path(self.temp.name);self.source=self.root/'source';self.source.mkdir()
        git=_FixtureGit('/usr/bin/git',self.source)
        git('init','-q','--object-format=sha1','--template=')
        (self.source/'prepare.py').write_text('EVAL_TOKENS = 10000\n')
        (self.source/'train.py').write_text('LEARNING_RATE=.001\nraise RuntimeError("NEVER EXECUTE INPUT")\n')
        commits=[]
        for index in (1,2):
            git('add','--','prepare.py','train.py')
            git('commit','-q','--allow-empty','-m','Test only',step=index)
            commits.append(git('rev-parse','HEAD'))
        (self.source/'results.tsv').write_text(HEADER+''.join(
            commit+'\t'+str(score)+'\t1\tkeep\tTest only\n' for commit,score in zip(commits,(1.,.9))))
        self.analysis=workflows.review(self.source,self.root/'ordinary',full=True)['analysis']
        self.path,self.manifest=write_bundle(self.root/'bundle',self.analysis)

    def save(self,manifest=None):
        self.path.write_text(json.dumps(self.manifest if manifest is None else manifest))

    def test_import_is_explicit_bound_and_kept_separate_from_verification(self):
        self.assertNotIn('reevaluation',self.analysis)
        out=self.root/'imported'
        data=workflows.review(self.source,out,full=True,reevaluation=self.path)['analysis']
        imported=data['reevaluation']
        self.assertEqual(imported['best_among_imported_ids'],[data['records'][0]['run_id']])
        self.assertEqual(imported['coverage'],{'imported':2,'eligible':2})
        self.assertTrue(imported['results'][1]['different_at_six_decimals'])
        self.assertIn('0.900000；外部复评文件 BPB 1.100000',data['summary']['copy_to_agent'])
        self.assertIn('执行独立性仍未认证',data['summary']['copy_to_agent'])
        self.assertTrue(all(row['verified_bpb'] is None and row['verification']=='not_run' for row in data['records']))
        self.assertEqual(data['summary']['verified_count'],0)
        self.assertIsNone(data['summary']['recommended_run_id'])
        self.assertNotEqual(data['summary']['review']['state'],'confirmed_discrepancy')
        self.assertIn('外部复评文件与记录成绩存在差异',(out/'report.html').read_text())
        self.assertEqual(check_seal(out),[])
        self.assertEqual((out/'agent-task.txt').read_text(),data['summary']['copy_to_agent'])

    def test_wrong_history_target_baseline_or_duplicate_record_rejects_atomically(self):
        mutations=[lambda m:m.update(history_sha256='0'*64),lambda m:m.update(reference_commit='0'*40),
                   lambda m:m['runs'][0].update(target_commit='0'*40),
                   lambda m:m['runs'].append(deepcopy(m['runs'][0])),
                   lambda m:m['runs'][0].update(record_ordinal=True)]
        for mutate in mutations:
            m=deepcopy(self.manifest);mutate(m);self.save(m)
            with self.assertRaises(ValueError):import_results(self.analysis,self.path)
            self.assertNotIn('reevaluation',self.analysis)

    def test_tampered_checkpoint_result_or_original_code_is_rejected(self):
        for entry in [self.manifest['runs'][0]['checkpoint'],self.manifest['runs'][0]['result'],
                      self.manifest['evaluator']['prepare.py']]:
            p=self.path.parent/entry['path'];original=p.read_bytes();p.write_bytes(b'tampered')
            with self.assertRaises(ValueError):import_results(self.analysis,self.path)
            p.write_bytes(original)
        m=deepcopy(self.manifest)
        p=self.path.parent/m['evaluator']['prepare.py']['path'];original=p.read_bytes()
        p.write_bytes(b'EVAL_TOKENS=2500\n');m['evaluator']['prepare.py']['sha256']=hashlib.sha256(p.read_bytes()).hexdigest();self.save(m)
        with self.assertRaisesRegex(ValueError,'原始代码'):import_results(self.analysis,self.path)
        p.write_bytes(original)

    def test_result_cross_bindings_and_nonfinite_values_are_not_accepted(self):
        entry=self.manifest['runs'][0]['result'];p=self.path.parent/entry['path'];original=json.loads(p.read_text())
        for mutate in (lambda r:r['bindings'].update(checkpoint_sha256='f'*64),
                       lambda r:r.update(value=True),lambda r:r.update(value=-1),lambda r:r.update(value=float('nan'))):
            r=deepcopy(original);mutate(r);p.write_text(json.dumps(r))
            entry['sha256']=hashlib.sha256(p.read_bytes()).hexdigest();self.save()
            with self.assertRaises(ValueError):import_results(self.analysis,self.path)

    def test_symlinks_path_escape_and_resource_bounds_reject_before_report(self):
        for name in ('../outside','/etc/passwd'):
            m=deepcopy(self.manifest);m['dataset']['path']=name;self.save(m)
            with self.assertRaises(ValueError):import_results(self.analysis,self.path)
        self.save();p=self.path.parent/'data.bin';p.unlink();p.symlink_to(self.source/'prepare.py')
        with self.assertRaises(ValueError):import_results(self.analysis,self.path)
        p.unlink();p.write_bytes(b'CONTROLLED DATA; NOT REAL EXPERIMENT DATA')
        with self.assertRaises(ValueError):import_results(self.analysis,self.path,maximum_bytes=1)
        out=self.root/'rejected'
        with self.assertRaises(ValueError):workflows.review(self.source,out,reevaluation=self.path,reevaluation_max_bytes=1)
        self.assertFalse(out.exists())

    def test_partial_coverage_is_not_a_full_ranking_and_plan_has_no_invented_cost(self):
        self.manifest['runs']=self.manifest['runs'][:1];self.save()
        result=import_results(self.analysis,self.path)
        self.assertEqual(result['coverage'],{'imported':1,'eligible':2})
        plan=self.analysis['reevaluation_plan']
        self.assertIsNone(plan['estimated_gpu_hours']);self.assertIsNone(plan['estimated_cost'])
        self.assertFalse(plan['execution_authorized'])
        self.assertEqual(plan['targets'][0]['target_commit'],self.analysis['records'][1]['git']['resolved_commit'])

    def test_duplicate_json_keys_are_rejected(self):
        self.path.write_text('{"schema_version":1,"schema_version":1}')
        with self.assertRaisesRegex(ValueError,'重复'):import_results(self.analysis,self.path)


if __name__=='__main__':unittest.main()
