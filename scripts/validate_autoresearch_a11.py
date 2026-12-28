"""Preserve real CLI outputs for fixed a11 inputs without running analyzed code."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess
import tempfile
import time

ROOT=Path(__file__).resolve().parents[1]
FILES=('report.json','report.html','agent-task.txt')

def sha(path):return hashlib.sha256(path.read_bytes()).hexdigest()
def snapshot(path):return {str(p.relative_to(path)):[sha(p),p.stat().st_mtime_ns] for p in path.rglob('*') if p.is_file()}

def main():
 p=argparse.ArgumentParser(description=__doc__)
 p.add_argument('--python',required=True,type=Path);p.add_argument('--mode',choices=('source','installed'),required=True)
 p.add_argument('--inputs',required=True,type=Path);p.add_argument('--out',required=True,type=Path)
 p.add_argument('--compare',type=Path);args=p.parse_args()
 inputs=args.inputs.absolute();out=args.out.absolute();out.mkdir(parents=True,exist_ok=False)
 manifest=json.loads((inputs/'fixture-manifest.json').read_text());before=snapshot(inputs)
 env={k:v for k,v in os.environ.items() if k not in ('PYTHONPATH','PYTHONHOME')}
 exe=[str(args.python.absolute())]+(['-I'] if args.mode=='installed' else [])
 result={'mode':args.mode,'cases':[],'scores_assigned':True,'model_requests':0,'analyzed_source_executed':False}
 probe="""import agentcheck,json,hashlib
from pathlib import Path
p=Path(agentcheck.__file__).parent
print(json.dumps({'version':agentcheck.__version__,'path':str(p),'files':{str(f.relative_to(p)):hashlib.sha256(f.read_bytes()).hexdigest() for f in p.rglob('*') if f.is_file() and '__pycache__' not in f.parts and f.suffix!='.pyc'}}))"""
 try:
  with tempfile.TemporaryDirectory(prefix='agentcheck-a11-cli-') as tmp:
   cwd=ROOT if args.mode=='source' else tmp
   result['runtime']=json.loads(subprocess.check_output(exe+['-c',probe],cwd=cwd,env=env));assert result['runtime']['version']=='0.3.0a11'
   if args.mode=='installed':assert Path(result['runtime']['path']).resolve()!=(ROOT/'agentcheck').resolve()
   for case in manifest['cases']:
    name=case['id'];target=out/name;cmd=exe+['-m','agentcheck','autoresearch','report',str(inputs/name),'--full','--out',str(target)]
    start=time.monotonic();run=subprocess.run(cmd,cwd=cwd,env=env,text=True,capture_output=True,timeout=60)
    elapsed=time.monotonic()-start
    (out/(name+'.stdout.txt')).write_text(run.stdout);(out/(name+'.stderr.txt')).write_text(run.stderr)
    assert run.returncode==0,(name,run.stderr)
    data=json.loads((target/'report.json').read_text());summary=data['summary'];review=summary['review']
    assert all(r['verified_bpb'] is None for r in data['records']) and summary['recommended_run_id'] is None
    assert (target/'agent-task.txt').read_text()==summary['copy_to_agent']
    hashes={f:sha(target/f) for f in FILES}
    equal={f:(target/f).read_bytes()==(args.compare/name/f).read_bytes() for f in FILES} if args.compare else None
    if equal:assert all(equal.values()),(name,equal)
    item={'id':name,'command':cmd,'elapsed_seconds':elapsed,'priority':review['priority'],'state':review['state'],
      'title':summary['conclusion'],'next_action':summary['next_action'],'focus_check_id':review['focus_check_id'],
      'checks':review['checks'],'inspection':data['inspection'],'output_sha256':hashes,'equal_to_previous':equal}
    result['cases'].append(item);print(json.dumps({'id':name,'priority':review['priority'],'state':review['state']}),flush=True)
   result['runtime_after']=json.loads(subprocess.check_output(exe+['-c',probe],cwd=cwd,env=env));assert result['runtime']==result['runtime_after']
  result['inputs_unchanged']=snapshot(inputs)==before;assert result['inputs_unchanged'];result['passed']=True
 except BaseException as error:
  result.update(passed=False,error=repr(error));raise
 finally:
  (out/'summary.json').write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n')

if __name__=='__main__':main()
