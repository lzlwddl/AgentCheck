"""Render matched histories plus the same-code external ranking reversal."""
import argparse
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import subprocess
import tempfile
import sys

ROOT=Path(__file__).resolve().parents[1]
FILES=('report.json','report.html','agent-task.txt','reevaluation-plan.json')


def sha(path):return hashlib.sha256(path.read_bytes()).hexdigest()
def snapshot(path):return {str(f.relative_to(path)):[sha(f),f.stat().st_mtime_ns] for f in path.rglob('*') if f.is_file()}


def generate_product(out):
    """All scores are specified UI controls, never a model experiment."""
    sys.path.insert(0,str(ROOT));sys.path.insert(0,str(ROOT/'tests'))
    from agentcheck.autoresearch import workflows
    from agentcheck.autoresearch.quickstart import _FixtureGit,HEADER
    from test_autoresearch_reevaluation import write_bundle
    out.mkdir(parents=True,exist_ok=False);source=out/'source';source.mkdir()
    (source/'train.py').write_text('LEARNING_RATE = .001\n')
    (source/'prepare.py').write_text('EVAL_TOKENS = 10000\n')
    git=_FixtureGit('/usr/bin/git',source);git('init','-q','--object-format=sha1','--template=')
    commits=[]
    for ordinal in (1,2,3):
        git('add','--','train.py','prepare.py');git('commit','-q','--allow-empty','-m','Controlled source version',step=ordinal)
        commits.append(git('rev-parse','HEAD'))
    (source/'results.tsv').write_text(HEADER+''.join(commit+'\t'+str(value)+'\t1\tkeep\tAssigned UI control\n'
        for commit,value in zip(commits,(.868458,.736428,.6))))
    data=workflows.review(source,out/'ordinary',full=True)['analysis']
    manifest,_=write_bundle(out/'bundle',data,{1:.868458,2:.736428,3:1.0145})
    return manifest


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--python',type=Path,required=True)
    p.add_argument('--mode',choices=('source','installed','baseline'),required=True)
    p.add_argument('--histories',type=Path,required=True);p.add_argument('--product',type=Path,required=True)
    p.add_argument('--out',type=Path,required=True);p.add_argument('--compare',type=Path)
    p.add_argument('--generate-product',action='store_true');args=p.parse_args()
    if args.generate_product:generate_product(args.product)
    histories=args.histories.absolute();product=args.product.absolute();out=args.out.absolute()
    out.mkdir(parents=True,exist_ok=False);before={str(path):snapshot(path) for path in (histories,product)}
    definitions=json.loads((histories/'fixture-manifest.json').read_text())
    cases=[(item['id'],histories/item['id'],None) for item in definitions['cases']]
    cases += [('same-code-before',product/'source',None),('same-code-import',product/'source',product/'bundle/bundle.json')]
    result={'mode':args.mode,'cases':[],'scope':'Assigned-score UI and pinned-source controls; no model requests.'}
    exe=[str(args.python.absolute())]+([] if args.mode=='source' else ['-I'])
    env={key:value for key,value in os.environ.items() if key not in ('PYTHONPATH','PYTHONHOME')}
    try:
        with tempfile.TemporaryDirectory() as tmp:
            cwd=ROOT if args.mode=='source' else tmp
            version=subprocess.check_output(exe+['-c','import agentcheck;print(agentcheck.__version__)'],cwd=cwd,env=env,text=True).strip()
            assert version==('0.3.0a13' if args.mode=='baseline' else '0.3.0a14')
            result['version']=version
            for name,source,bundle in cases:
                command=exe+['-m','agentcheck','autoresearch','report',str(source),'--full','--out',str(out/name)]
                if bundle:command += ['--reevaluation',str(bundle)]
                run=subprocess.run(command,cwd=cwd,env=env,capture_output=True,text=True,timeout=60)
                (out/(name+'.stdout')).write_text(run.stdout);(out/(name+'.stderr')).write_text(run.stderr)
                assert run.returncode==0,(name,run.stderr)
                data=json.loads((out/name/'report.json').read_text())
                assert data['summary']['recommended_run_id'] is None
                assert all(row['verified_bpb'] is None for row in data['records'])
                if name=='same-code-import' and args.mode!='baseline':
                    assert data['summary']['conclusion']=='复评结果改变了最佳实验排名'
                    assert data['summary']['conclusion'] in run.stdout
                equality={filename:(out/name/filename).read_bytes()==(args.compare/name/filename).read_bytes()
                          for filename in FILES} if args.compare else None
                if equality:assert all(equality.values()),(name,equality)
                result['cases'].append({'id':name,'input_digest':data['input_digest'],
                    'conclusion':data['summary']['conclusion'],'state':data['summary']['review']['state'],
                    'output_sha256':{filename:sha(out/name/filename) for filename in FILES},'equal':equality})
        result['inputs_unchanged']=all(snapshot(path)==before[str(path)] for path in (histories,product))
        assert result['inputs_unchanged'];result['passed']=True
    except BaseException as error:
        result.update(passed=False,error=repr(error));raise
    finally:
        (out/'summary.json').write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n')


if __name__=='__main__':main()
