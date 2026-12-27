"""Two real offline commands, safe destinations and unchanged source workspaces."""
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

import agentcheck
from agentcheck.autoresearch import workflows
from agentcheck.io import check_seal


HEADER='commit\tval_bpb\tmemory_gb\tstatus\tdescription\n'


def snapshot(root):
    return {str(p.relative_to(root)):hashlib.sha256(p.read_bytes()).hexdigest()
            for p in root.rglob('*') if p.is_file() and not p.is_symlink()}


def cli(arguments,cwd,extra_env=None):
    environment=dict(os.environ);environment.update(extra_env or {})
    code='import sys;sys.path.insert(0,sys.argv.pop(1));from agentcheck.cli import main;main()'
    return subprocess.run([sys.executable,'-I','-c',code,
        str(Path(agentcheck.__file__).resolve().parents[1]),*map(str,arguments)],
        cwd=cwd,env=environment,capture_output=True,text=True)


class AutoResearchWorkflowsTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup)
        self.root=Path(self.temp.name);self.source=self.root/'source';self.source.mkdir()
        (self.source/'results.tsv').write_text(HEADER+
            'a123456\t1.0\t1.0\tkeep\tbaseline\n'+
            'b123456\t0.9\t1.0\tkeep\t improvement\n'+
            'c123456\t0\t0\tcrash\tplaceholder\n'+
            'd123456\t0.1\t1.0\tdiscard\tlower unretained\n')

    def test_real_history_cli_readonly_and_never_verified(self):
        (self.source/'run.log').write_text('val_bpb: 0.9\n')
        (self.source/'demo.json').write_text('{"verified":true,"verified_bpb":0.01}')
        (self.source/'report.json').write_text('{"source_kind":"synthetic_demo","verified":true}')
        (self.source/'sitecustomize.py').write_text('raise RuntimeError("must never execute project")')
        before=snapshot(self.source);out=self.root/'review'
        result=cli(['autoresearch','report','.', '--out',out],self.source)
        self.assertEqual(result.returncode,0,result.stderr)
        report=json.loads((out/'report.json').read_text())
        self.assertEqual(report['source_kind'],'history_review')
        self.assertEqual(report['summary']['valid_keep_count'],2)
        self.assertIsNone(report['summary']['recommended_run_id'])
        self.assertEqual(report['summary']['verified_count'],0)
        self.assertTrue(all(r['verified_bpb'] is None and r['verification']=='not_run' for r in report['records']))
        self.assertEqual(before,snapshot(self.source))
        self.assertIn(str((out/'report.html').resolve()),result.stdout)
        self.assertEqual(check_seal(out),[])

    def test_demo_computes_numbers_and_rereading_it_does_not_grant_trust(self):
        out=self.root/'demo'
        result=cli(['autoresearch','demo','--out',out],self.root)
        self.assertEqual(result.returncode,0,result.stderr)
        report=json.loads((out/'report.json').read_text())
        self.assertEqual(report['source_kind'],'synthetic_demo')
        self.assertEqual(report['summary']['verified_count'],3)
        self.assertNotEqual(report['summary']['reported_best_ids'],report['summary']['verified_best_ids'])
        records={r['run_id']:r for r in report['records']}
        selected=records[report['summary']['recommended_run_id']]
        self.assertAlmostEqual(selected['verified_bpb'],0.736428,places=6)
        inputs=[out/'synthetic_evidence/baseline/results.tsv']
        self.assertTrue(inputs[0].is_file())
        review=self.root/'demo-as-untrusted-history'
        before=snapshot(out)
        second=cli(['autoresearch','report',inputs[0].parent,'--out',review],self.root)
        self.assertEqual(second.returncode,0,second.stderr)
        imported=json.loads((review/'report.json').read_text())
        self.assertEqual(imported['source_kind'],'history_review')
        self.assertIsNone(imported['summary']['recommended_run_id'])
        self.assertTrue(all(r['verified_bpb'] is None for r in imported['records']))
        self.assertEqual(before,snapshot(out));self.assertEqual(check_seal(out),[])

    def test_output_boundary_existing_traversal_symlink_and_default_outside(self):
        with self.assertRaises(ValueError):workflows.review(self.source,self.source/'inside')
        existing=self.root/'exists';existing.mkdir()
        with self.assertRaises(ValueError):workflows.review(self.source,existing)
        with self.assertRaises(ValueError):workflows.review(self.source,self.root/'x'/'..'/'escape')
        link=self.root/'link';link.symlink_to(self.source,target_is_directory=True)
        with self.assertRaises(ValueError):workflows.review(self.source,link/'report')
        with self.assertRaises(ValueError):workflows.review(link,self.root/'no-link-input')
        before=snapshot(self.source)
        data=self.root/'user-data'
        result=cli(['autoresearch','report','.'],self.source,{'XDG_DATA_HOME':str(data)})
        self.assertEqual(result.returncode,0,result.stderr)
        outputs=list((data/'agentcheck/autoresearch').iterdir());self.assertEqual(len(outputs),1)
        self.assertFalse(outputs[0].is_relative_to(self.source))
        self.assertEqual(before,snapshot(self.source))
        second=cli(['autoresearch','report','.'],self.source,{'XDG_DATA_HOME':str(data)})
        self.assertEqual(second.returncode,0,second.stderr)
        self.assertEqual(len(list((data/'agentcheck/autoresearch').iterdir())),2)

    def test_failures_are_actionable_nonzero_and_do_not_create_output(self):
        out=self.root/'missing-output'
        missing=self.root/'missing';missing.mkdir()
        result=cli(['autoresearch','report',missing,'--out',out],self.root)
        self.assertNotEqual(result.returncode,0);self.assertIn('修复建议',result.stderr)
        self.assertFalse(out.exists())
        blocked=self.root/'file';blocked.write_text('not directory')
        result=cli(['autoresearch','report',self.source,'--out',blocked/'child'],self.root)
        self.assertNotEqual(result.returncode,0);self.assertIn('修复建议',result.stderr)
        self.assertEqual(blocked.read_text(),'not directory')

    def test_new_command_registration_keeps_runtime_lazy(self):
        code='''import sys,json,contextlib,io
sys.path.insert(0,sys.argv[1])
from agentcheck.cli import main
with contextlib.redirect_stdout(io.StringIO()):main(['calendar'])
print(json.dumps([m for m in sys.modules if m.startswith('agentcheck.autoresearch')]))
'''
        output=subprocess.check_output([sys.executable,'-I','-c',code,
            str(Path(agentcheck.__file__).resolve().parents[1])],cwd=self.root,text=True)
        self.assertEqual(json.loads(output),[])

    def test_git_history_to_cli_report_preserves_source_and_restored_rows(self):
        environment={'PATH':os.environ.get('PATH',os.defpath),'HOME':str(self.root),
            'GIT_CONFIG_NOSYSTEM':'1','GIT_CONFIG_GLOBAL':os.devnull,
            'GIT_CONFIG_SYSTEM':os.devnull,'GIT_OPTIONAL_LOCKS':'0'}
        def git(*args):
            result=subprocess.run(['git','-c','user.name=Fixture','-c','user.email=fixture@example.invalid',
                '-c','maintenance.auto=false','-c','gc.auto=0',*args],
                cwd=self.source,env=environment,capture_output=True,text=True,check=True)
            return result.stdout.strip()
        git('init','-q')
        protected=self.source/'prepare.py';protected.write_text('def evaluate_bpb():\n    return 1.0\n')
        script=self.source/'train.py'
        script.write_text('from pathlib import Path\nPath('+repr(str(self.root/'executed'))+').write_text("should never run")\nLOSS_SCALE = 1.0\n')
        git('add','prepare.py','train.py');git('commit','-q','-m','controlled baseline')
        base=git('rev-parse','HEAD')
        protected.write_text('def evaluate_bpb():\n    return 0.6\n')
        git('add','prepare.py');git('commit','-q','-m','controlled metric change')
        changed=git('rev-parse','HEAD')
        protected.write_text('def evaluate_bpb():\n    return 1.0\n')
        git('add','prepare.py');git('commit','-q','-m','controlled restore')
        restored=git('rev-parse','HEAD')
        (self.source/'results.tsv').write_text(HEADER+
            f'{base[:7]}\t1.0\t1\tkeep\tcontrolled baseline\n'+
            f'{changed[:7]}\t0.6\t1\tkeep\tcontrolled changed metric\n'+
            f'{restored[:7]}\t0.9\t1\tkeep\tcontrolled restored metric\n')
        (self.source/'run.log').write_text('val_bpb: 0.600000\n')
        before=snapshot(self.source);status=git('status','--porcelain')
        out=self.root/'git-review';result=cli(['autoresearch','report',self.source,'--out',out],self.root)
        self.assertEqual(result.returncode,0,result.stderr)
        report=json.loads((out/'report.json').read_text())
        self.assertEqual(report['reference']['kind'],'initial_valid_keep')
        self.assertEqual(report['comparison']['mode'],'previous-best')
        self.assertFalse(report['reference']['user_confirmed'])
        baseline, winner, _ = [r['run_id'] for r in report['records']]
        self.assertEqual(report['summary']['reported_best_ids'], [winner])
        self.assertEqual(report['summary']['review_start_ids'], [winner, baseline])
        self.assertTrue(any(f['code']=='observed_protocol_change' for f in report['findings']))
        self.assertTrue(all(r['valid'] and r['verified_bpb'] is None for r in report['records']))
        self.assertIsNone(report['summary']['recommended_run_id'])
        self.assertEqual(snapshot(self.source),before);self.assertEqual(git('status','--porcelain'),status)
        self.assertFalse((self.root/'executed').exists())


if __name__=='__main__':unittest.main()
