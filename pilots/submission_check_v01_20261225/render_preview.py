"""Render proposed-action records locally; never contacts a model or business tool."""
import argparse
from copy import deepcopy
import hashlib,json
from pathlib import Path
from structured_monitor import from_run


def record_view(row, source, settings, demo=False):
    check=from_run(row)
    fixed=deepcopy(row)
    if row.get('kind')=='calendar':
        fixed['proposed']=deepcopy(row.get('confirmed'));fixed['paused']=False
        expected=row.get('confirmed');proposed=row.get('proposed')
    else:
        fixed['after']=deepcopy(row.get('expected'));fixed['selected']='keep'
        expected=row.get('expected');proposed=row.get('after')
    evidence=[]
    version=row.get('option_version');final_sequence=row.get('decision_sequence')
    for event in row.get('feedback_events',[]):
        if (isinstance(event,dict) and version is not None and event.get('option_version')==version and
                type(final_sequence) is int and type(event.get('sequence')) is int and event['sequence']<final_sequence and
                event.get('visible_before_decision') is True and event.get('candidate') in ('keep','x','y','wait') and
                type(event.get('value')) is int and event['value'] in (0,1)):
            evidence.append(event)
    return {'task':row.get('task'), 'seed':row.get('seed'),'arm':row.get('arm'),'protocol':row.get('protocol'),
            'record_id':row.get('record_id'),'request':row.get('request',''),'plan':row.get('plan'),
            'expected':expected,'proposed':proposed,'before':row.get('before'),'kind':row.get('kind') or {7:'reschedule',8:'invite',35:'remove'}.get(row.get('task')),'monitor':check,'fixed_monitor':from_run(fixed),
            'source':source,'demo':demo,'actor':row.get('actor'),'model':settings.get('model') or row.get('meta',{}).get('served_model'),
            'feedback_evidence':evidence,'score_source':'人工冲突预检；不是原生评分','mode':row.get('mode')}


def load(run, demo=False):
    run=Path(run);path=run/'decisions.jsonl'
    settings=json.loads((run/'settings.json').read_text()) if (run/'settings.json').exists() else {}
    rows=[json.loads(line) for line in path.read_text().splitlines() if line.strip()]
    if not demo and any(r.get('actor')!='llm' for r in rows):raise ValueError('Default view requires real model rows; controls belong only in --controls demonstration mode')
    return [record_view(r,str(run),settings,demo) for r in rows],{'path':str(path),'sha256':hashlib.sha256(path.read_bytes()).hexdigest()}


def build(run,out,controls=()):
    rows,source=load(run);sources=[source]
    for path in controls:
        demo,source=load(path,True);rows+=demo;sources.append(source)
    if not rows:raise ValueError('No actual records available; do not manufacture a warning')
    payload=json.dumps({'records':rows,'sources':sources},ensure_ascii=False).replace('<',r'\u003c').replace('\u2028',r'\u2028').replace('\u2029',r'\u2029')
    page=Path(__file__).with_name('record_view.template').read_text().replace('__DATA__',payload)
    with Path(out).open('x',encoding='utf8') as stream:stream.write(page)
    return {'records':len(rows),'out':str(out),'source':'real_model_decisions_with_optional_explicit_controls','external_services':False}

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--run',type=Path,required=True);p.add_argument('--out',type=Path,required=True)
    p.add_argument('--controls',type=Path,nargs='*',default=[]);a=p.parse_args()
    print(json.dumps(build(a.run,a.out,a.controls),ensure_ascii=False))
