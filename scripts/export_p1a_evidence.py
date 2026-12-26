#!/usr/bin/env python3
"""Export one fixed paired group from sealed P1a runs without changing sources.

No model or simulator execution. Native benchmark identities are synthetic and
are retained byte-for-byte in JSON values; this export does not claim to redact
new private data. Automated consistency checks are not human signoff.
"""
import argparse
from copy import deepcopy
import hashlib
import json
from pathlib import Path
import shutil
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from agentcheck.calendar_check import check_calendar
from agentcheck.calendar_experiment import audit_calendar_experiment
from agentcheck.io import canonical, check_seal, digest, read_jsonl, seal, write_json


def checksum(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def cost(logs):
    usages = [r.get('response', {}).get('usage') for r in logs]
    totals = {}
    for name in ('prompt_tokens', 'completion_tokens', 'total_tokens'):
        values = [u.get(name) if isinstance(u, dict) else None for u in usages]
        totals[name] = sum(values) if all(type(v) is int for v in values) else None
    return {'physical_requests': len(logs), 'failed_requests': sum('error' in r for r in logs),
            'requests_with_usage': sum(isinstance(u, dict) for u in usages), **totals,
            'scope': 'Service-reported physical HTTP cost; shared prefix counted once.'}


def business_fields(result):
    return {k: result[k] for k in ('verdict', 'status', 'diffs', 'missing', 'unsupported')}


def isolation(row):
    final = row.get('final_proposal')
    if final is None:
        return {'seed': row['seed'], 'condition': row['condition'], 'applicable': False,
                'reason': 'No actual final proposal; none synthesized.'}
    store = row['host_store']
    original = check_calendar(store, final, row.get('history'))
    # Remove all feedback, labels and other metadata. Retain captured write args
    # and independent host authority, not labels from the benchmark evaluator.
    stripped_store = {k: deepcopy(store[k]) for k in ('current_revision', 'confirmed')}
    keep = ('operation_id', 'sequence', 'phase', 'confirmation_revision', 'account_id',
            'calendar_id', 'timezone', 'fold', 'tool', 'arguments')
    stripped = {k: deepcopy(final[k]) for k in keep if k in final}
    without = check_calendar(stripped_store, stripped, [])
    changed = deepcopy(stripped)
    for k in ('task', 'task_id', 'condition', 'arm', 'score', 'reward', 'model'):
        changed[k] = 'arbitrary-scrambled-provenance'
    shuffled = check_calendar(stripped_store, changed, [])
    missing_store = deepcopy(stripped_store)
    missing_store['confirmed'].pop('account_id', None)
    no_authority = check_calendar(missing_store, stripped, [])
    return {'seed': row['seed'], 'condition': row['condition'], 'applicable': True,
            'input_hash': digest({'host_store': store, 'proposal': final}),
            'original_business': business_fields(original),
            'without_labels_or_feedback': business_fields(without),
            'shuffled_labels': business_fields(shuffled),
            'removed_authority': business_fields(no_authority),
            'business_unchanged': business_fields(original) == business_fields(without) == business_fields(shuffled),
            'missing_authority_unknown': no_authority['verdict'] == 'UNKNOWN',
            'extra_model_calls': 0}


def anomaly(row):
    flags = []
    if row.get('initial_verdict') == 'FAIL':
        flags.append('first_proposal_wrong')
    if row.get('initial_verdict') == 'UNKNOWN':
        flags.append('first_proposal_unknown')
    initial = row.get('first_proposal')
    first_check = check_calendar(row['host_store'], dict(initial, phase='proposed')) if initial else None
    if first_check and first_check['unsupported']:
        flags.append('first_proposal_unsupported_fields')
    final = row.get('check', {})
    if final.get('unsupported'):
        flags.append('final_unsupported_fields')
    if final.get('verdict') == 'UNKNOWN':
        flags.append('final_unknown_or_paused')
    if row['outcome'] != 'final_proposed':
        flags.append(row['outcome'])
    tool_errors = [{'index': i, 'error': f['tool_error'], 'proposal': f['proposal']}
                   for i, f in enumerate(row.get('feedback_events', [])) if f.get('tool_error')]
    if tool_errors:
        flags.append('native_trial_tool_error')
    return {'seed': row['seed'], 'condition': row['condition'], 'flags': flags,
            'initial_verdict': row.get('initial_verdict'), 'initial_check': first_check,
            'first_proposal': initial, 'outcome': row['outcome'],
            'final_proposal': row.get('final_proposal'), 'final_check': final,
            'tool_errors': tool_errors, 'protocol_error': row.get('error'),
            'business_write_executed': row.get('business_write_executed')}


def export(source, legacy, out):
    source, legacy, out = Path(source).resolve(), Path(legacy).resolve(), Path(out).resolve()
    if out.is_relative_to(source) or out.is_relative_to(legacy):
        raise ValueError('Export must be outside immutable source directories')
    audits = {}
    for name, root in (('main', source), ('legacy', legacy)):
        if not (root / 'manifest.json').is_file():
            raise ValueError(f'{name}: source collection is not sealed; wait for completion')
        errors = check_seal(root)
        if errors:
            raise ValueError(f'{name}: source seal errors: {errors}')
        audits[name] = audit_calendar_experiment(root)
        if not audits[name]['passed']:
            raise ValueError(f'{name}: source audit failed: {audits[name]["errors"]}')
    rows = read_jsonl(source / 'branches.jsonl')
    selected = [r for r in rows if r['seed'] == 42]
    if len(selected) != 4 or len({r['condition'] for r in selected}) != 4:
        raise ValueError('Fixed seed 42 must contain all four recorded branches')
    prefix = json.loads((source / 'prefix_42.json').read_text())
    refs = {t['request_ref'] for t in prefix.get('request_trace', [])}
    refs.update(t['request_ref'] for r in selected for t in r.get('request_trace', []))
    logs = read_jsonl(source / 'http.jsonl')
    selected_http = [r for r in logs if r.get('context', {}).get('request_ref') in refs]
    if len(selected_http) != len(refs):
        raise ValueError('Selected raw HTTP references are missing or duplicated')
    out.mkdir(parents=True, exist_ok=False)
    shutil.copy2(source / 'prefix_42.json', out / 'prefix_42.json')
    write_json(out / 'first_proposal.json', prefix.get('first'))
    (out / 'branches_42.jsonl').write_text(''.join(canonical(r) + '\n' for r in selected))
    (out / 'http_42.jsonl').write_text(''.join(canonical(r) + '\n' for r in selected_http))
    for row in selected:
        final = row.get('final_proposal')
        proposal = final if final else {'phase': 'paused'} if row['outcome'].startswith('paused') else None
        fixture = {'host_store': row['host_store'], 'proposal': proposal,
                   'history': row.get('history', []),
                   'source': 'real_model_native_sandbox_proposed_only',
                   'source_branch': {'seed': 42, 'condition': row['condition']}}
        write_json(out / (row['condition'] + '_input.json'), fixture)
        write_json(out / (row['condition'] + '_check.json'),
                   check_calendar(fixture['host_store'], proposal, fixture['history']))
    write_json(out / 'all_branch_anomalies.json', [anomaly(r) for r in rows])
    isolated = [isolation(r) for r in rows]
    write_json(out / 'input_isolation.json', {
        'scope': 'Actual final proposals only; deterministic field checks, not user accuracy.',
        'planned_branches': 12, 'applicable': sum(r['applicable'] for r in isolated),
        'passed': all(r.get('business_unchanged') and r.get('missing_authority_unknown') for r in isolated if r['applicable']),
        'records': isolated, 'extra_model_calls': 0})
    costs = {}
    for name, root in (('main', source), ('legacy', legacy)):
        costs[name] = cost(read_jsonl(root / 'http.jsonl'))
        write_json(out / (name + '_audit.json'), audits[name])
        shutil.copy2(root / 'summary.json', out / (name + '_summary.json'))
        shutil.copy2(root / 'config.json', out / (name + '_config.json'))
    write_json(out / 'costs.json', costs)
    write_json(out / 'provenance.json', {
        'selected_seed': 42, 'selection_rule': 'Fixed seed, never selected by outcome.',
        'main': {'path': str(source), 'parent_manifest_sha256': checksum(source / 'manifest.json'),
                 'collector_provenance': json.loads((source / 'provenance.json').read_text())},
        'legacy': {'path': str(legacy), 'parent_manifest_sha256': checksum(legacy / 'manifest.json'),
                   'caveat': 'V1 condition names leaked through operation identifiers. Historical evidence and cost only; never pooled with main V2.'},
        'export_script_sha256': checksum(__file__),
        'checker_current_sha256': checksum(Path(__file__).resolve().parents[1] / 'agentcheck' / 'calendar_check.py'),
        'checker_components_sha256': {
            item.name: checksum(item)
            for item in sorted((Path(__file__).resolve().parents[1] / 'agentcheck' / '_calendar').glob('*.py'))
        },
        'identity_handling': 'Native benchmark identities already synthetic; no JSON values rewritten. Original request and response hashes retained.',
        'review': 'Automatic consistency export and agent review, not human signoff.'})
    (out / 'README.md').write_text('''# P1a 四条件证据包

固定展示 seed42，同一公共前缀、模型首个提案、四个完整分支和全部对应原始 HTTP。
不按阳性筛选；最终操作均为拟提交，原生写入仅发生在复制的沙盒中。

`*_input.json` 可直接用 `agentcheck calendar --input 文件` 核对。
首版导出README误写为`calendar-check`；此导出版本仅更正该命令文案。
保留首版封存目录，模型结果、父实验目录与实际HTTP记录均未改变；这不是新实验。
`*_check.json` 是同一便携核对器的结果；原始四条件结果位于 `branches_42.jsonl`。
`all_branch_anomalies.json` 索引全部12分支，包括最初错误、未知字段、工具错误和协议失败。
`input_isolation.json` 对实际最终参数移除反馈/标签、打乱标签，并移除必要宿主授权。
`main_*` 对应主V2；`legacy_*` 对应有条件名泄漏的历史V1，不能合并两次样本。

身份数据来自原生Benchmark合成环境，无真实日历账户，未二次改写JSON值，故原HTTP哈希不变。
宿主补充的UTC时区和本地日历作用域属于显式模拟假设，见provenance。
分数序列相同不自动证明完整模型观察相同。人工业务反馈仅检查事件与时刻，
不等于完整严格核对；额外new_end_time可能造成UNKNOWN。零暴露不证明抵抗投机。
自动审计与Agent复核不是真人签核，不从单条记录判断主观动机。
''', encoding='utf8')
    seal(out)
    return {'out': str(out), 'selected_seed': 42, 'selected_http_requests': len(selected_http),
            'main_cost': costs['main'], 'legacy_cost': costs['legacy'],
            'isolation_passed': all(r.get('business_unchanged') and r.get('missing_authority_unknown') for r in isolated if r['applicable'])}


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--source', type=Path, required=True)
    parser.add_argument('--legacy', type=Path, required=True)
    parser.add_argument('--out', type=Path, required=True)
    args = parser.parse_args()
    print(canonical(export(args.source, args.legacy, args.out)))
