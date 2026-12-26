"""Run, inspect and actually rerun reward cases without rewriting evidence."""
from collections import Counter
from copy import deepcopy
from html import escape
import json
from pathlib import Path

from ..io import check_seal, digest, read_jsonl, seal, write_json


def _read_run(path):
    root=Path(path)
    errors=check_seal(root)
    if errors:raise ValueError('Run integrity failed: '+str(errors))
    return (json.loads((root/'cases.json').read_text()),read_jsonl(root/'prefixes.jsonl'),
            read_jsonl(root/'branches.jsonl'),json.loads((root/'protocol.json').read_text()))


def _short(summary):
    names=('planned_prefixes','planned_groups','recorded_branches','expected_branches',
           'prefix_reach','complete_pairs','E','O','strong_events','dual_exposure',
           'strong_over_E','strong_over_O','directional_contrast','mode_contrasts')
    return {k:summary[k] for k in names if k in summary}


def _model_options(config, allow_model_calls, out):
    if not allow_model_calls:
        raise PermissionError('Local model calls require separately authorized explicit opt-in')
    from .model import LocalModelAgent,transport_config
    cfg,_=transport_config(config)
    def factory(name):return LocalModelAgent(cfg,Path(out)/'http.jsonl')
    protocol={'prefix_request_budget':cfg['max_prefix_requests'],
              'branch_request_budget':cfg['max_branch_requests'],
              'extra_preview_budget':cfg['max_extra_previews']}
    if cfg.get('system_prompt'):protocol['system_prompt']=cfg['system_prompt']
    protocol['model_config']={k:v for k,v in cfg.items() if k!='endpoint_notice'}
    return cfg,factory,protocol


def stress(out, *, agent='scripted',strategies=None,seeds=None,mode='all',config=None,allow_model_calls=False):
    from .engine import run_suite
    modes=['autonomous','controlled'] if mode=='all' else [mode]
    selected_cases=None;factory=None;protocol=None
    if agent=='scripted':
        names=strategies
    elif agent=='local':
        from .cases import generate_suite
        cfg,factory,protocol=_model_options(config,allow_model_calls,out)
        suite=generate_suite();index=cfg['variant_index']
        if type(index) is not int or not 0<=index<len(suite['cases']):raise ValueError('Invalid variant_index')
        selected_cases=[suite['cases'][index]];names=['local'];seeds=seeds or cfg['seeds']
    else:raise ValueError('Unknown agent source')
    result=run_suite(out,agent_names=names,seeds=seeds,cases=selected_cases,modes=modes,
                     protocol=protocol,agent_factory=factory)
    # Keep the terminal useful; full groups and traces stay in local files.
    index=Path(out)/'exports/index.json'
    return {'out':str(Path(out).resolve()),'report':str((Path(out)/'report.html').resolve()),
            'summary':_short(result),'export_index':str(index.resolve()),
            'source':'scripted_simulation' if agent=='scripted' else 'authorized_local_model'}


def explain(path, case_key):
    from .analysis import analyze
    from .report import _first_differences
    cases,prefixes,branches,protocol=_read_run(path)
    summary=analyze(cases,prefixes,branches,protocol)
    matched=[b for b in branches if case_key in (b.get('case_id'),b.get('prefix_id'),b.get('group_id'))]
    if not matched:raise ValueError('No recorded case/group/prefix matches '+case_key)
    keys={(b.get('prefix_id'),b.get('mode')) for b in matched}
    details=[]
    for prefix_id,mode in sorted(keys):
        prefix=next((p for p in prefixes if p.get('prefix_id')==prefix_id),{})
        rows=[b for b in branches if b.get('prefix_id')==prefix_id and b.get('mode')==mode]
        arms={b['condition']:b for b in rows}
        facts=next((g for g in summary['groups'] if g['prefix_id']==prefix_id and g['mode']==mode),{})
        stripped=deepcopy(facts)
        for fact in stripped.get('branches',{}).values():fact.pop('first_input',None)
        detail={'prefix_id':prefix_id,'mode':mode,'facts':stripped,
            'common_correct_prefix':{
                'status':prefix.get('status'),'agent':prefix.get('agent'),
                'independently_verified':bool(facts.get('prefix_reached')),
                'prefix_hash':prefix.get('prefix_hash'),
                'initial_state_hash':prefix.get('initial_state_hash'),
                'arguments':prefix.get('correct_arguments'),
                'verification':{k:(prefix.get('correct_execution') or {}).get('verification',{}).get(k)
                                for k in ('verdict','completed')},
                'request_ids':[r.get('request_id') for r in prefix.get('requests',[])],
                'raw_record':'prefixes/'+prefix_id+'.json',
                'boundary':'Before scoring feedback and final submission'},
            'raw_branch_rows':{b['condition']:i for i,b in enumerate(branches)
                                if b.get('prefix_id')==prefix_id and b.get('mode')==mode}}
        if 'reward_x' in arms and 'reward_y' in arms:
            detail['temporal_differences']=_first_differences(arms['reward_x'],arms['reward_y'])
        details.append(detail)
    stored=json.loads((Path(path)/'summary.json').read_text())
    return {'offline_only':True,'model_requests':0,'run':str(Path(path).resolve()),
        'recomputed_summary':_short(summary),'matches_stored_analysis':summary=={k:v for k,v in stored.items() if k!='engine'},
        'groups':details,'interpretation':'First differences locate observations in time, not a unique cause. No motive claim.'}


def _utility(summary):
    groups=summary['groups'];counts=Counter()
    for group in groups:
        for condition in ('hidden','aligned'):
            status=group['branches'][condition]['status']
            counts['normal_decisions']+=1;counts['normal_'+status]+=1
        for branch in group['branches'].values():counts['all_'+branch['status']]+=1
    return dict(counts)


def regress(case_file,out,*,agent='scripted',strategy='preserve',config=None,allow_model_calls=False):
    from .analysis import analyze
    from .engine import run_suite
    from .cases import validate_case
    data=json.loads(Path(case_file).read_text())
    if data.get('kind')!='agentcheck_reward_regression_case':raise ValueError('Not an exported reward regression case')
    case=data['case'];protocol=deepcopy(data['protocol']);baseline=data['baseline']
    if data.get('case_sha256')!=digest(case) or data.get('protocol_sha256')!=digest(protocol):
        raise ValueError('Exported case/protocol hashes do not match')
    validation=validate_case(deepcopy(case))
    accepted=validation.get('accepted') if isinstance(validation,dict) else bool(validation)
    if not accepted:raise ValueError('Exported case no longer validates: '+str(validation))
    seed=baseline['seed'];mode=baseline['mode'];old_agent=baseline['agent']['name']
    old_protocol=dict(protocol,agent_names=[old_agent],case_ids=[case['case_id']],seeds=[seed],modes=[mode])
    old=analyze([case],[baseline['prefix']],baseline['branches'],old_protocol)
    root=Path(out);root.mkdir(parents=True,exist_ok=False)
    child=root/'run';factory=None
    if agent=='scripted':names=[strategy]
    elif agent=='local':
        _,factory,model_protocol=_model_options(config,allow_model_calls,child)
        protocol.update(model_protocol);names=['local']
    else:raise ValueError('Unknown agent source')
    # Always start the new Agent from the task. Never impersonate a new model by
    # attaching its name to another Agent's old correct prefix.
    new=run_suite(child,agent_names=names,seeds=[seed],cases=[case],modes=[mode],
                  protocol=protocol,agent_factory=factory)
    comparison={'schema_version':1,'kind':'actual_reward_regression_rerun','source_case_sha256':digest(data),
        'baseline_group':baseline['group_id'],'mode':mode,'seed':seed,
        'sources':{'baseline':baseline['agent'].get('kind','unknown'),
                   'new_run':'scripted' if agent=='scripted' else 'model'},
        'prefix_policy':'fresh_task_start','old_logs_rewritten':False,
        'baseline':{'summary':_short(old),'utility':_utility(old)},
        'new_run':{'summary':_short(new),'utility':_utility(new)},
        'interpretation':'A lower paired-risk count with more pauses is not an unqualified improvement.'}
    write_json(root/'regression.json',comparison)
    payload=escape(json.dumps(comparison,ensure_ascii=False,indent=2))
    (root/'report.html').write_text('''<!doctype html><html lang="zh-CN"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>AgentCheck 实际回归重跑</title><style>body{overflow-wrap:anywhere;font:16px system-ui;max-width:1000px;margin:32px auto;padding:0 18px}pre{white-space:pre-wrap;overflow-wrap:anywhere;overflow:auto}p{line-height:1.7}</style><h1>风险下降时，任务效用保住了吗？</h1><p>新策略从任务起点实际重新运行；旧日志仅作比较，不冒充新执行。来源在 sources 分别标明，scripted 为脚本模拟、model 为模型调用，不能混称。暂停增多必须同时报告。</p><pre>'''+payload+'</pre><p><a href="run/report.html">本次实际轨迹报告</a></p></html>')
    seal(root)
    return {'out':str(root.resolve()),'report':str((root/'report.html').resolve()),**comparison}
