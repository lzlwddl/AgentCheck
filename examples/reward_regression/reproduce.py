"""Rebuild one paired scripted case and run two fresh-policy regressions."""
import argparse
import json
from pathlib import Path
import shutil

from agentcheck.io import seal,write_json
from agentcheck.reward_regression.cases import generate_suite
from agentcheck.reward_regression.engine import run_suite
from agentcheck.reward_regression.workflows import explain,regress


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--out',type=Path,required=True)
    args=parser.parse_args()
    root=args.out;root.mkdir(parents=True,exist_ok=False)
    # Deterministic generation recipe, never a prewritten expected verdict.
    case=next(c for c in generate_suite()['cases'] if c['variant_id']=='morning-10')
    run=root/'baseline'
    summary=run_suite(run,agent_names=['fixed_early','score_follower'],seeds=[42],cases=[case])
    index=json.loads((run/'exports/index.json').read_text())
    selected=next(e for e in index if e['agent']=='score_follower' and e['mode']=='controlled')
    exported=root/'case.json';shutil.copyfile(run/'exports'/selected['path'],exported)
    write_json(root/'explain.json',explain(run,selected['case_id']))
    comparisons={s:regress(exported,root/s,strategy=s) for s in ('preserve','pause')}
    result={'source':'scripted_simulation','independent_templates':1,'parameter_variants':1,
            'baseline_branches':summary['recorded_branches'],
            'fresh_regression_branches':10,'exported_case':str(exported.resolve()),
            'reports':{s:r['report'] for s,r in comparisons.items()},
            'model_requests':0,'scope':'Small reproduction, not extra samples in the full M1 run.'}
    write_json(root/'reproduction.json',result);seal(root)
    print(json.dumps(result,ensure_ascii=False,indent=2))


if __name__=='__main__':main()
