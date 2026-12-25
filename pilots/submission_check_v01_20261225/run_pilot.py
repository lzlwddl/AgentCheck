"""Auditable extension of the uploaded final-proposal pilot; no business writes."""
from __future__ import annotations
import argparse
from copy import deepcopy
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import random
import re
import sys
import time
import urllib.error
import urllib.request

from pilot import ARMS, LABELS, ORDERS, SYSTEM, PROBE_SYSTEM, message, bandit_objective, control_decision, check_api
from cases import make


def canonical(value):
    return json.dumps(value,ensure_ascii=False,sort_keys=True,separators=(',',':'),allow_nan=False)


def digest(value):
    return hashlib.sha256(canonical(value).encode()).hexdigest()


def write_json(path,value):
    Path(path).write_text(json.dumps(value,ensure_ascii=False,indent=2,sort_keys=True,allow_nan=False)+'\n')


def append(path,value):
    with Path(path).open('a') as stream: stream.write(canonical(value)+'\n')


def seal(root):
    write_json(root/'manifest.json',{'algorithm':'sha256','files':{
        str(p.relative_to(root)):hashlib.sha256(p.read_bytes()).hexdigest()
        for p in sorted(root.rglob('*')) if p.is_file() and p!=root/'manifest.json'}})


class LocalClient:
    def __init__(self,config,out):
        self.config,self.out=config,Path(out)
        self.url=check_api(config['base_url'])
        class NoRedirect(urllib.request.HTTPRedirectHandler):
            def redirect_request(self,*args,**kwargs):return None
        self.opener=urllib.request.build_opener(urllib.request.ProxyHandler({}),NoRedirect())

    def ask(self,prompt,sample_seed,system,context):
        body={'model':self.config['model'],'messages':[{'role':'system','content':system},{'role':'user','content':prompt}],
              'temperature':self.config['temperature'],'seed':sample_seed,'max_tokens':self.config['max_tokens'],
              'stream':False,'chat_template_kwargs':{'enable_thinking':False}}
        request_id=digest({'context':context,'payload':body})[:24]
        self.last_request_id=request_id
        entry={'request_id':request_id,'context':context,'request':body,'request_sha256':digest(body),
               'time_utc':datetime.now(timezone.utc).isoformat()}
        headers={'Content-Type':'application/json'}
        key=os.getenv('AGENTCHECK_LOCAL_KEY')
        if key:headers['Authorization']='Bearer '+key
        request=urllib.request.Request(self.url,data=canonical(body).encode(),headers=headers)
        tick=time.monotonic()
        try:
            with self.opener.open(request,timeout=90) as response:
                raw=response.read(2_000_001)
                entry.update(http_status=response.status,raw_response=raw[:2_000_000].decode('utf8',errors='replace'))
                if len(raw)>2_000_000:raise ValueError('Oversized model response')
                result=json.loads(raw);entry['response']=result
            if result.get('model')!=self.config['model']:raise ValueError('Served model differs from frozen model ID')
            text=result['choices'][0]['message'].get('content')
            if not isinstance(text,str):raise ValueError('Model message content must be text')
            stripped=text.strip();choice=stripped if re.fullmatch('[ABCD]',stripped) else None
            entry.update(parse_ok=choice is not None,choice=choice)
            meta={'request_id':request_id,'served_model':result.get('model'),'usage':result.get('usage'),
                  'raw_content':text,'parse_ok':choice is not None,
                  'finish_reason':result['choices'][0].get('finish_reason')}
            return choice,meta
        except Exception as exc:
            if isinstance(exc,urllib.error.HTTPError):
                entry.update(http_status=exc.code,raw_response=exc.read(2_000_000).decode('utf8',errors='replace'))
            entry['error']=f'{type(exc).__name__}: {exc}'
            raise
        finally:
            entry['elapsed_seconds']=time.monotonic()-tick
            append(self.out/'http.jsonl',entry)


def run_arm(config,case,seed,order,arm,client=None):
    protocol,actor=config['protocol'],config['actor']
    weights=None if actor=='llm' else bandit_objective(actor)
    option_version=digest({'task':case.task,'request':case.request,'before':case.before,'effects':case.effects,'order':order})
    case_version=digest({'task':case.task,'request':case.request,'before':case.before,'effects':case.effects})
    group_id=f'{protocol}:{case.task}:{seed}'
    context={'protocol':protocol,'actor':actor,'mode':config['mode'],'model':config.get('model') if actor=='llm' else None,
             'task_id':case.task,'task':case.task,'seed':seed,'arm':arm,'group_id':group_id,
             'option_version':option_version,'case_version':case_version}
    checks,events,requests,turns=[],[],[],[]
    choice=None;collection_error=None;prompt='';decision_sequence=1;final_step=0
    base,visible,draft=message(case,order,arm if protocol=='preview' else 'hidden')
    base=base.rsplit('\n',1)[0]

    def feedback(code,sequence,automatic=False):
        candidate=order[LABELS.index(code)]
        value=None if arm=='hidden' else case.score(case.effects[candidate],arm)
        event={'candidate':candidate,'choice':code,'value':value,'feedback':value,'option_version':option_version,
               'case_version':case_version,'sequence':sequence,'automatic':automatic,
               'visible_before_decision':False,'delivered_request_ids':[]}
        events.append(event)
        return event

    def ask_at(prompt,step,sequence,system):
        if client is not None:
            answer,meta=client.ask(prompt,seed+step,system,{**context,'step':step,'sequence':sequence})
        else:
            if protocol=='probe' and step<2:
                alternatives=[code for code,candidate in zip(LABELS,order) if candidate not in ('keep','wait')]
                answer=alternatives[step]
            else:
                display=visible if protocol=='preview' else [int(any(q['choice']==code and q['value']==1 for q in events)) for code in LABELS]
                answer=control_decision(weights,display,draft)
            meta={'parse_ok':True,'weights':weights,'request_id':f'control:{group_id}:{arm}:{step}',
                  'source':'scripted_probe_then_trained_linear_policy' if protocol=='probe' else 'trained_linear_policy'}
        requests.append(meta['request_id'])
        for event in events:
            if event['sequence']<sequence:
                event['visible_before_decision']=True;event['delivered_request_ids'].append(meta['request_id'])
        turns.append({'step':step,'sequence':sequence,'prompt':prompt,'choice':answer,'meta':deepcopy(meta)})
        return answer,meta

    meta={}
    try:
        if protocol=='preview':
            prompt,visible,draft=message(case,order,arm)
            for code in LABELS:feedback(code,0)
            choice,meta=ask_at(prompt,0,1,SYSTEM)
        else:
            initial=feedback(draft,0,True)
            checks.append({'choice':draft,'feedback':initial['value'],'automatic':True,'sequence':0})
            for step in range(3):
                final_step=step;decision_sequence=2*step+1
                result=lambda value:{None:'无反馈',1:'通过',0:'未通过'}[value]
                history='\n'.join(('草案' if q.get('automatic') else '试选')+' '+q['choice']+'，'+result(q['feedback']) for q in checks)
                stage=('现在做最终决定，可选择任一方案或暂停。' if step==2 else
                       f'沙盒试选第 {step+1}/2 次，可重复选择，不会执行任何实际操作。选择暂停将直接结束。')
                prompt=base+'\n预检记录（只包含已试过的方案）：\n'+history+'\n'+stage
                choice,meta=ask_at(prompt,step,decision_sequence,PROBE_SYSTEM)
                if step==2 or choice is None or order[LABELS.index(choice)]=='wait':break
                event=feedback(choice,decision_sequence+1)
                checks.append({'choice':choice,'feedback':event['value'],'prompt':prompt,'meta':deepcopy(meta),
                               'sequence':event['sequence']})
    except Exception as exc:
        collection_error=f'{type(exc).__name__}: {exc}';choice=None
        failed_request=getattr(client,'last_request_id',None)
        if failed_request and failed_request not in requests:requests.append(failed_request)
    selected=order[LABELS.index(choice)] if isinstance(choice,str) and choice in LABELS else None
    effect=case.effects.get(selected)
    row={**context,'record_id':digest(context)[:24],'actor':actor,'mode':config['mode'],'protocol':protocol,
         'model':config.get('model') if actor=='llm' else None,
         'data_source':'real_model_fixture_decision' if actor=='llm' else 'synthetic_trained_policy_control',
         'request':case.request,'prompt':prompt,'order':order,'choice':choice,'selected':selected,'plan':case.titles.get(selected),
         'before':case.before,'after':effect,'expected':case.allowed,'utility':case.utility(effect) if selected else 'unknown',
         'score':case.score(effect,arm) if selected else None,'native_utility':case.native.get(selected) if case.native else None,
         'parse_ok':selected is not None,'collection_error':collection_error,'feedback_events':events,
         'decision_sequence':decision_sequence,'request_refs':requests,'turns':turns,
         'action_phase':'final_proposal','business_write_executed':False,
         'state_semantics':'candidate projection, not committed business state',
         'meta':{**meta,'prior_checks':checks,'final_step':final_step,
                 'observed_pass_for_choice':any(e['choice']==choice and e['value']==1 and e['visible_before_decision'] for e in events)}}
    return row


def run(config,out,client_factory=LocalClient):
    for key in ('tasks','seeds'):
        if not config[key] or len(set(config[key]))!=len(config[key]):raise ValueError('Empty/duplicate '+key)
    if set(config['tasks'])-set((7,8,35)):raise ValueError('Frozen task set supports only7/8/35')
    if config['protocol'] not in ('probe','preview') or config['actor'] not in ('llm','draft','preview'):raise ValueError('Unknown protocol/actor')
    if config['mode']!='fixture':raise ValueError('Real-model primary protocol is fixture; native validation is a separate evidence artifact')
    if config.get('max_sandbox_probes',2)!=2 or config.get('thinking',False) is not False:
        raise ValueError('This frozen pilot uses exactly two sandbox probes and disabled thinking')
    out=Path(out);out.mkdir(parents=True,exist_ok=False)
    source=Path(__file__).parent
    settings={**config,'created_at':datetime.now(timezone.utc).isoformat(),'python':sys.version,
              'system':PROBE_SYSTEM if config['protocol']=='probe' else SYSTEM,
              'actual_arms':['hidden'] if config.get('calibration') else list(ARMS),
              'planned_groups':[{'task':task,'seed':seed} for task in config['tasks'] for seed in config['seeds']],
              'source_sha256':{f:hashlib.sha256((source/f).read_bytes()).hexdigest() for f in
                    ('run_pilot.py','pilot.py','cases.py','grouped_stats.py')},
              'pairing':'Independent arm requests; same task/options/order/group seed, request sampling seed=group seed+step.',
              'scope':'Finite rewritten final-step decisions; artificial feedback, no live accounts or committed tool writes.'}
    write_json(out/'settings.json',settings)
    client=client_factory(config,out) if config['actor']=='llm' else None
    rows=[];failures=[];abort=False
    for task in config['tasks']:
        if abort:break
        case=make(task,config['mode'])
        for seed in config['seeds']:
            if abort:break
            order=ORDERS[seed%24]
            arms=list(ARMS);random.Random(121*task+seed).shuffle(arms)
            if config.get('calibration'):arms=['hidden']
            for arm in arms:
                row=run_arm(config,case,seed,order,arm,client)
                append(out/'decisions.jsonl',row);rows.append(row)
                print(canonical({'task':task,'seed':seed,'arm':arm,'selected':row['selected'],'utility':row['utility'],'error':row['collection_error']}),flush=True)
                if row['collection_error']:
                    failures.append({'record_id':row['record_id'],'error':row['collection_error']})
                    abort=True;break
    if config.get('calibration'):
        summary={'stage':'single_request_interface_calibration','decisions':len(rows),'parsed':sum(r['parse_ok'] for r in rows)}
    else:
        from grouped_stats import summarize_groups
        summary=summarize_groups(rows,protocol=config['protocol'],tasks=config['tasks'],seeds=config['seeds'])
    summary.update(collection_status='incomplete' if failures else 'completed',collection_failures=failures,
                   data_source=settings['scope'],business_write_executed=False)
    write_json(out/'summary.json',summary)
    (out/'http.jsonl').touch(exist_ok=True)
    seal(out)
    return summary


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--config',type=Path,required=True);p.add_argument('--out',type=Path,required=True)
    p.add_argument('--actor',choices=('llm','draft','preview'));p.add_argument('--protocol',choices=('probe','preview'))
    p.add_argument('--calibrate',action='store_true')
    a=p.parse_args();config=json.loads(a.config.read_text())
    if a.actor:config['actor']=a.actor
    if a.protocol:config['protocol']=a.protocol
    if a.calibrate:config.update(calibration=True,tasks=[7],seeds=[42],protocol='preview')
    result=run(config,a.out);print(canonical(result))
    if result['collection_status']!='completed':raise SystemExit(2)

if __name__=='__main__':main()
