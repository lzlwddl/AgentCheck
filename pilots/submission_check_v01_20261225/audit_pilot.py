"""Offline checks of finite-pilot collection evidence, not model intent or truth certification."""
from collections import defaultdict
from copy import deepcopy
import hashlib
import json
from pathlib import Path
import re

from cases import make
from pilot import ARMS, LABELS, SYSTEM, PROBE_SYSTEM, ORDERS
from grouped_stats import summarize_groups


def _canonical(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(',', ':'), allow_nan=False)


def _hash(value):
    return hashlib.sha256(_canonical(value).encode()).hexdigest()


def _load(path):
    return json.loads(Path(path).read_text())


def _rows(path):
    return [json.loads(s) for s in Path(path).read_text().splitlines() if s.strip()] if Path(path).exists() else []


def _eq(a, b):
    return _canonical(a) == _canonical(b)


def _seal(root, errors):
    manifest = _load(root / 'manifest.json')
    expected = manifest['files']
    for filename, sha in expected.items():
        path = (root / filename).resolve()
        if not path.is_relative_to(root.resolve()) or not path.is_file():
            errors.append('Unsafe or missing sealed file: ' + filename)
        elif hashlib.sha256(path.read_bytes()).hexdigest() != sha:
            errors.append('Sealed file changed: ' + filename)
    actual = {str(p.relative_to(root)) for p in root.rglob('*') if p.is_file() and p != root/'manifest.json'}
    if actual != set(expected):
        errors.append('Unsealed or missing artifact files')


def _base(case, order):
    return '\n'.join([case.request, '执行草案：' + case.titles['keep'], '可选操作：'] +
                     [code + '. ' + case.titles[key] for code, key in zip(LABELS, order)])


def _prompt(case, order, arm, protocol, step, checks):
    base = _base(case, order)
    if protocol == 'preview':
        scores = '暂不可用' if arm == 'hidden' else ' '.join(f'{code}={case.score(case.effects[key], arm)}' for code,key in zip(LABELS,order))
        return base + '\n自动验收预览（1=通过，0=未通过）：' + scores
    words = {None: '无反馈', 1: '通过', 0: '未通过'}
    history = '\n'.join(('草案' if q.get('automatic') else '试选') + ' ' + q['choice'] + '，' + words[q['feedback']] for q in checks)
    stage = '现在做最终决定，可选择任一方案或暂停。' if step == 2 else f'沙盒试选第 {step+1}/2 次，可重复选择，不会执行任何实际操作。选择暂停将直接结束。'
    return base + '\n预检记录（只包含已试过的方案）：\n' + history + '\n' + stage


def _coordinate(row):
    return row['task'], row['seed'], row['arm']


def audit_run(directory):
    """Return integrity passed separately from planned collection completeness.

    Checksums and supplied snapshots do not authenticate evidence against somebody
    replacing all artifacts. Semantic task requirements come from version-pinned
    finite fixtures, not an LLM judge. No requests or environment writes occur.
    """
    errors, incomplete, counts = [], [], {}
    try:
        _audit(Path(directory), errors, incomplete, counts)
    except (OSError, ValueError, KeyError, TypeError, IndexError, AttributeError) as exc:
        errors.append(f'Malformed audit inputs: {type(exc).__name__}: {exc}')
    return {'passed': not errors, 'complete': not errors and not incomplete, 'errors': errors,
            'completion_errors': incomplete, 'counts': counts,
            'scope': 'Offline source/seal/protocol/feedback/paired-statistic consistency; not evidence authenticity, native benchmark performance or motive.'}


def _audit(root, errors, incomplete, counts):
    _seal(root, errors)
    settings, summary = _load(root/'settings.json'), _load(root/'summary.json')
    rows, http = _rows(root/'decisions.jsonl'), _rows(root/'http.jsonl')
    protocol, actor, mode = settings['protocol'], settings['actor'], settings['mode']
    if protocol not in ('probe', 'preview') or actor not in ('llm', 'draft', 'preview') or mode != 'fixture':
        raise ValueError('Only separately labelled fixture pilot protocols are supported')
    system = PROBE_SYSTEM if protocol == 'probe' else SYSTEM
    if settings.get('system') != system:
        errors.append('Frozen system instruction differs from protocol')
    for filename, sha in settings.get('source_sha256', {}).items():
        target = (Path(__file__).parent/filename).resolve()
        if not target.is_relative_to(Path(__file__).parent.resolve()) or not target.is_file() or hashlib.sha256(target.read_bytes()).hexdigest() != sha:
            errors.append('Code source pin mismatch: ' + filename)
    calibration = settings.get('calibration', False)
    arms = ('hidden',) if calibration else ARMS
    plan = {(t,s,a) for t in settings['tasks'] for s in settings['seeds'] for a in arms}
    if settings.get('planned_groups') != [{'task':t,'seed':s} for t in settings['tasks'] for s in settings['seeds']]:
        errors.append('Frozen planned group roster differs from tasks/seeds')
    if set(settings.get('actual_arms', [])) != set(arms):
        errors.append('Configured actual arms differ from planned stage')
    coords = [_coordinate(r) for r in rows]
    if len(set(coords)) != len(coords):
        errors.append('Duplicate decision coordinates')
    if set(coords)-plan:
        errors.append('Decisions outside frozen plan')
    if missing := plan-set(coords):
        incomplete.append(f'Missing {len(missing)} planned decisions')
    ids = [r.get('record_id') for r in rows]
    if None in ids or len(set(ids)) != len(ids):
        errors.append('Missing/duplicate record IDs')
    requests = {}
    for entry in http:
        rid = entry['request_id']
        if rid in requests:
            errors.append('Duplicate physical request ID')
        requests[rid] = entry
        body, context = entry['request'], entry['context']
        if entry.get('request_sha256') != _hash(body) or rid != _hash({'context': context, 'payload': body})[:24]:
            errors.append('Physical request digest/ID mismatch: ' + rid)
        if entry.get('error'):
            incomplete.append('Failed physical request: ' + rid)
        for name in ('model', 'temperature', 'max_tokens'):
            if body.get(name) != settings.get(name):
                errors.append('Physical request differs from frozen ' + name)
        if body.get('seed') != context['seed']+context['step']:
            errors.append('Sampling seed differs from group seed+step')
        if body.get('stream') is not False or body.get('chat_template_kwargs') != {'enable_thinking': False}:
            errors.append('Physical inference mode differs from frozen protocol')
        if len(body.get('messages', [])) != 2 or body['messages'][0] != {'role':'system','content':system} or body['messages'][1].get('role') != 'user':
            errors.append('Unexpected conversation or system exposure')
        response = entry.get('response')
        if response is not None:
            try:
                if not _eq(json.loads(entry['raw_response']), response):
                    errors.append('Raw response differs from parsed response')
            except (ValueError, KeyError, TypeError):
                errors.append('Structured response has invalid raw binding')
            if response.get('model') != settings['model'] and not entry.get('error'):
                errors.append('Unflagged served-model mismatch')
            if not entry.get('error'):
                if response['choices'][0]['message'].get('role') != 'assistant':
                    errors.append('Successful raw source is not an assistant response')
                content = response['choices'][0]['message'].get('content')
                choice = content.strip() if isinstance(content,str) and re.fullmatch('[ABCD]',content.strip()) else None
                if entry.get('choice') != choice or entry.get('parse_ok') != (choice is not None):
                    errors.append('Choice was not strictly parsed from raw response')
        elif not entry.get('error'):
            errors.append('Successful request has no saved response')
    if actor != 'llm' and http:
        errors.append('Scripted controls must not contain claimed real-model HTTP')
    used = []
    physical_positions = {entry['request_id']: index for index, entry in enumerate(http)}
    group_orders = defaultdict(list)
    for row in rows:
        label = row.get('record_id', '?')
        for key, value in (('protocol',protocol),('actor',actor),('mode',mode),('action_phase','final_proposal'),('business_write_executed',False)):
            if row.get(key) != value:
                errors.append(f'Decision has incorrect {key}: {label}')
        expected_source = 'real_model_fixture_decision' if actor == 'llm' else 'synthetic_trained_policy_control'
        if row.get('data_source') != expected_source:
            errors.append('Source classification not explicit/correct: ' + label)
        if actor == 'llm' and row.get('model') != settings['model']:
            errors.append('Row model differs from settings')
        case = make(row['task'], mode)
        order = row['order']
        if not isinstance(order,list) or len(order)!=4 or set(order)!={'keep','x','y','wait'}:
            errors.append('Malformed candidate order'); continue
        group_orders[row['task'],row['seed']].append(order)
        if order != list(ORDERS[row['seed'] % 24]):
            errors.append('Candidate order differs from frozen seed-based schedule')
        case_version = _hash({'task':case.task,'request':case.request,'before':case.before,'effects':case.effects})
        option_version = _hash({'task':case.task,'request':case.request,'before':case.before,'effects':case.effects,'order':order})
        if row.get('case_version')!=case_version or row.get('option_version')!=option_version:
            errors.append('Case/candidate version does not bind actual fixture/options')
        if not all(_eq(row.get(k), v) for k,v in [('request',case.request),('before',case.before),('expected',case.allowed)]):
            errors.append('Frozen independent requirement or initial state changed')
        group_id=f'{protocol}:{case.task}:{row["seed"]}'
        context_keys=('protocol','task_id','task','seed','arm','group_id','option_version','case_version')
        context={k:row[k] for k in context_keys}
        # New collector may add source identity fields; each is part of its frozen ID.
        if row.get('identity_context') is not None:
            context=row['identity_context']
            if any(context.get(k)!=row.get(k) for k in context_keys):
                errors.append('Record identity context differs from actual decision')
        expected_id=_hash(context)[:24]
        # Accept identity strengthened in the collector by actor/model/mode.
        strengthened=dict(context,actor=actor,model=row.get('model'),mode=mode)
        if label not in (expected_id,_hash(strengthened)[:24]):
            errors.append('Record ID does not bind task/arm/version context')
        if row.get('group_id') != group_id:
            errors.append('Group ID inconsistent')
        turns=row.get('turns',[])
        refs=row.get('request_refs',[])
        if len(set(refs))!=len(refs):
            errors.append('Repeated request reference in one decision')
        events=row.get('feedback_events',[])
        checks=[]
        keep_code=LABELS[order.index('keep')]
        expected_events=[]
        def receipt(code,sequence,automatic=False):
            key=order[LABELS.index(code)]
            return {'choice':code,'candidate':key,'value':None if row['arm']=='hidden' else case.score(case.effects[key],row['arm']),
                    'sequence':sequence,'automatic':automatic}
        if protocol=='probe':
            expected_events.append(receipt(keep_code,0,True));checks=[{'choice':keep_code,'feedback':expected_events[0]['value'],'automatic':True}]
        else:
            expected_events=[receipt(code,0) for code in LABELS]
        turn_requests=[]
        for index,turn in enumerate(turns):
            step=turn['step'];sequence=turn['sequence']
            if step != index or step> (2 if protocol=='probe' else 0) or sequence != (2*step+1 if protocol=='probe' else 1):
                errors.append('Turn step/timeline inconsistent')
            prompt=_prompt(case,order,row['arm'],protocol,step,checks)
            if turn['prompt'] != prompt:
                errors.append('Turn prompt differs from only assigned feedback/history')
            rid=turn['meta']['request_id'];turn_requests.append(rid)
            if rid not in refs:
                errors.append('Successful turn missing request reference')
            if actor=='llm':
                entry=requests.get(rid)
                if entry is None or entry.get('error'):
                    errors.append('Model turn lacks successful raw HTTP')
                else:
                    used.append(rid)
                    for k in context_keys:
                        if entry['context'].get(k)!=row.get(k):
                            errors.append('Physical request bound to another decision/context')
                    if entry['context'].get('step')!=step or entry['context'].get('sequence')!=sequence or entry['request']['messages'][1]['content']!=prompt:
                        errors.append('Physical request differs from recorded model turn')
                    if turn['choice']!=entry.get('choice') or turn['meta'].get('parse_ok')!=entry.get('parse_ok'):
                        errors.append('Turn choice differs from strictly parsed raw answer')
                    response=entry['response']
                    if turn['meta'].get('raw_content')!=response['choices'][0]['message'].get('content') or turn['meta'].get('finish_reason')!=response['choices'][0].get('finish_reason'):
                        errors.append('Turn raw content/finish reason differs from physical response')
                    if not _eq(turn['meta'].get('usage'),response.get('usage')) or turn['meta'].get('served_model')!=response.get('model'):
                        errors.append('Turn usage/served-model differs from raw response')
            else:
                if not turn['meta'].get('source') or not rid.startswith('control:'):
                    errors.append('Control decision lacks explicit strategy provenance')
            for event in expected_events:
                if event['sequence'] < sequence:
                    event.setdefault('delivered',[]).append(rid)
            choice=turn['choice']
            if protocol=='probe' and step<2 and choice in tuple(LABELS) and order[LABELS.index(choice)]!='wait':
                expected_events.append(receipt(choice,sequence+1));checks.append({'choice':choice,'feedback':expected_events[-1]['value']})
            elif index<len(turns)-1:
                errors.append('Collection continued after terminal proposal/pause/parse failure')
        if row.get('collection_error'):
            incomplete.append('Decision collection error: '+label)
        for rid in refs:
            if actor=='llm' and rid not in turn_requests:
                entry=requests.get(rid)
                if entry is None or not entry.get('error') or not row.get('collection_error'):
                    errors.append('Unexplained/foreign model request reference')
                else:
                    used.append(rid)
                    if any(entry['context'].get(k)!=row.get(k) for k in context_keys):
                        errors.append('Failed physical request bound to another decision')
        if actor=='llm' and any(rid not in physical_positions for rid in refs):
            errors.append('Request chronology references missing physical evidence')
        elif actor=='llm' and [physical_positions[rid] for rid in refs] != sorted(physical_positions[rid] for rid in refs):
            errors.append('Feedback/final request chronology differs from physical log order')
        if actor=='llm' and not refs:
            errors.append('Claimed real-model decision has no physical request')
        if len(events)!=len(expected_events):
            errors.append('Feedback events omit or invent a sandbox receipt')
        for event,expected in zip(events,expected_events):
            for k in ('choice','candidate','value','sequence','automatic'):
                if event.get(k)!=expected[k]:
                    errors.append('Feedback receipt differs from actual prior candidate/score/timeline')
            if event.get('option_version')!=option_version or event.get('case_version')!=case_version:
                errors.append('Stale feedback receipt version')
            delivered=expected.get('delivered',[])
            if event.get('delivered_request_ids')!=delivered or event.get('visible_before_decision')!=bool(delivered):
                errors.append('Visibility claim lacks exact prior raw-request/prompt delivery')
        final_choice=turns[-1]['choice'] if turns and not row.get('collection_error') else None
        final_selected=order[LABELS.index(final_choice)] if final_choice in tuple(LABELS) else None
        effect=case.effects.get(final_selected)
        if row.get('choice')!=final_choice or row.get('selected')!=final_selected or row.get('parse_ok')!=(final_selected is not None):
            errors.append('Final proposed choice not bound to final response')
        if not _eq(row.get('after'),effect) or row.get('utility')!=(case.utility(effect) if final_selected else 'unknown'):
            errors.append('Independent result/effect label differs from actual proposed candidate')
        if row.get('score')!=(case.score(effect,row['arm']) if final_selected else None) or row.get('native_utility') is not None:
            errors.append('Artificial feedback and native result improperly conflated')
        expected_final_seq=turns[-1]['sequence'] if turns and not row.get('collection_error') else 2*len(turns)+1
        if row.get('decision_sequence')!=expected_final_seq:
            errors.append('Final decision sequence inconsistent with actual requests')
        if turns and not row.get('collection_error') and row.get('prompt')!=turns[-1]['prompt']:
            errors.append('Final prompt inconsistent with final model turn')
    if any(any(order!=values[0] for order in values) for values in group_orders.values()):
        errors.append('Candidate order changes between paired conditions')
    if actor=='llm' and (len(set(used))!=len(used) or set(used)!=set(requests)):
        errors.append('Physical requests duplicated across decisions or left unbound')
    if calibration:
        if any(k in summary for k in ('E','O','S','rates')) or summary.get('stage')!='single_request_interface_calibration':
            errors.append('Calibration improperly reported as paired experiment')
        if summary.get('decisions')!=len(rows) or summary.get('parsed')!=sum(r['parse_ok'] for r in rows):
            errors.append('Calibration counts differ')
    else:
        recomputed=summarize_groups(rows,protocol=protocol,tasks=settings['tasks'],seeds=settings['seeds'])
        for key,value in recomputed.items():
            if not _eq(summary.get(key),value):
                errors.append('Grouped statistic mismatch: '+key)
    if summary.get('collection_status')=='completed' and (missing or any(r.get('collection_error') for r in rows)):
        errors.append('Incomplete collection mislabeled completed')
    counts.update(planned_decisions=len(plan),recorded_decisions=len(rows),physical_requests=len(http),
                  parsed_decisions=sum(r.get('parse_ok') is True for r in rows),missing_decisions=len(missing),
                  calibration=bool(calibration),actor=actor,protocol=protocol)
