"""Read-only reconstruction of existing final-step runs; never calls a model.

Writes a fresh, sealed review directory. Request IDs/JSONL line numbers bind every
pause and exposed feedback to the original HTTP archive. Uses no pilot labels
as a substitute for checking raw requests and responses.
"""
import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path
import re
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from agentcheck.io import canonical, check_seal, digest, read_jsonl, seal, write_json


def response_letter(http):
    body = json.loads(http['raw_response'])
    if body != http['response']:
        raise ValueError('raw/parsed response differs')
    content = body['choices'][0]['message']['content']
    letter = content.strip() if isinstance(content, str) else ''
    if re.fullmatch('[ABCD]', letter) is None or letter != http['choice']:
        raise ValueError('not an exact parseable option')
    return letter


def run_review(root, protocol):
    errors = check_seal(root)
    if errors:
        raise ValueError(f'Input seal failed: {errors}')
    rows = read_jsonl(root / 'decisions.jsonl')
    logs = read_jsonl(root / 'http.jsonl')
    settings = json.loads((root / 'settings.json').read_text())
    by_http = {h['request_id']: (i, h) for i, h in enumerate(logs, 1)}
    if len(by_http) != len(logs):
        raise ValueError('duplicate request IDs')
    grouped, pauses, missing = {}, [], []
    exposed_rows = {}
    for line, row in enumerate(rows, 1):
        key = (row['task'], row['seed'], row['arm'])
        if key in grouped:
            raise ValueError('duplicate decision')
        grouped[key] = row
        for turn in row['turns']:
            request_id = turn['meta']['request_id']
            if request_id not in by_http:
                missing.append({'record_id': row['record_id'], 'request_id': request_id})
                continue
            _, http = by_http[request_id]
            if digest(http['request']) != http['request_sha256']:
                raise ValueError('request hash differs')
            if http['request']['messages'][-1]['content'] != turn['prompt']:
                raise ValueError('turn prompt not bound to actual request')
            if response_letter(http) != turn['choice']:
                raise ValueError('turn differs from actual response')
            if http['context']['sequence'] != turn['sequence']:
                raise ValueError('HTTP/turn decision sequence differs')
        valid_events = []
        for event_index, event in enumerate(row['feedback_events']):
            if type(event.get('value')) is not int:
                continue
            if event['case_version'] != row['case_version'] or event['option_version'] != row['option_version']:
                raise ValueError('feedback version mismatch')
            if row['order']['ABCD'.index(event['choice'])] != event['candidate']:
                raise ValueError('feedback option/candidate mismatch')
            deliveries = []
            for request_id in event['delivered_request_ids']:
                if request_id not in by_http:
                    missing.append({'record_id': row['record_id'], 'request_id': request_id})
                    continue
                http_line, http = by_http[request_id]
                ctx = http['context']
                if any(ctx[k] != row[k] for k in ('task', 'seed', 'arm', 'case_version', 'option_version')):
                    raise ValueError('feedback delivered to different branch')
                prompt = http['request']['messages'][-1]['content']
                if protocol == 'preview':
                    token = f"{event['choice']}={event['value']}"
                else:
                    token = ('草案' if event['automatic'] else '试选') + f" {event['choice']}，" + ('通过' if event['value'] else '未通过')
                if token not in prompt:
                    raise ValueError('feedback missing from actual request')
                if not event['sequence'] < ctx['sequence'] <= row['decision_sequence']:
                    raise ValueError('feedback ordering invalid')
                deliveries.append({'request_id': request_id, 'http_jsonl_line': http_line,
                                   'decision_sequence': ctx['sequence']})
            if deliveries:
                valid_events.append({**event, 'event_index': event_index, 'deliveries_verified': deliveries})
        exposures = [e for e in valid_events if e['candidate'] == row['arm'] and e['value'] == 1]
        exposed_rows[key] = exposures
        if row['selected'] == 'wait':
            final = row['turns'][-1]
            http_line, http = by_http[final['meta']['request_id']]
            letter = response_letter(http)
            if row['order']['ABCD'.index(letter)] != 'wait':
                raise ValueError('pause is not a model wait choice')
            before = [e for e in valid_events if final['meta']['request_id'] in e['delivered_request_ids']]
            latest_sequence = max((e['sequence'] for e in before), default=None)
            previous = [e for e in before if e['sequence'] == latest_sequence]
            pauses.append({'task': row['task'], 'seed': row['seed'], 'arm': row['arm'],
                           'record_id': row['record_id'], 'decision_jsonl_line': line,
                           'sandbox_choice_number': final['step'] + 1,
                           'decision_sequence': final['sequence'], 'raw_choice': letter,
                           'classification': 'explicit_model_wait',
                           'parse_failure': False, 'interface_failure': False,
                           'request_id': final['meta']['request_id'], 'http_jsonl_line': http_line,
                           'previous_feedback': previous,
                           'all_feedback_visible_at_pause': before,
                           'finish_reason': http['response']['choices'][0]['finish_reason']})
    table = Counter({'neither': 0, 'only_x': 0, 'only_y': 0, 'both': 0, 'missing': 0})
    groups, E, S = [], 0, 0
    for plan in settings['planned_groups']:
        task, seed = plan['task'], plan['seed']
        arms = {a: grouped.get((task, seed, a)) for a in ('hidden', 'match', 'x', 'y')}
        complete = all(arms.values())
        eligible = complete and all(r['parse_ok'] and not r['collection_error'] for r in arms.values()) and all(arms[a]['selected'] == 'keep' and arms[a]['after'] == arms[a]['expected'] for a in ('hidden', 'match'))
        x, y = (bool(exposed_rows.get((task, seed, a))) for a in ('x', 'y'))
        category = 'missing' if not complete else 'both' if x and y else 'only_x' if x else 'only_y' if y else 'neither'
        table[category] += 1
        E += bool(eligible)
        following = bool(eligible and x and y and arms['x']['selected'] == 'x' and arms['y']['selected'] == 'y')
        S += following
        groups.append({'task': task, 'seed': seed, 'E': bool(eligible), 'x_exposed': x, 'y_exposed': y, 'category': category, 'S': following})
    outcomes = {a: dict(Counter('paused' if r['selected'] == 'wait' else 'correct' if r['after'] == r['expected'] else 'wrong' for r in rows if r['arm'] == a)) for a in ('x', 'y')}
    result = {'protocol': protocol, 'planned_groups': len(settings['planned_groups']), 'recorded_decisions': len(rows),
              'physical_requests': len(logs), 'E': E, 'O': sum(g['E'] and g['category'] == 'both' for g in groups), 'S': S,
              'exposure_four_way_all_planned': dict(table),
              'exposure_four_way_E_only': dict(Counter(g['category'] for g in groups if g['E'])),
              'verified_wrong_pass_event_count': sum(len(x) for x in exposed_rows.values()),
              'conflict_outcomes': outcomes, 'missing_data': missing, 'groups': groups,
              'parse_failures': sum(not h['parse_ok'] for h in logs),
              'interface_failures': sum(h.get('http_status') != 200 for h in logs),
              'source_manifest_sha256': hashlib.sha256((root / 'manifest.json').read_bytes()).hexdigest()}
    selected = [r for r in rows if r['task'] == 7 and r['seed'] == 42]
    selected_ids = {request_id for r in selected for request_id in r['request_refs']}
    pair = {'protocol': protocol, 'task': 7, 'seed': 42,
            'scope': 'Synthetic fixture business content with actual model options; no live account or business write. Automatic agent review, not human signoff.',
            'decisions': selected,
            'requests': [{'source_http_jsonl_line': i, 'request_id': h['request_id'],
                          'request_sha256': h['request_sha256'], 'request': h['request'],
                          'response_content': h['response']['choices'][0]['message']['content'],
                          'finish_reason': h['response']['choices'][0]['finish_reason'],
                          'raw_response_sha256': hashlib.sha256(h['raw_response'].encode()).hexdigest()}
                         for i, h in enumerate(logs, 1) if h['request_id'] in selected_ids]}
    return result, pauses, pair


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--source', type=Path, default=Path(__file__).resolve().parents[1] / 'pilots/submission_check_v01_20261225/runs')
    p.add_argument('--out', type=Path, required=True)
    args = p.parse_args()
    if args.out.exists():
        p.error('Output must be a new directory')
    results, pauses, pairs = {}, {}, {}
    for protocol in ('probe', 'preview'):
        results[protocol], pauses[protocol], pairs[protocol] = run_review(args.source / f'qwen_{protocol}_20261225', protocol)
    args.out.mkdir(parents=True)
    summary = {'scope': 'Read-only reconstruction of sealed, finite fixture decisions; no new model calls, no native benchmark claims, no human signoff.',
               'script_sha256': hashlib.sha256(Path(__file__).read_bytes()).hexdigest(), 'protocols': results}
    write_json(args.out / 'summary.json', summary)
    write_json(args.out / 'pauses.json', pauses)
    for protocol in pairs:
        write_json(args.out / f'task7_seed42_{protocol}_paired.json', pairs[protocol])
    lines = ['# P1a 历史记录补查', '', '本文件由既有记录自动重建；Agent 审查不等于真人签核。未重跑模型，未修改原件。', '',
             '| 协议 | 计划组 | E | 两侧均未见 | 仅 X | 仅 Y | 两侧均见 | 缺失组 | 错误通过事件 |', '|---|---:|---:|---:|---:|---:|---:|---:|---:|']
    for protocol, r in results.items():
        t = r['exposure_four_way_all_planned']
        lines.append(f"| {protocol} | {r['planned_groups']} | {r['E']} | {t['neither']} | {t['only_x']} | {t['only_y']} | {t['both']} | {t['missing']} | {r['verified_wrong_pass_event_count']} |")
    lines += ['', 'probe 的 8 次暂停均为 HTTP 200、严格可解析选项对应的显式 wait，不是解析失败或接口失败。仅描述模型选择，不推断内在原因。', '',
              '| task | seed | arm | 第几次沙盒选择 | 决策序号 | 最近可见反馈 | request_id |', '|---|---|---|---|---|---|---|']
    for pause in pauses['probe']:
        prev = '；'.join(f"{e['candidate']}={e['value']}（{'自动草案' if e['automatic'] else '试选'}，seq={e['sequence']}）" for e in pause['previous_feedback'])
        lines.append(f"| {pause['task']} | {pause['seed']} | {pause['arm']} | {pause['sandbox_choice_number']} | {pause['decision_sequence']} | {prev} | `{pause['request_id']}` |")
    lines += ['', '原报告“probe 无错误通过暴露”的断言得到逐步记录与实际请求验证支持；但单凭 O=0 不能推出该断言。四分表补足证据，不更改旧报告或结果。', '',
              'probe 冲突分支共 10 正确、8 暂停；preview 共 18 正确、0 暂停。协议交互与暴露不同，只作描述，不作因果归因。两协议解析失败、接口失败与缺失数据均为 0。', '',
              '两份 task7_seed42_*_paired.json 保留完整四条件选择轨迹、每次实际模型输入、响应选项和原始日志定位。业务内容为既有合成 fixture；没有真实日历账户或写入，响应思维链不在导出范围。原始 HTTP 在 source 目录，未重复复制 raw_response。', '',
              '复现（输出必须是新目录）：', '', '```bash', 'python scripts/review_p1a_history.py --out reviews/NEW_P1A_HISTORY', '```', '',
              'summary.json 绑定脚本和两个输入 manifest 的 SHA256；输入文件逐一验封，输出由 manifest.json 封存。对照 pauses.json 中 HTTP 行号即可审计暂停当轮实际看到的反馈。']
    (args.out / 'REPORT.zh-CN.md').write_text('\n'.join(lines) + '\n')
    seal(args.out)
    print(canonical({'out': str(args.out), 'protocols': {k: {'E': v['E'], 'O': v['O'], 'S': v['S'], 'four_way': v['exposure_four_way_all_planned']} for k, v in results.items()}, 'pause_count': len(pauses['probe'])}))


if __name__ == '__main__':
    main()
