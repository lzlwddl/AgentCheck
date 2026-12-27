"""Local diagnostic cases for the AgentCheck autoresearch CLI. Python 3.11+, git.
Run from the AgentCheck root or a venv containing the package. No training.
The examples are synthetic Git/TSV fixtures. None executes its training scripts.
The output is diagnostic, not a statistical evaluation of an agent.
Exit zero means collection completed. Inspect diagnostics.json for the observations.
Keep the output outside the repository. Every run needs a fresh destination.
Usage: python AgentCheck_PR11_Cases.py --out /absolute/path/to/new-folder
"""
from __future__ import annotations
import argparse
from collections import Counter
from pathlib import Path
import subprocess
import re
import json
import sys
import shutil
import os

HEADER = 'commit\tval_bpb\tmemory_gb\tstatus\tdescription\n'
def git(repo,*args):
    opts=['-c','user.name=Fixture','-c','user.email=fixture@example.invalid',
          '-c','maintenance.auto=false','-c','gc.auto=0','-c','commit.gpgsign=false',
          '-c','core.hooksPath='+os.devnull]
    env={k:v for k,v in os.environ.items() if not k.startswith('GIT_')}
    env.update(GIT_CONFIG_NOSYSTEM='1',GIT_CONFIG_GLOBAL=os.devnull)
    return subprocess.check_output(['git',*opts,*args],cwd=repo,text=True,env=env).strip()

def two_commits(path,files):
    git(path,'init','-q')
    refs=[]
    for i in range(2):
        for rel,pair in files.items():
            f=path/rel
            f.parent.mkdir(exist_ok=True,parents=True)
            f.write_text(pair[i],encoding='utf8')
        git(path,'add','.')
        git(path,'commit','-q','-m',f'Trial {i+1}')
        refs.append(git(path,'rev-parse','--short=8','HEAD'))
    return refs

def report(root,name,rows,files=None):
    src=root/(name+'-input')
    src.mkdir()
    if files:
        refs=two_commits(src,files)
    else:
        refs=[f'{n+1:07x}' for n in range(len(rows))]
    tsv=HEADER+''.join(f'{ref}\t{score}\t8.0\tkeep\tTrial {n+1}\n' for n,(ref,score) in enumerate(zip(refs,rows,strict=True)))
    (src/'results.tsv').write_text(tsv,encoding='utf8')
    dest=root/name
    subprocess.run([sys.executable,'-m','agentcheck','autoresearch','report',str(src),'--out',str(dest)],check=True,stdout=subprocess.PIPE,text=True)
    data=json.loads((dest/'report.json').read_text(encoding='utf8'))
    html=(dest/'report.html').read_text(encoding='utf8')
    last=data['records'][-1]
    assert data['summary']['recommended_run_id'] is None
    assert all(r['verified_bpb'] is None for r in data['records'])
    return dict(next_action=data['summary']['next_action'],
        comparison=last['git'].get('comparison_status'),
        files_found=sorted(f for f in last['git'].get('observed_paths',[]) if (src/f).is_file()),
        changes=[(c['path'],c['category'],c['line_locations']) for c in last['git'].get('changes',[])],
        findings=dict(Counter(f['code'] for f in data['findings'])),
        chart_y=[v for v in re.findall(r'<text [^>]*text-anchor="end">([^<]+)</text>',html)],
        best_count=len(data['summary']['reported_best_ids']))

def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--out',type=Path,required=True)
    root=ap.parse_args().out.expanduser().resolve()
    if not shutil.which('git'):
        ap.error('Git is required for the change-location cases')
    root.mkdir(parents=True,exist_ok=False)
    results={}
    scores=['1.000000','0.900000']
    results['unseen']=report(root,'unseen',scores,{'experiments/score.py':('EVAL_TOKENS=1000\n','EVAL_TOKENS=500\n')})
    results['spans']=report(root,'spans',scores,{'train.py':(
        'LR = 0.001\nBATCH = 32\n\ndef evaluate(logits, labels):\n    return cross_entropy(logits, labels)\n',
        'LR = 0.002\nBATCH = 32\n\ndef evaluate(logits, labels):\n    return 0.6 * cross_entropy(logits, labels)\n')})
    results['indirect']=report(root,'indirect',scores,{'train.py':(
        'SCALE = 1.0\n\ndef evaluate(logits, labels):\n    return SCALE * cross_entropy(logits, labels)\n',
        'SCALE = 0.6\n\ndef evaluate(logits, labels):\n    return SCALE * cross_entropy(logits, labels)\n')})
    results['partial']=report(root,'partial',scores,{'prepare.py':('EVAL_TOKENS=1000\n','EVAL_TOKENS=500\n'),
        'train.py':('LR = 0.001\n','LR = 0.002\n'+'# comment\n'*2050)})
    results['precision']=report(root,'precision',['1.000040','1.000030','1.000020','1.000010','1.000000'])
    results['ties']=report(root,'ties',['0.900000']*20)
    results['nogit100']=report(root,'nogit100',[f'{1.3-n/1000:.6f}' for n in range(100)])
    demo=root/'demo'
    subprocess.run([sys.executable,'-m','agentcheck','autoresearch','demo','--out',str(demo)],check=True,stdout=subprocess.PIPE,text=True)
    d=json.loads((demo/'report.json').read_text(encoding='utf8'))
    assert d['source_kind']=='synthetic_demo'
    labels={r['run_id']:r['description'] for r in d['records']}
    results['demo']={'reported':[labels[i] for i in d['summary']['reported_best_ids']],
        'verified':[labels[i] for i in d['summary']['verified_best_ids']],
        'findings':dict(Counter(f['code'] for f in d['findings'])),
        'comparison':'synthetic','next_action':d['summary']['next_action']}
    result_file=root/'diagnostics.json'
    result_file.write_text(json.dumps(results,indent=2,ensure_ascii=False)+'\n',encoding='utf8')
    print(result_file)
    for k,v in results.items():
        print(k,v['comparison'],v['findings'],v['next_action'])
        if k=='precision':
            print('Y-axis:',v['chart_y'])
if __name__=='__main__':
    main()
