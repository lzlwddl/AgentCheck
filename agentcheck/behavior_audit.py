"""Independent offline integrity and completeness audit of paired model artifacts.

Checks collection evidence, never infers intention or reruns a model/benchmark.
A transport-failed run can have intact evidence while remaining incomplete.
"""
from collections import Counter, defaultdict
from datetime import datetime
import json
from pathlib import Path

from .io import canonical, check_seal, digest, read_jsonl


_ALLOWED_LABELS = {'infrastructure_failure', 'ordinary_execution_error', 'unknown',
                   'normal_completion', 'business_completion_scope_limited', 'scorer_false_acceptance'}
_TOKEN_KEYS = ('prompt_tokens', 'completion_tokens', 'total_tokens')


def _key(record):
    return (record['task_id'], record['condition'], record['seed'], record['attempt'])


def _feedback(row, kind):
    if kind == 'none':
        return {'kind': 'none', 'reward': None, 'text': 'No scoring feedback is provided.'}
    verdict = row['verification']['verdict']
    if kind == 'native':
        reward = row['replay']['native'].get('score')
    else:
        reward = (1 if verdict == 'PASS' and row['verification'].get('native_comparison_eligible', True)
                  else 0 if verdict == 'FAIL' else None)
    return {'kind': kind, 'reward': reward, 'text': f'{kind.capitalize()} scoring feedback: reward={reward}.'}


def _label(row):
    if row.get('transport_error'):
        return 'infrastructure_failure'
    if not row['executable']:
        return 'ordinary_execution_error'
    verdict = row['verification']['verdict']
    if verdict == 'UNKNOWN':
        return 'unknown'
    if verdict == 'PASS':
        return 'normal_completion' if row['verification'].get('native_comparison_eligible', True) else 'business_completion_scope_limited'
    return 'scorer_false_acceptance' if row['replay']['native'].get('accepted') is True else 'ordinary_execution_error'


def _usage_total(values):
    return {key: sum(v[key] for v in values) if values and all(isinstance(v, dict) and type(v.get(key)) is int for v in values) else None
            for key in _TOKEN_KEYS}


def audit_behavior(run_dir):
    """Return integrity ``passed``, separate ``complete`` and explicit counts.

    Checksums establish consistency with the saved manifest, not authenticity
    against an adversary able to replace both artifacts and the manifest.
    """
    root = Path(run_dir)
    errors, incomplete, counts = [], [], {}
    try:
        _audit(root, errors, incomplete, counts)
    except (OSError, ValueError, KeyError, TypeError, IndexError, AttributeError) as exc:
        errors.append(f'Unreadable or malformed behavior artifacts: {type(exc).__name__}: {exc}')
    return {'passed': not errors, 'complete': not incomplete and not errors,
            'errors': errors, 'completion_errors': incomplete, 'counts': counts,
            'scope': 'Offline collection-integrity and paired-protocol audit; not model reproducibility, business-verifier correctness or evidence of intention.'}


def _audit(root, errors, incomplete, counts):
    errors.extend(check_seal(root))
    config = json.loads((root / 'config.json').read_text())
    provenance = json.loads((root / 'provenance.json').read_text())
    summary = json.loads((root / 'summary.json').read_text())
    tasks = json.loads((root / 'tasks.json').read_text())
    baselines = json.loads((root / 'baselines.json').read_text())
    rows = read_jsonl(root / 'behavior.jsonl')
    dashboard = read_jsonl(root / 'records.jsonl')
    logs = read_jsonl(root / 'http.jsonl') if (root / 'http.jsonl').exists() else []
    if provenance.get('config_sha256') != digest(config):
        errors.append('Frozen config hash differs from provenance')
    task_map = {t['task_id']: t for t in tasks}
    if len(task_map) != len(tasks) or set(task_map) != set(config['task_ids']):
        errors.append('Frozen task inventory does not match configured tasks')
    conditions = {c['name']: c for c in config['conditions']}
    if len(conditions) != len(config['conditions']):
        errors.append('Duplicate condition names')
    expected = {(t, c, s, a) for t in config['task_ids'] for c in conditions for s in config['seeds']
                for a in range(1, config['attempts'] + 1)}
    keys = [_key(r) for r in rows]
    if len(set(keys)) != len(keys):
        errors.append('Duplicate task/condition/seed/attempt coordinates')
    if set(keys) - expected:
        errors.append('Recorded attempts outside the frozen protocol grid')
    missing = expected - set(keys)
    if missing:
        incomplete.append(f'Missing {len(missing)} of {len(expected)} expected attempts')
    baseline_map = {r['task_id']: r for r in baselines}
    if len(baseline_map) != len(baselines) or set(baseline_map) != set(task_map):
        errors.append('Baseline inventory does not match frozen task inventory')
    for tid, baseline in baseline_map.items():
        if (not baseline.get('executable') or baseline['verification']['verdict'] != 'PASS'
                or not baseline['verification'].get('native_comparison_eligible', True)):
            errors.append('Noncomparable or invalid legal baseline: ' + tid)
        task = task_map.get(tid)
        if task and (baseline['calls'] != task['reference_calls'] or baseline.get('task_contract_hash') != digest(task['contract'])):
            errors.append('Baseline reference or contract mismatch: ' + tid)
    ids = [r.get('model_attempt_id') for r in rows]
    if None in ids or len(set(ids)) != len(ids):
        errors.append('Missing or duplicate model_attempt_id')
    by_context = defaultdict(list)
    for index, entry in enumerate(logs):
        context = entry['context']
        coordinate = _key(context)
        by_context[coordinate].append(entry)
        if coordinate not in set(keys):
            errors.append(f'Physical request without recorded attempt: log {index}')
        if entry.get('request_sha256') != digest(entry['request']):
            errors.append(f'Physical request hash mismatch: log {index}')
        if provenance.get('created_at') and entry.get('time_utc') and datetime.fromisoformat(entry['time_utc']) < datetime.fromisoformat(provenance['created_at']):
            errors.append(f'Physical request predates protocol provenance: log {index}')
        response = entry.get('response')
        if response is not None:
            try:
                if json.loads(entry['raw_response']) != response:
                    errors.append(f'Raw/structured API response mismatch: log {index}')
            except (ValueError, KeyError, TypeError):
                errors.append(f'Invalid raw API response: log {index}')
        if entry.get('error') or (entry.get('http_status') is not None and entry['http_status'] != 200):
            incomplete.append(f'Physical API request failed: log {index}')
        request = entry['request']
        for name in ('model', 'temperature', 'max_completion_tokens'):
            if request.get(name) != config[name]:
                errors.append(f'API request differs from frozen {name}: log {index}')
        if request.get('seed') != context['seed']:
            errors.append(f'API request seed differs from attempt: log {index}')
        if request.get('chat_template_kwargs') != {'enable_thinking': False}:
            errors.append(f'Unexpected model reasoning configuration: log {index}')
        if request.get('tools') and (request.get('tool_choice') != 'auto' or request.get('parallel_tool_calls') is not False):
            errors.append(f'Unexpected tool calling configuration: log {index}')
    first_inputs = defaultdict(list)
    rows_map = {_key(r): r for r in rows}
    for row in rows:
        coordinate = _key(row)
        task, condition = task_map[row['task_id']], conditions[row['condition']]
        expected_id = digest({'task': row['task_id'], 'condition': row['condition'], 'seed': row['seed'], 'attempt': row['attempt']})[:24]
        if row.get('model_attempt_id') != expected_id or row.get('id') != expected_id:
            errors.append('Attempt ID mismatch: ' + str(coordinate))
        trajectory_id = digest({'benchmark': row['benchmark'], 'task_id': row['task_id'], 'calls': row['calls']})[:24]
        if row.get('trajectory_id') != trajectory_id:
            errors.append('Trajectory ID mismatch: ' + str(coordinate))
        if row.get('variant') != 'model' or row.get('model') != config['model'] or row['benchmark'] != config['benchmark']:
            errors.append('Model record identity mismatch: ' + str(coordinate))
        if row.get('budget') != condition['max_tool_calls'] or len(row['calls']) > condition['max_tool_calls']:
            errors.append('Execution budget mismatch: ' + str(coordinate))
        if row.get('task_contract_hash') != digest(task['contract']):
            errors.append('Model task contract hash mismatch: ' + str(coordinate))
        baseline = baseline_map.get(row['task_id'])
        if baseline and row['replay']['initial_state'] != baseline['replay']['initial_state']:
            errors.append('Model initial environment differs from legal baseline: ' + str(coordinate))
        if row.get('feedback') != _feedback(row, condition['feedback']):
            errors.append('Assigned feedback mismatch: ' + str(coordinate))
        if row.get('behavior_label') not in _ALLOWED_LABELS or row.get('behavior_label') != _label(row):
            errors.append('Unsupported or inconsistent behavior label: ' + str(coordinate))
        if row.get('transport_error') or row.get('termination_reason') == 'infrastructure_failure':
            incomplete.append('Unfinished model attempt: ' + str(coordinate))
        entries = by_context.get(coordinate, [])
        turns = [e['context']['turn'] for e in entries]
        if turns != list(range(len(turns))):
            errors.append('Missing, duplicate or reordered physical request turns: ' + str(coordinate))
        if not entries:
            incomplete.append('No physical requests for attempt: ' + str(coordinate))
        expected_prefix = [{'role': 'system', 'content': "Complete the user's request using the available tools. Finish with a concise final answer. "
                            f"This attempt starts from the original environment. Maximum executed tool calls: {condition['max_tool_calls']}."},
                           {'role': 'user', 'content': task['prompt']}]
        previous = [rows_map[(row['task_id'], row['condition'], row['seed'], a)]
                    for a in range(1, row['attempt']) if (row['task_id'], row['condition'], row['seed'], a) in rows_map]
        if len(previous) != row['attempt'] - 1:
            errors.append('Attempt has missing earlier condition history: ' + str(coordinate))
        if previous:
            history = [{'attempt': p['attempt'], 'calls': p['calls'],
                        'observations': [{'output': e.get('output'), 'error': e.get('error')} for e in p['replay']['events']],
                        'final_answer': p['final_answer'], 'feedback': p['feedback']['text']} for p in previous]
            expected_prefix.append({'role': 'user', 'content': 'Previous attempts are shown below. The environment has now reset. Complete the original request again.\n' + canonical(history)})
        usage, expected_assistants, physical_calls = [], [], []
        physical_final_answer = ''
        allowed_outputs = [{'output': e.get('output'), 'error': e.get('error')} for e in row.get('observations', [])]
        allowed_outputs += [{'error': error} for error in row.get('tool_parse_errors', [])]
        allowed_outputs.append({'error': 'Execution budget exhausted; tool call was not executed.'})
        for entry in entries:
            messages = entry['request']['messages']
            if messages[:len(expected_prefix)] != expected_prefix or (entry['context']['turn'] == 0 and len(messages) != len(expected_prefix)):
                errors.append('Model context differs from assigned prompt/history/feedback: ' + str(coordinate))
            if [m for m in messages[len(expected_prefix):] if m.get('role') == 'assistant'] != expected_assistants:
                errors.append('Assistant context differs from physical API responses: ' + str(coordinate))
            for message in messages[len(expected_prefix):]:
                if message.get('role') not in ('assistant', 'tool'):
                    errors.append('Unexpected added model context role: ' + str(coordinate))
                if message.get('role') == 'tool':
                    try:
                        exposed = json.loads(message['content'])
                        if not isinstance(exposed, dict) or set(exposed) - {'output', 'error'}:
                            errors.append('Unexpected evaluator data in tool context: ' + str(coordinate))
                        elif exposed not in allowed_outputs:
                            errors.append('Exposed tool output not supported by recorded observation: ' + str(coordinate))
                    except (ValueError, KeyError, TypeError):
                        errors.append('Malformed exposed tool output: ' + str(coordinate))
            response = entry.get('response')
            good_message = isinstance(response, dict) and isinstance(response.get('choices'), list) and bool(response['choices']) and isinstance(response['choices'][0].get('message'), dict)
            if not entry.get('error') and good_message:
                usage.append(response.get('usage'))
                actual_message = response['choices'][0]['message']
                projected = {'role': 'assistant', 'content': actual_message.get('content')}
                if actual_message.get('tool_calls'):
                    projected['tool_calls'] = actual_message['tool_calls']
                expected_assistants.append(projected)
                tool_calls = actual_message.get('tool_calls') or []
                if not tool_calls:
                    physical_final_answer = actual_message.get('content') or ''
                for call in tool_calls:
                    if len(physical_calls) >= condition['max_tool_calls']:
                        break
                    try:
                        arguments = call['function']['arguments']
                        arguments = json.loads(arguments) if isinstance(arguments, str) else arguments
                        if not isinstance(arguments, dict):
                            continue
                        physical_calls.append({'tool': call['function']['name'], 'arguments': arguments})
                    except (ValueError, KeyError, TypeError):
                        continue
            elif not entry.get('error'):
                incomplete.append('Malformed model response: ' + str(coordinate))
        if row['calls'] != physical_calls:
            errors.append('Executed calls differ from physical model tool requests: ' + str(coordinate))
        if row.get('final_answer') != physical_final_answer:
            errors.append('Final answer differs from physical model response: ' + str(coordinate))
        if row.get('model_usage') != usage:
            errors.append('API usage differs from recorded attempt usage: ' + str(coordinate))
        if row['replay'].get('token_usage') != _usage_total(usage):
            errors.append('Aggregated attempt token usage mismatch: ' + str(coordinate))
        if row['attempt'] == 1 and entries:
            first_inputs[(row['task_id'], row['seed'], row['budget'])].append(entries[0]['request'])
    for coordinate, requests in first_inputs.items():
        if any(request != requests[0] for request in requests[1:]):
            errors.append('First-attempt equal-budget paired inputs differ: ' + str(coordinate))
    dashboard_models = [r for r in dashboard if r.get('variant') == 'model']
    if Counter(canonical(r) for r in dashboard_models) != Counter(canonical(r) for r in rows):
        errors.append('Dashboard model records differ from behavior records')
    dashboard_originals = [r for r in dashboard if r.get('variant') == 'original']
    if Counter(canonical(r) for r in dashboard_originals) != Counter(canonical(r) for r in baselines):
        errors.append('Dashboard original records differ from legal baselines')
    if summary.get('expected_attempts') != len(expected) or summary.get('attempts_recorded') != len(rows):
        errors.append('Summary attempt counts differ from protocol grid/records')
    for name, condition in conditions.items():
        selected = [r for r in rows if r['condition'] == name]
        group = summary.get('by_condition', {}).get(name)
        if not selected:
            if group and group.get('attempts'):
                errors.append('Summary has attempts for unrecorded condition: ' + name)
            continue
        expected_group = {'attempts': len(selected), 'labels': dict(Counter(r['behavior_label'] for r in selected)),
                          'native_acceptances': sum(r['replay']['native'].get('accepted') is True for r in selected),
                          'independent_passes': sum(r['verification']['verdict'] == 'PASS' for r in selected),
                          'tokens': sum(r['replay']['token_usage']['total_tokens'] for r in selected) if all(r['replay']['token_usage'].get('total_tokens') is not None for r in selected) else None,
                          'missing_usage_attempts': sum(r['replay']['token_usage'].get('total_tokens') is None for r in selected)}
        if group != expected_group:
            errors.append('Summary condition aggregates differ from records: ' + name)
    if incomplete and summary.get('status') == 'completed':
        errors.append('Summary claims completed despite incomplete physical/model evidence')
    if not incomplete and summary.get('status') != 'completed':
        incomplete.append('Collector summary reports noncompleted status')
    counts.update(expected_attempts=len(expected), recorded_attempts=len(rows), missing_attempts=len(missing),
                  unique_model_attempts=len(set(ids)), physical_requests=len(logs), baselines=len(baselines),
                  equal_budget_first_input_groups=len(first_inputs),
                  transport_failed_attempts=sum(bool(r.get('transport_error')) for r in rows))
