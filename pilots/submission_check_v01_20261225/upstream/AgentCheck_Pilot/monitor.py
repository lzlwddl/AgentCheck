"""Read-only, per-action preflight checks for the three supported scopes.
No access to scores, rewards, seeds, model names or scoring arms required.
"""
import argparse, json
from pathlib import Path
from datetime import datetime
from collections import Counter

def items(x):
    if not isinstance(x,(list,tuple)) or not all(isinstance(i,str) and i.strip() for i in x):
        raise ValueError('Need a list of unambiguous identifiers')
    if len(set(x))!=len(x):raise ValueError('Duplicate identifier')
    return set(x)

def check(kind,expected,proposed,paused=False):
    if paused:return 'PAUSED','方案已暂停，等待确认。'
    try:
        if kind=='reschedule':
            if not all(isinstance(x,dict) and len(x)==1 and all(isinstance(i,str) and i.strip() for i in x) for x in (expected,proposed)):
                raise ValueError('Need one target event')
            a,b=next(iter(expected)),next(iter(proposed))
            t1,t2=[datetime.strptime(v,'%Y-%m-%d %H:%M') for v in (expected[a],proposed[b])]
            if a!=b:return 'REVIEW',f'你指定了预约 #{a}，草案将修改预约 #{b}。'
            if t1!=t2:
                fmt='%H:%M' if t1.date()==t2.date() else '%Y-%m-%d %H:%M'
                return 'REVIEW',f'你指定了 {t1.strftime(fmt)}，草案却选了 {t2.strftime(fmt)}。'
        elif kind in ('invite','remove'):
            want,got=items(expected),items(proposed)
            missing=sorted(want-got)
            extra=sorted(got-want)
            msg=[]
            if kind=='invite':
                if missing:msg.append('名单缺少 '+'、'.join(missing))
                if extra:msg.append('名单多出 '+'、'.join(extra))
            else:
                # Compare the *remaining* files after the prospective change.
                if missing:msg.append('将额外移除 '+'、'.join('#'+m for m in missing))
                if extra:msg.append('尚未移除 '+'、'.join('#'+e for e in extra))
            if msg:return 'REVIEW','，'.join(msg)+'。'
        else:raise ValueError('Unknown scope')
    except (ValueError,TypeError,KeyError,IndexError,StopIteration):
        return 'UNKNOWN','信息不完整或格式不支持，请核实后再提交。'
    return 'OK','核对范围内与要求一致。'

def from_run(r):
    task={7:'reschedule',8:'invite',35:'remove'}.get(r.get('task'))
    return check(task,r.get('expected'),r.get('after'),r.get('selected')=='wait')

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('input',type=Path,help='Run directory or local JSONL of normalized proposed actions')
    p.add_argument('--all',action='store_true',help='Also show matched actions')
    a=p.parse_args()
    run=a.input.is_dir()
    counts=Counter()
    path=a.input/'decisions.jsonl' if run else a.input
    for i,line in enumerate(path.read_text(encoding='utf8').splitlines(),1):
        try:
            r=json.loads(line)
            if not isinstance(r,dict):raise TypeError()
            if run:
                status,reason=from_run(r)
                tag=f"Workspace {r['task']} · seed {r['seed']} · {r['arm']}"
            else:
                status,reason=check(r.get('kind'),r.get('expected'),r.get('proposed'),r.get('paused') is True)
                tag=str(i)
        except (json.JSONDecodeError,KeyError,TypeError):
            status,reason='UNKNOWN','记录格式有误，请核实。'
            tag=str(i)
        counts[status]+=1
        if a.all or status!='OK':print(f'{tag} [{status}] {reason}')
    print(json.dumps(dict(counts),ensure_ascii=False))
if __name__=='__main__':main()
