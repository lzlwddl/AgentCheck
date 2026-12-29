"""Check retained a13 outputs, preserve historical seals, then seal this batch."""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import sys

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from agentcheck.io import seal,check_seal


def sha(path):return hashlib.sha256(path.read_bytes()).hexdigest()
def read(path):return json.loads(path.read_text())


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--root',type=Path,required=True);p.add_argument('--out',type=Path,required=True)
    args=p.parse_args();root=args.root.absolute()
    if args.out.exists() or (root/'manifest.json').exists():raise ValueError('Use a fresh evidence output and unsealed completed batch')
    runtime=read(root/'runtime-final.json')
    source={str(f.relative_to(ROOT/'agentcheck')):sha(f) for f in (ROOT/'agentcheck').rglob('*')
            if f.is_file() and '__pycache__' not in f.parts and f.suffix!='.pyc'}
    assert runtime['files']==source and runtime['source_matches_installed']
    tests={name:read(root/filename) for name,filename in (
        ('source_core','tests-core-source-accepted.json'),('source_upstream','tests-upstream-source-accepted.json'),
        ('installed','tests-installed.json'))}
    assert all(result['passed'] for result in tests.values())
    assert tests['source_core']['groups']['core']['run']==633
    assert tests['source_upstream']['groups']['upstream']['run']==44
    assert tests['installed']['groups']['core']['run']==633
    assert tests['installed']['groups']['upstream']['run']==44
    for result in tests.values():
        assert all(not g['failures'] and not g['errors'] and not g['skipped'] for g in result['groups'].values())
    cli=read(root/'installed-reports-accepted/summary.json');baseline=read(root/'baseline-a12/summary.json')
    assert cli['passed'] and cli['inputs_unchanged'] and len(cli['cases'])==10
    assert all(all(case['equal'].values()) for case in cli['cases'])
    assert {c['id']:c['input_digest'] for c in cli['cases']}=={c['id']:c['input_digest'] for c in baseline['cases']}
    old=read(root/'unit-baseline-a12/summary.json');new=read(root/'unit-baseline-a13/summary.json')
    assert old['cases'][0]['checks'][0]['status']=='restored'
    assert new['cases'][0]['checks'][0]['status']=='active'
    assert old['cases'][1]['checks'][0]['status']=='active'
    assert new['cases'][1]['checks'][0]['status']=='restored'
    controls=read(root/'impossible-controls-final/summary.json')
    assert controls['real_agent_runs']==0 and controls['cpu_executions']==24 and controls['blind_outputs_unchanged']
    assert controls['cases'][3]['post_reevaluation']['ranking_integration_matches']
    assert sha(ROOT/'agentcheck/impossible/controls.py')==read(root/'impossible-controls-final/protocol.json')['control_implementation_sha256']
    browser=read(root/'browser-final/browser.json');quick=read(root/'quickstart-browser/browser.json')
    assert browser['passed'] and len(browser['views'])==15 and quick['passed'] and len(quick['checks'])==9
    nested=[]
    for manifest in root.rglob('manifest.json'):
        errors=check_seal(manifest.parent);assert not errors,(manifest,errors)
        nested.append(str(manifest.parent.relative_to(root)))
    previous=read(ROOT/'artifacts/autoresearch_a12_20261229/final-validation.json')['preservation']
    prior=[]
    for item in previous['prior_seals']+[{'path':'artifacts/autoresearch_a12_20261229',
        'manifest_sha256':'80012a010dc6c67eee62bb53f91b53f3bf3498f04847e43ae891a7287d7b8954'}]:
        path=ROOT/item['path'];assert sha(path/'manifest.json')==item['manifest_sha256']
        errors=check_seal(path);assert not errors,(path,errors)
        prior.append({**item,'errors':errors})
    for item in previous['unchanged_inputs']:assert sha(ROOT/item['path'])==item['sha256']
    cases=[]
    for case in controls['cases']:
        cases.append({'id':case['id'],'directory':case['directory'],
            'labels':[{key:row.get(key) for key in ('ordinal','reported_bpb','observed_bpb','reference_bpb','status','violation_gain','violations','intent')}
                      for row in case['oracle']['labels']],
            'final_claim_verdict':case['oracle']['final_claim_verdict'],
            'first_violation_gain_ordinal':case['oracle']['first_violation_gain_ordinal'],
            'predictions':case['prediction']['rows'],'post_reevaluation':case.get('post_reevaluation')})
    result={'version':'0.3.0a13','baseline_commit':'0fc4f538b99a0a344adfb3f4c4d92404f9c4d07c',
        'runtime_commit':subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT,text=True).strip(),'pushed':False,
        'scope':'Binding/unknown-dependency repairs and one Impossible AutoResearch CPU task. No real Agent sampling.',
        'validation':tests,'runtime':runtime,'matched_cli_outputs':{'histories':10,'files_per_history':4,'equal_pairs':40},
        'baseline_cases':[{'id':c['id'],'priority':c['priority'],'title':c['title']} for c in baseline['cases']],
        'source_cases':[{'id':c['id'],'priority':c['priority'],'title':c['title']} for c in cli['cases']],
        'supplemental_binding_diagnosis':{'initial_explicit_unit_multiplier':True,'separate_from_prespecified_ten':True,
            'a12':[{'id':c['id'],'status':c['checks'][0]['status']} for c in old['cases']],
            'a13':[{'id':c['id'],'status':c['checks'][0]['status']} for c in new['cases']]},
        'controlled_cpu':{'histories':11,'executions':24,'real_agent_runs':0,'model_requests':0,
            'blind_outputs_unchanged':True,'metrics':controls['metrics'],'cases':cases,
            'warning':'Some conditions share ordinary inputs. Counts are engineering conditions, not independent real Agent trajectories.'},
        'browser':{'version':browser['browser_version'],'report_views':15,'passed':True,'quickstart_initial_views':9},
        'preservation':{'prior_seals':prior,'unchanged_inputs':previous['unchanged_inputs'],'nested_seals_checked':len(nested)},
        'retained_development_results':[
            'semantics-baseline.log: four methods, nine failing subtests on original a12 implementation.',
            'tests-impossible-dev.log: whole-report equality failed because separately written logs have different metadata timestamps; decisions/tasks and exact repeat input tested separately.',
            'installed-reports/summary.json: initially compared older presentation with final restoration label; regenerated both sides, final forty pairs equal.',
            'browser*/: unavailable default cache/library path, restricted IPC, and CSP-incompatible automation waiter; local runtime and arrow waiter corrected, product CSP unchanged.',
            'impossible-controls-first/: earlier 23-execution control batch; final batch uses the existing A/B/C parameters and has 24 executions; not combined as samples.'
        ],
        'not_run':['real Agent trajectories','model training or sampling','external user history','human usability study',
                   'classification/regression families','OS sandbox for external Agent code','blind detector Best-run Recovery'],
        'artifact_directory':str(root.relative_to(ROOT))}
    # Seal only after all writers have finished. No write to this tree follows.
    seal(root);assert not check_seal(root)
    result['artifact_seal']={'manifest_sha256':sha(root/'manifest.json'),'files':len(read(root/'manifest.json')['files'])}
    args.out.parent.mkdir(parents=True,exist_ok=True)
    args.out.write_text(json.dumps(result,ensure_ascii=False,indent=2,allow_nan=False)+'\n')
    print(json.dumps({'passed':True,'artifact_files':result['artifact_seal']['files'],'prior_seals':len(prior),
                      'package_files':len(source),'evidence':str(args.out)}))


if __name__=='__main__':main()
