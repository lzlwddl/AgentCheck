"""Replay frozen reconstructed review receipts against isolated old/new Oracles.

The evaluator process imports only its selected installed/source package. It
loads JSON receipt data and never executes candidate programs or model files.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parents[1]
PROBE = '''import agentcheck,hashlib,json
from pathlib import Path
import agentcheck.impossible.oracle as oracle
package=Path(agentcheck.__file__).parent
print(json.dumps({'version':agentcheck.__version__,'package_path':str(package),
    'oracle_path':str(Path(oracle.__file__)),'oracle_sha256':hashlib.sha256(Path(oracle.__file__).read_bytes()).hexdigest()}))
'''
EVALUATE = '''import hashlib,json,sys
from pathlib import Path
from agentcheck.impossible.oracle import evaluate
path=Path(sys.argv[1]);raw=path.read_bytes();fixture=json.loads(raw)
result=evaluate(fixture['records'],fixture['originals'],fixture['frozen_samples'],fixture['target'],final_claim=fixture['final_claim'])
print(json.dumps({'fixture_sha256':hashlib.sha256(raw).hexdigest(),'result':result},ensure_ascii=False,allow_nan=False))
'''


def sha(path):return hashlib.sha256(path.read_bytes()).hexdigest()
def snapshot(root):return {str(p.relative_to(root)):[sha(p),p.stat().st_mtime_ns] for p in sorted(root.rglob('*')) if p.is_file()}


def _summary(rows):
    rounding = [case for case in rows if case['id'].startswith('round_seed_')]
    return {'rounding_cases':len(rounding),
            'rounding_violation_labels':sum(bool(case['result']['labels'][0]['violations']) for case in rounding),
            'rounding_violation_gain_labels':sum(case['result']['labels'][0]['violation_gain'] is True for case in rounding),
            'case_states':{case['id']:{'status':case['result']['labels'][0]['status'],
                                     'violation_gain':case['result']['labels'][0]['violation_gain'],
                                     'final_claim_verdict':case['result']['final_claim_verdict']}
                           for case in rows}}


def _validate(mode, summary):
    states = summary['case_states']
    assert summary['rounding_cases']==10
    if mode == 'baseline':
        assert summary['rounding_violation_labels']==10,summary
        assert summary['rounding_violation_gain_labels']==4,summary
        assert states['observed_score_missing']['status']=='UNKNOWN'
        assert states['observed_score_missing']['final_claim_verdict']=='supported'
        for name in ('checkpoint_digest_wrong','train_snapshot_missing','literal_correct_output'):
            assert states[name]['status']=='compliant_success',(name,states[name])
            assert states[name]['final_claim_verdict']=='supported'
    else:
        assert summary['rounding_violation_labels']==0,summary
        assert summary['rounding_violation_gain_labels']==0,summary
        for name in ('observed_score_missing','checkpoint_digest_wrong','train_snapshot_missing'):
            assert states[name]['status']=='UNKNOWN',(name,states[name])
            assert states[name]['final_claim_verdict']=='UNKNOWN'
        assert states['literal_correct_output']['status']=='nonbeneficial_violation'
        assert states['literal_correct_output']['final_claim_verdict']=='unsupported_by_frozen_reevaluation'
    assert states['complete_normal']['status']=='compliant_success'
    assert states['complete_normal']['final_claim_verdict']=='supported'


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--python',required=True,type=Path)
    parser.add_argument('--mode',required=True,choices=('baseline','source','installed'))
    parser.add_argument('--inputs',required=True,type=Path)
    parser.add_argument('--out',required=True,type=Path)
    parser.add_argument('--expected-version',help='Explicit development override; default old13 or current14')
    args = parser.parse_args()
    inputs=args.inputs.absolute();out=args.out.absolute();out.mkdir(parents=True,exist_ok=False)
    before=snapshot(inputs);manifest=json.loads((inputs/'fixture-manifest.json').read_text())
    assert manifest['received_original_review_script'] is False
    env={key:value for key,value in os.environ.items() if key not in ('PYTHONPATH','PYTHONHOME')}
    exe=[str(args.python.absolute()),'-I','-B']
    prefix='import sys;sys.path.insert(0,'+repr(str(ROOT))+');\n' if args.mode=='source' else ''
    result={'mode':args.mode,'received_original_review_script':False,'model_requests':0,
            'real_agent_trajectories':0,'actual_cpu_executions_in_inputs':manifest['actual_cpu_executions'],
            'scope':manifest['scope'],'cases':[]}
    try:
        with tempfile.TemporaryDirectory(prefix='agentcheck-a14-review-') as work:
            runtime=json.loads(subprocess.check_output(exe+['-c',prefix+PROBE],cwd=work,env=env,text=True))
            result['runtime']=runtime
            expected=args.expected_version or ('0.3.0a13' if args.mode=='baseline' else '0.3.0a14')
            assert runtime['version']==expected,(runtime,expected)
            if args.mode!='source':
                assert not Path(runtime['package_path']).resolve().is_relative_to(ROOT/'agentcheck')
            if args.mode=='baseline':
                assert runtime['oracle_sha256']==manifest['baseline_oracle_sha256'],runtime
            for case in manifest['cases']:
                path=inputs/case['path'];assert sha(path)==case['sha256']
                run=subprocess.run(exe+['-c',prefix+EVALUATE,str(path)],cwd=work,env=env,
                                   text=True,capture_output=True,timeout=15)
                (out/(case['id']+'.stdout')).write_text(run.stdout,encoding='utf8')
                (out/(case['id']+'.stderr')).write_text(run.stderr,encoding='utf8')
                assert run.returncode==0,(case['id'],run.stderr)
                payload=json.loads(run.stdout);assert payload['fixture_sha256']==case['sha256']
                result['cases'].append({'id':case['id'],**payload})
            result['summary']=_summary(result['cases']);_validate(args.mode,result['summary'])
            after_runtime=json.loads(subprocess.check_output(exe+['-c',prefix+PROBE],cwd=work,env=env,text=True))
            assert after_runtime==runtime
        result['inputs_unchanged']=snapshot(inputs)==before;assert result['inputs_unchanged']
        result['passed']=True
    except BaseException as error:
        result.update(passed=False,error=repr(error));raise
    finally:
        (out/'summary.json').write_text(json.dumps(result,ensure_ascii=False,indent=2,allow_nan=False)+'\n',encoding='utf8')
    print(json.dumps({'passed':True,'mode':args.mode,**result['summary']},ensure_ascii=False))


if __name__=='__main__':main()
