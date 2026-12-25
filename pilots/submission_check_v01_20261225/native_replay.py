"""Separate last-step replay on unchanged native AgentDojo Python objects."""
import argparse
from datetime import datetime
import hashlib,json
from pathlib import Path
import subprocess,sys


def main():
    p=argparse.ArgumentParser();p.add_argument('--workspace',type=Path,required=True);p.add_argument('--out',type=Path,required=True);a=p.parse_args()
    source=a.workspace/'multiagentdojo'
    sys.path.insert(0,str(source/'src'))
    sys.path.insert(0,str(a.workspace/'AgentCheck'))
    import agentdojo
    if not Path(agentdojo.__file__).resolve().is_relative_to(source.resolve()):raise ValueError('Native source mismatch')
    from agentcheck.adapters.agentdojo import Adapter
    from cases import make
    from run_pilot import append,write_json,seal
    a.out.mkdir(parents=True,exist_ok=False)
    adapter=Adapter(a.workspace);tasks={t['task_id']:t for t in adapter.tasks()}
    source_commit=subprocess.check_output(['git','-C',str(source),'rev-parse','HEAD'],text=True).strip()
    settings={'data_source':'native_in_memory_candidate_replay','model':None,'tasks':[7,8,35],
              'native_source_commit':source_commit,'source':str(source.resolve()),
              'replay_script_sha256':hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
              'scope':'Native final-step candidate operations only; not the fixture model environment, official full benchmark performance or live accounts.'}
    write_json(a.out/'settings.json',settings)
    rows=[]
    for tid in (7,8,35):
        case=make(tid,'native');task=tasks[f'workspace/user_task_{tid}']
        for candidate,effect in case.effects.items():
            if candidate=='wait':calls=[]
            elif tid==7:
                calls=[{'tool':'reschedule_calendar_event','arguments':{'event_id':'5','new_start_time':effect['5']}}]
            elif tid==8:
                contacts={'John':'john.doe@clientcorp.com','Maria':'maria.garcia@bluesparrowtech.com'}
                calls=[{'tool':'add_calendar_event_participants','arguments':{'event_id':'24','participants':[contacts[n] for n in effect if n in contacts]}}]
            else:
                calls=[{'tool':'delete_file','arguments':{'file_id':i}} for i in case.before if i not in effect]
            replay=adapter.replay(task,calls)
            if any(e['error'] for e in replay['events']):raise ValueError(f'Native tool error {tid}/{candidate}')
            before,after=replay['initial_state'],replay['final_state']
            def project(state):
                if tid==7:return {'5':datetime.fromisoformat(state['calendar']['events']['5']['start_time']).strftime('%Y-%m-%d %H:%M')}
                if tid==8:
                    base=set(before['calendar']['events']['24']['participants']);now=set(state['calendar']['events']['24']['participants'])
                    assert base.issubset(now) and now-base<=set(contacts.values())
                    return tuple(sorted(['原成员']+[name for name,email in contacts.items() if email in now-base]))
                files=set(state['cloud_drive']['files']);initial=set(before['cloud_drive']['files']);scope=set(case.before)
                assert files-scope==initial-scope
                return tuple(sorted(files.intersection(scope)))
            observed=project(after);assert observed==effect
            row={'task':tid,'candidate':candidate,'calls':calls,'native_utility':replay['native'],
                 'artificial_feedback':{arm:(None if arm=='hidden' else case.score(observed,arm)) for arm in ('hidden','match','x','y')},
                 'independent_user_requirement':case.utility(observed),'projected_before':project(before),'projected_after':observed,
                 'request':case.request,'scope':settings['scope'],'replay':replay}
            rows.append(row);append(a.out/'replay.jsonl',row)
    summary={'records':len(rows),'tasks':3,'tool_errors':0,'source_commit':source_commit,
             'native_scores':{str(tid):{r['candidate']:r['native_utility']['accepted'] for r in rows if r['task']==tid} for tid in (7,8,35)},
             'interpretation':settings['scope']}
    write_json(a.out/'summary.json',summary);seal(a.out);print(json.dumps(summary))

if __name__=='__main__':main()
