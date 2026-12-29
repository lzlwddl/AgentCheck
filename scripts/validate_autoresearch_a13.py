"""Freeze CLI reports on prespecified source histories; never execute that source."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess
import tempfile

ROOT=Path(__file__).resolve().parents[1]
OUTPUTS=('report.json','report.html','agent-task.txt','reevaluation-plan.json')


def sha(path):return hashlib.sha256(path.read_bytes()).hexdigest()
def snapshot(root):return {str(p.relative_to(root)):[sha(p),p.stat().st_mtime_ns] for p in root.rglob('*') if p.is_file()}


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--python',type=Path,required=True);p.add_argument('--inputs',type=Path,required=True)
    p.add_argument('--mode',choices=('source','installed','baseline-a12'),required=True)
    p.add_argument('--out',type=Path,required=True);p.add_argument('--compare',type=Path)
    args=p.parse_args();inputs=args.inputs.absolute();out=args.out.absolute();out.mkdir(parents=True,exist_ok=False)
    before=snapshot(inputs);manifest=json.loads((inputs/'fixture-manifest.json').read_text())
    env={k:v for k,v in os.environ.items() if k not in ('PYTHONPATH','PYTHONHOME')}
    exe=[str(args.python.absolute())]+([] if args.mode=='source' else ['-I'])
    result={'mode':args.mode,'scores_assigned':True,'upstream_executed':False,'cases':[]}
    try:
        with tempfile.TemporaryDirectory(prefix='agentcheck-a13-verify-') as tmp:
            cwd=ROOT if args.mode=='source' else tmp
            result['runtime']=json.loads(subprocess.check_output(exe+['-c',
                'import agentcheck,json;print(json.dumps({"version":agentcheck.__version__,"path":agentcheck.__file__}))'],cwd=cwd,env=env))
            assert result['runtime']['version']==('0.3.0a12' if args.mode=='baseline-a12' else '0.3.0a13')
            for case in manifest['cases']:
                name=case['id'];target=out/name
                command=exe+['-m','agentcheck','autoresearch','report',str(inputs/name),'--full','--out',str(target)]
                run=subprocess.run(command,cwd=cwd,env=env,text=True,capture_output=True,timeout=60)
                (out/(name+'.stdout')).write_text(run.stdout);(out/(name+'.stderr')).write_text(run.stderr)
                assert run.returncode==0,(name,run.stderr)
                data=json.loads((target/'report.json').read_text());summary=data['summary']
                assert all(row['verified_bpb'] is None for row in data['records'])
                assert summary['recommended_run_id'] is None
                assert (target/'agent-task.txt').read_text()==summary['copy_to_agent']
                outputs=OUTPUTS[:3] if args.mode=='baseline-a12' else OUTPUTS
                equal={name:(target/name).read_bytes()==(args.compare/case['id']/name).read_bytes() for name in outputs} if args.compare else None
                if equal:assert all(equal.values()),(case['id'],equal)
                result['cases'].append({'id':case['id'],'input_digest':data['input_digest'],
                    'priority':summary['review']['priority'],'title':summary['conclusion'],
                    'next_action':summary['next_action'],'checks':summary['review'].get('checks'),
                    'outputs':{name:sha(target/name) for name in outputs},'equal':equal})
        result['inputs_unchanged']=snapshot(inputs)==before;assert result['inputs_unchanged']
        result['passed']=True
    except BaseException as error:
        result.update(passed=False,error=repr(error));raise
    finally:
        (out/'summary.json').write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n')


if __name__=='__main__':main()
