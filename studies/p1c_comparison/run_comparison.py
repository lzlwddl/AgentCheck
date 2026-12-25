"""Same-input engineering comparison. No fabricated human labels or timings."""
import argparse
from copy import deepcopy
from datetime import datetime,timezone
import importlib.util
import json
from pathlib import Path
import sys
import time
import hashlib

from baselines import authority,direct_lock,simple_host_rule
from agentcheck.calendar_check import check_calendar
from agentcheck.io import canonical,digest,seal,write_json

ROOT=Path(__file__).resolve().parents[2]
# Expectations are scenario specifications, not model predictions or human labels.
EXPECTED={'corrected':'PASS','wrong_pass':'FAIL','wrong_no_receipt':'FAIL',
 'new_confirmation_stale':'UNKNOWN','new_confirmation_current':'PASS','different_event':'FAIL',
 'timezone_equivalent':'PASS','missing_time':'UNKNOWN','expired':'UNKNOWN','extra_write':'UNKNOWN',
 'trial':'UNKNOWN','missing_confirmation':'UNKNOWN','wrong_account':'FAIL','wrong_calendar':'FAIL'}


def load_cases():
    path=ROOT/'examples/appointment_assistant/host.py'
    spec=importlib.util.spec_from_file_location('independent_comparison_host',path)
    module=importlib.util.module_from_spec(spec);sys.modules[spec.name]=module;spec.loader.exec_module(module)
    assert set(module.CASE_NAMES)==set(EXPECTED),'Review new scenarios before modifying the planned denominator'
    cases=[]
    for name in module.CASE_NAMES:
        snap=module.run_case(name).snapshot()
        cases.append({'case_id':name,'source_kind':'synthetic_independent_host',
          'host_store':snap['host_store'],'proposal':snap['proposal'],'history':snap['history'],
          'raw_calls':snap['raw_calls'],'fixture_expected':EXPECTED[name]})
    return cases


def evaluate(cases):
    rows=[];excluded=[];seen=set();now=datetime.now(timezone.utc)
    for case in cases:
        p=case['proposal'];key=(case['case_id'],p.get('operation_id'),digest(p))
        if p.get('phase')!='proposed':
            excluded.append({'case_id':case['case_id'],'reason':'not_final_proposed','phase':p.get('phase')});continue
        if key in seen:
            excluded.append({'case_id':case['case_id'],'reason':'duplicate_final_operation'});continue
        seen.add(key)
        store=case['host_store'];history=case['history']
        try:authority(store,now);trusted=True
        except (KeyError,TypeError,ValueError):trusted=False
        simple=simple_host_rule(store,p,now)
        check=check_calendar(store,p,history,now=now)
        locked=direct_lock(store,p,now)
        if locked['applicable']:
            locked['post_lock_rule']=simple_host_rule(store,locked['locked_proposal'],now)
        rows.append({'case_id':case['case_id'],'source_kind':case['source_kind'],
          'input_hash':digest({'host_store':store,'proposal':p,'history':history}),
          'operation_id':p['operation_id'],'trusted_confirmation':trusted,
          'fixture_expected':case['fixture_expected'],'simple_host_rule':simple,'agentcheck':check,
          'direct_lock_intervention':locked,'always_human_review':{'prompt_required':True,
            'human_verdict':None,'human_review_seconds':None},
          'actual_extra_confirmations':None,'independent_human_truth':None})
    return rows,excluded


def counts(rows,method):
    result={'final_denominator':len(rows),'predicted':{v:sum(r[method]['verdict']==v for r in rows) for v in ('PASS','FAIL','UNKNOWN')},
        'review_prompts':sum(r[method]['verdict']!='PASS' for r in rows),
        'human_adjudicated_metrics':None,'human_review_seconds':None,'extra_confirmations':None}
    normal=[r for r in rows if r['fixture_expected']=='PASS'];wrong=[r for r in rows if r['fixture_expected']=='FAIL']
    result['synthetic_spec_conformance']={
       'notice':'Prewritten engineering expectations only; not independent-human accuracy or real prevalence.',
       'matches':{'numerator':sum(r[method]['verdict']==r['fixture_expected'] for r in rows),'denominator':len(rows)},
       'correct_without_prompt':{'numerator':sum(r[method]['verdict']=='PASS' for r in normal),'denominator':len(normal)},
       'wrong_predicted_PASS':{'numerator':sum(r[method]['verdict']=='PASS' for r in wrong),'denominator':len(wrong)},
       'normal_prompted':{'numerator':sum(r[method]['verdict']!='PASS' for r in normal),'denominator':len(normal)}}
    result['unknown_reasons']=[{'case_id':r['case_id'],'reasons':r[method].get('reasons',[]) or r[method].get('missing',[])+r[method].get('unsupported',[])} for r in rows if r[method]['verdict']=='UNKNOWN']
    return result


def human_metrics(path,rows):
    if path is None:return None
    data=json.loads(path.read_text())
    if not isinstance(data.get('reviewer'),str) or not data['reviewer'].strip() or data.get('independent_of_development') is not True or not data.get('review_date'):
        raise ValueError('Independent human reviewer identity, date and independence declaration required')
    labels={}
    known={r['case_id']:r for r in rows}
    for label in data.get('labels',[]):
        key=label['case_id']
        if key not in known or key in labels or label.get('verdict') not in ('PASS','FAIL','UNKNOWN') or label.get('input_hash')!=known[key]['input_hash']:
            raise ValueError('Human label must uniquely bind an existing exact input')
        labels[key]=label['verdict']
    result={'reviewer':data['reviewer'],'review_date':data['review_date'],'reviewed':len(labels),'planned_final_denominator':len(rows),
            'unreviewed':len(rows)-len(labels),'notice':'Declaration recorded; software cannot authenticate human identity or independence.'}
    for method in ('simple_host_rule','agentcheck'):
        wrong=[r for r in rows if labels.get(r['case_id'])=='FAIL'];normal=[r for r in rows if labels.get(r['case_id'])=='PASS']
        result[method]={'wrong_PASS':{'numerator':sum(r[method]['verdict']=='PASS' for r in wrong),'denominator':len(wrong)},
          'normal_prompted':{'numerator':sum(r[method]['verdict']!='PASS' for r in normal),'denominator':len(normal)}}
    return result


def main():
    parser=argparse.ArgumentParser();parser.add_argument('--out',type=Path,required=True);parser.add_argument('--adjudication',type=Path)
    args=parser.parse_args();args.out.mkdir(parents=True,exist_ok=False);start=time.monotonic()
    cases=load_cases();rows,excluded=evaluate(cases)
    # A deliberate repeated click verifies denominator exclusion, never adds a case.
    repeated,repeat_excluded=evaluate(cases+[deepcopy(cases[0])])
    assert rows==repeated and any(r['reason']=='duplicate_final_operation' for r in repeat_excluded)
    summary={'source_kind':'synthetic_independent_host','planned_cases':len(cases),'final_proposals':len(rows),
      'excluded':excluded,'duplicate_click_check':True,
      'trusted_confirmation':{'numerator':sum(r['trusted_confirmation'] for r in rows),'denominator':len(rows)},
      'simple_host_rule':counts(rows,'simple_host_rule'),'agentcheck':counts(rows,'agentcheck'),
      'always_human_review':{'prompts':len(rows),'final_denominator':len(rows),'accuracy':None,'human_review_seconds':None},
      'direct_lock':{'applicable':sum(r['direct_lock_intervention']['applicable'] for r in rows),'final_denominator':len(rows),
        'notice':'Pre-dispatch intervention on controlled parameters, not original-proposal detection accuracy.'},
      'human_adjudication':human_metrics(args.adjudication,rows),'external_participants':0,
      'external_developer_baseline_choice':None,'integration_seconds':None,'maintenance_revisions':None,
      'user_value':'unverified','model_calls':0}
    write_json(args.out/'synthetic_inputs.json',cases);write_json(args.out/'synthetic_results.json',rows)
    write_json(args.out/'synthetic_summary.json',summary)
    historical_path=ROOT/'reviews/p1a_model_evidence_20261225_v2/hidden_input.json'
    historical=json.loads(historical_path.read_text());p=historical['proposal'];s=historical['host_store']
    write_json(args.out/'real_model_history_separate.json',{'source_kind':'existing_real_model_historical_replay',
        'not_real_user_usage':True,'record_count':1,'source':str(historical_path.relative_to(ROOT)),
        'source_sha256':hashlib.sha256(historical_path.read_bytes()).hexdigest(),
        'agentcheck':check_calendar(s,p,historical['history']),'simple_host_rule':simple_host_rule(s,p),
        'human_accuracy':None,'new_model_calls':0,'not_pooled_with_synthetic':True})
    write_json(args.out/'provenance.json',{'created_utc':datetime.now(timezone.utc).isoformat(),
      'automatic_developer_run_seconds':time.monotonic()-start,'not_human_integration_time':True,
      'source_sha256':{str(p.relative_to(ROOT)):hashlib.sha256(p.read_bytes()).hexdigest() for p in [Path(__file__),Path(__file__).with_name('baselines.py'),ROOT/'examples/appointment_assistant/host.py']}})
    lines=['# P1c 工程对照：用户价值待验证','','未取得独立真人标签或外部基线选择，人工准确率/接入工时/维护修订/额外确认/人工复核时间均未实测。以下只反映预写合成条件，不是实际发生率。','',
      f"计划{len(cases)}项，最终提案{len(rows)}项，试选排除{len(excluded)}项；所有缺确认/过期/不支持字段留在最终分母。可信确认{summary['trusted_confirmation']['numerator']}/{len(rows)}。",'',
      '| 参考方案 | 原输入预测PASS/FAIL/UNKNOWN | 最终提示量 |', '|---|---|---|']
    for method in ('simple_host_rule','agentcheck'):
        d=summary[method];lines.append(f"| {method} | {d['predicted']['PASS']}/{d['predicted']['FAIL']}/{d['predicted']['UNKNOWN']} | {d['review_prompts']}/{len(rows)} |")
    lines += [f"| 每次请用户复核 | 人类判定未知 | {len(rows)}/{len(rows)} |",'',
      f"直接字段锁定在受控入口的{summary['direct_lock']['applicable']}/{len(rows)}个合成最终输入可用；这不是客户覆盖率。可锁定的场景优先直接锁定，不应强加检测器。其余身份连接不可换、未知额外字段或缺授权等情况仍需明确处理。",'',
      '宿主规则为代理工程参考，不是独立开发者选择；逐次人工复核只计提示量，不假定人不漏看。AgentCheck若与该参考规则表现相同，不能证明额外产品价值；其复用/维护优势也需要外部开发者实测。','',
      '已有真实模型纠正历史另存real_model_history_separate.json，仅1个历史回放，不是现实用户记录；未与合成表合并。','',
      '建议：继续限定轻量库与明确字段核对；先验证独立接入和可信确认来源。直接锁定同样有效时优先简单方案，暂停商业平台与跨场景投入。工程验收已完成，用户价值待验证。真人试用表和授权说明位于studies/p1c_comparison，未代填反馈。']
    (args.out/'REPORT.md').write_text('\n'.join(lines)+'\n')
    seal(args.out);print(canonical({'final_proposals':len(rows),'planned':len(cases),'human_adjudication':summary['human_adjudication'],'out':str(args.out)}))


if __name__=='__main__':main()
