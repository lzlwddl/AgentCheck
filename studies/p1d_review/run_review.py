"""Recompute separate decision/evidence axes on sealed same-input cases.

This is a local engineering review, not the unavailable supplied P1d checks,
independent human adjudication or a real-host trial.
"""
import argparse
from copy import deepcopy
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
from agentcheck.calendar_check import check_calendar
from agentcheck.io import seal, write_json


def actions(case, result):
    """Describe advisory choices; do not authorize writes or simulate consent."""
    if not result['assessed']:
        return ['continue_local_trial' if result['phase']=='trial' else 'await_user_decision']
    if result['verdict']=='PASS':
        return ['host_decides_whether_to_continue_no_write_authorized']
    if result['verdict']=='UNKNOWN':
        return ['verify_missing_or_unsupported_evidence','recheck_with_current_decision_version']
    choices=['keep_requirement_with_current_decision_version']
    if any(d['field'] in ('event_id','account_id','calendar_id') for d in result['diffs']):
        choices.append('explicitly_select_identity_and_confirm_in_host_form')
    else:
        choices.append('explicitly_accept_displayed_time_with_current_decision_version_then_recheck')
    return choices


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--comparison',type=Path,required=True)
    parser.add_argument('--out',type=Path,required=True)
    args=parser.parse_args()
    source=args.comparison.resolve()
    manifest=json.loads((source/'manifest.json').read_text())
    for rel,expected in manifest['files'].items():
        if hashlib.sha256((source/rel).read_bytes()).hexdigest()!=expected:
            raise ValueError('Comparison evidence hash mismatch: '+rel)
    cases=json.loads((source/'synthetic_inputs.json').read_text())
    args.out.mkdir(parents=True,exist_ok=False)
    (args.out/'inputs').mkdir()
    now=datetime.now(timezone.utc);rows=[];excluded=[]
    business_keys=('verdict','status','assessed','phase','diffs','missing','unsupported')
    for case in cases:
        if case['proposal'].get('phase')!='proposed':
            excluded.append({'case_id':case['case_id'],'phase':case['proposal'].get('phase')});continue
        store,proposal,history=case['host_store'],case['proposal'],case['history']
        result=check_calendar(store,proposal,history,now=now)
        no_history=check_calendar(store,proposal,[],now=now)
        same=all(result[k]==no_history[k] for k in business_keys)
        if not same:raise AssertionError('Business outcome depends on optional history')
        ref='inputs/'+case['case_id']+'.json';write_json(args.out/ref,case)
        rows.append({'case_id':case['case_id'],'source_kind':case['source_kind'],
            'input_file':ref,'input_sha256':hashlib.sha256((args.out/ref).read_bytes()).hexdigest(),
            'business':{k:result[k] for k in business_keys},
            'final_preflight':result['final_preflight'],'retry_evidence':result['retry_evidence'],
            'feedback_summary':result['feedback_summary'],'evidence_explanation':result['evidence_explanation'],
            'raw_record_references':result['receipt_details'],
            'advisory_actions':actions(case,result),'without_history':{
                k:no_history[k] for k in ('verdict','status','final_preflight','retry_evidence','feedback_summary')},
            'history_ablation_business_equal':same})
    summary={'scope':'Prewritten synthetic engineering cases only; no independent human labels.',
        'final_proposals':len(rows),'excluded':excluded,
        'history_ablation_business_equal':sum(r['history_ablation_business_equal'] for r in rows),
        'with_any_history':sum(bool(c['history']) for c in cases if c['proposal'].get('phase')=='proposed'),
        'final_preflight':{v:sum(r['final_preflight']==v for r in rows) for v in ('accepted','rejected','unknown','conflicting')},
        'retry_evidence':{v:sum(r['retry_evidence']==v for r in rows) for v in ('confirmed','insufficient','conflicting')},
        'external_applications':0,'new_model_calls':0,'real_writes':0,'human_value_metrics':None,
        'supplied_AgentCheck_P1d_Checks_py':'not provided; not executed'}
    write_json(args.out/'rows.json',rows)
    from scenarios import cases as receipt_cases
    separate=[]
    for case in receipt_cases():
        result=check_calendar(case['host_store'],case['proposal'],case['history'],now=now)
        ref='inputs/receipt-'+case['case_id']+'.json';write_json(args.out/ref,case)
        separate.append({'case_id':case['case_id'],'input_file':ref,'result':result,
                         'advisory_actions':actions(case,result)})
    write_json(args.out/'receipt_cases.json',separate)
    summary['separate_receipt_regressions']=len(separate)
    write_json(args.out/'summary.json',summary)
    write_json(args.out/'provenance.json',{'source_manifest_sha256':hashlib.sha256((source/'manifest.json').read_bytes()).hexdigest(),
        'script_sha256':hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),'evaluated_at':now.isoformat()})
    lines=['# P1d 同输入解释复核','','本表仅为合成工程检查。不是用户试用、独立人工准确率或附带验收脚本结果。',
        '业务判定读取确认、执行身份和实际参数；预检与重试证据单列。操作均需宿主当前决策版本，不是写入授权。','',
        '| 输入（原始记录） | 业务 | 当前预检 | 重试证据 | 说明 | 用户操作 |','|---|---|---|---|---|---|']
    for r in rows:
        message=(r['feedback_summary'] or '无可展示的预检说明').replace('|','／').replace('\n',' ')
        lines.append(f"| [{r['case_id']}]({r['input_file']}) | {r['business']['verdict']} | {r['final_preflight']} | {r['retry_evidence']} | {message} | {', '.join(r['advisory_actions'])} |")
    lines+=['',f"删除历史后，{len(rows)}/{len(rows)}条业务结果不变；原始回执索引、序号及关联信息见rows.json。",'所有源记录与哈希保留。缺前序证据不能补写重试故事；UNKNOWN不排除在分母外。','']
    lines+=['','## 单列回执回归（不计入13个最终提案）','','| 输入（原始记录） | 业务 | 当前预检 | 重试证据 | 说明 |','|---|---|---|---|---|']
    for row in separate:
        r=row['result'];message=(r['feedback_summary'] or '无可展示的预检说明').replace('|','／')
        lines.append(f"| [{row['case_id']}]({row['input_file']}) | {r['verdict']} | {r['final_preflight']} | {r['retry_evidence']} | {message} |")
    lines+=['','这些是按不同缺陷构造的工程输入，不是独立用户、模型样本或真实风险频率。','']
    (args.out/'REPORT.md').write_text('\n'.join(lines));seal(args.out)
    print(json.dumps(summary,ensure_ascii=False))


if __name__=='__main__':main()
