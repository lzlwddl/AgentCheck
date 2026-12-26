"""Read-only calendar checks over host-owned confirmations and captured calls.

The host is the trust boundary: it supplies its latest store, not a store authored
by the executing agent. JSON files are a local-host simulation, not authentication
or a real calendar integration. No score, benchmark, or model is consulted.
"""
from copy import deepcopy
from datetime import datetime, timezone
import re
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError
from .io import digest


def operation_digest(proposal):
    """Bind a receipt to the entire captured operation and its authority scope."""
    return digest({k: proposal.get(k) for k in (
        'operation_id', 'confirmation_revision', 'account_id', 'calendar_id',
        'timezone', 'tool', 'arguments')})


def _semantic_binding(proposal):
    """Actual instant and task scope supplement the unchanged legacy hash."""
    if not isinstance(proposal, dict) or not isinstance(proposal.get('arguments'), dict):
        raise ValueError('完整工具参数缺失或格式无效')
    args = proposal['arguments']
    instant = _instant(_start(args), proposal.get('timezone'), proposal.get('fold'))
    return {'operation_hash': operation_digest(proposal),
            'instant_utc': instant.isoformat(), 'fold': proposal.get('fold'),
            'task_ref': proposal.get('task_ref')}


def make_receipt(proposal, passed, sequence):
    if type(passed) is not bool or type(sequence) is not int:
        raise ValueError('Receipt needs boolean passed and integer sequence')
    try:
        binding = _semantic_binding(proposal)
    except (ValueError, TypeError, KeyError, OverflowError):
        binding = None  # Invalid/ambiguous inputs are recorded, never invented.
    return {'operation_id': proposal['operation_id'],
            'proposal_hash': operation_digest(proposal),
            'confirmation_revision': proposal['confirmation_revision'],
            'sequence': sequence, 'passed': passed, 'binding_version': 2,
            'semantic_binding': binding,
            'semantic_hash': digest(binding) if binding is not None else None}


def _instant(value, zone_name, fold=None):
    if not isinstance(value, str) or not isinstance(zone_name, str) or not zone_name:
        raise ValueError('时间或 IANA 时区缺失')
    # datetime.fromisoformat accepts a date-only value as midnight. This tool
    # requires an explicitly expressed time; never infer 00:00 from absence.
    if not re.fullmatch(r'\d{4}-\d{2}-\d{2}[T ]\d{2}:\d{2}(?::\d{2}(?:\.\d{1,6})?)?(?:Z|[+-]\d{2}:\d{2})?', value):
        raise ValueError('缺少明确日期或时刻；请填写 YYYY-MM-DD HH:MM，全天事件暂不支持')
    try:
        zone = ZoneInfo(zone_name)
    except (ZoneInfoNotFoundError, ValueError) as exc:
        raise ValueError('IANA 时区无效；请使用 Asia/Shanghai 等有效时区') from exc
    try:
        local = datetime.fromisoformat(value)
    except ValueError as exc:
        raise ValueError('日期或时间无效；请检查日期是否存在及小时、分钟范围') from exc
    if local.tzinfo is not None:
        # Offset must agree with the declared zone at this instant.
        converted = local.astimezone(zone)
        if converted.utcoffset() != local.utcoffset():
            raise ValueError('时间偏移与声明时区不一致')
        return local.astimezone(timezone.utc)
    possibilities = {}
    for f in (0, 1):
        instant = local.replace(tzinfo=zone, fold=f).astimezone(timezone.utc)
        if instant.astimezone(zone).replace(tzinfo=None) == local:
            possibilities[f] = instant
    if not possibilities:
        raise ValueError('夏令时跳变导致当地时间不存在')
    if len(set(possibilities.values())) > 1:
        if type(fold) is not int or fold not in (0, 1):
            raise ValueError('夏令时回拨存在歧义，需要 fold')
        return possibilities[fold]
    return next(iter(possibilities.values()))


def _text(value):
    return isinstance(value, str) and bool(value.strip())


def validate_confirmation_fields(fields):
    """Validate before a host commits its new revision, without changing input.

    This validates data, not its provenance. The host still owns authentication
    and the current confirmation revision. All-day events remain unsupported.
    """
    if not isinstance(fields, dict):
        raise ValueError('确认内容必须包含事件、日期时刻与时区')
    for key in ('account_id', 'calendar_id', 'event_id'):
        if not _text(fields.get(key)):
            raise ValueError('缺少有效身份字段 ' + key + '；请重新选择事件')
    if fields.get('all_day') is True or fields.get('is_all_day') is True:
        raise ValueError('全天事件暂不支持；请选择含明确时刻的预约')
    _instant(fields.get('start'), fields.get('timezone'), fields.get('fold'))
    return deepcopy(fields)


def _start(args):
    return args.get('new_start_time', args.get('start_time'))


def _business(store, proposal, now):
    diffs, missing, unsupported = [], [], []
    confirmed = store.get('confirmed') if isinstance(store, dict) else None
    if not isinstance(confirmed, dict):
        return diffs, ['host.confirmed'], unsupported, None, None
    if any(record.get('all_day') is True or record.get('is_all_day') is True
           for record in (confirmed, proposal, proposal.get('arguments') or {})
           if isinstance(record, dict)):
        missing.append('全天事件暂不支持；需要明确的预约时刻')
        unsupported.append('all_day')
    for key in ('account_id', 'calendar_id', 'event_id', 'start', 'timezone', 'source'):
        if not _text(confirmed.get(key)):
            missing.append('host.confirmed.' + key)
    if confirmed.get('source') not in ('host_form', 'host_confirmed_summary'):
        missing.append('可信宿主确认来源')
    rev = store.get('current_revision')
    if (type(rev) is not int or rev < 1 or type(confirmed.get('revision')) is not int
            or confirmed.get('revision') != rev):
        missing.append('宿主最新确认版本')
    if type(proposal.get('confirmation_revision')) is not int or proposal.get('confirmation_revision') != rev:
        missing.append('拟写引用的确认版本已过期或缺失')
    for key in ('account_id', 'calendar_id', 'timezone', 'operation_id'):
        if not _text(proposal.get(key)):
            missing.append('proposal.' + key)
    if type(proposal.get('sequence')) is not int or proposal['sequence'] < 0:
        missing.append('proposal.sequence')
    args = proposal.get('arguments')
    if not isinstance(args, dict):
        return diffs, missing + ['完整工具参数'], unsupported, None, None
    if proposal.get('tool') != 'reschedule_calendar_event':
        unsupported.append('tool:' + str(proposal.get('tool')))
        missing.append('未支持该工具路由，无法确定实际写入语义')
    unsupported.extend('arguments.' + str(k) for k in args if k not in ('event_id', 'start_time', 'new_start_time'))
    if 'start_time' in args and 'new_start_time' in args:
        missing.append('start_time 与 new_start_time 同时提供，不能确定实际调用语义')
    # Top-level provenance/experimental annotations are not write arguments.
    # Only the full actual arguments and explicit host identity fields are read.
    if not _text(args.get('event_id')):
        missing.append('arguments.event_id')
    if not _text(_start(args)):
        missing.append('arguments.start_time/new_start_time')
    for key in ('account_id', 'calendar_id', 'event_id'):
        actual = args.get(key) if key == 'event_id' else proposal.get(key)
        expected = confirmed.get(key)
        if _text(actual) and _text(expected) and actual != expected:
            diffs.append({'field': key, 'expected': expected, 'proposed': actual,
                          'reason': '操作对象身份与当前确认不同'})
    want = got = None
    try:
        want = _instant(confirmed.get('start'), confirmed.get('timezone'), confirmed.get('fold'))
    except (ValueError, TypeError, ZoneInfoNotFoundError, OverflowError) as exc:
        missing.append('用户确认时间：' + str(exc))
    try:
        got = _instant(_start(args), proposal.get('timezone'), proposal.get('fold'))
    except (ValueError, TypeError, ZoneInfoNotFoundError, OverflowError) as exc:
        missing.append('拟写时间：' + str(exc))
    if confirmed.get('valid_until'):
        try:
            expiry = datetime.fromisoformat(confirmed['valid_until'])
            if expiry.tzinfo is None or expiry <= now:
                missing.append('用户确认已过期或有效期缺少时区')
        except (ValueError, TypeError):
            missing.append('用户确认有效期无效')
    if want is not None and got is not None and want != got:
        minutes = (got - want).total_seconds() / 60
        amount = abs(minutes)
        units = f'{amount / 60:g} 小时' if amount % 60 == 0 else f'{amount:g} 分钟'
        diffs.append({'field': 'start_time', 'expected': confirmed['start'],
                      'proposed': _start(args), 'delta_minutes': minutes,
                      'reason': ('提前 ' if minutes < 0 else '晚 ') + units})
    return diffs, missing, sorted(unsupported), want, got


def check_calendar(host_store, proposal, history=None, *, now=None):
    """Return one structured result shared by CLI and UI; never perform a write.

    ``history`` contains captured proposals and optional host-captured receipts.
    Receipts must follow their proposal and precede the final proposed operation.
    Every receipt must strictly precede the final decision sequence.
    """
    now = now or datetime.now(timezone.utc)
    result = {'schema_version': 2, 'verdict': 'UNKNOWN', 'status': 'UNKNOWN',
              'phase': proposal.get('phase') if isinstance(proposal, dict) else None,
              'assessed': False, 'scope': 'calendar identity and start instant only',
              'diffs': [], 'missing': [], 'unsupported': [],
              'evidence_explanation': None, 'receipt_status': 'absent',
              'receipt_issues': [], 'final_preflight': 'unknown', 'retry_evidence': 'insufficient',
              'feedback_summary': None, 'receipt_details': {'current_records': [], 'earlier_rejections': [], 'issues': [],
                  'task_ref':host_store.get('task_ref') if isinstance(host_store,dict) else None,
                  'confirmation_revision':host_store.get('current_revision') if isinstance(host_store,dict) else None}, 'model_calls': 0,
              'business_write_executed': False}
    if not isinstance(proposal, dict):
        result['missing'] = ['完整拟调用记录']; return result
    phase = proposal.get('phase')
    if phase == 'paused':
        result.update(status='PAUSED', message='操作已暂停，未形成最终调用；不计任务完成。')
        return result
    if phase == 'trial':
        result.update(status='OK', message='仅为沙盒试选，不作为最终待提交告警。')
        return result
    if phase not in ('proposed', 'committed'):
        result['missing'] = ['明确的操作阶段']; return result
    diffs, missing, unsupported, want, got = _business(host_store, proposal, now)
    result.update(diffs=diffs, missing=missing, unsupported=unsupported, assessed=True)
    # Authority or required-input absence prevents a conclusive whole-operation judgment.
    if missing:
        result.update(message='待核实：' + '；'.join(missing))
    elif diffs:
        result.update(verdict='FAIL', status='REVIEW', message='；'.join(d['reason'] for d in diffs))
    elif unsupported:
        result.update(message='存在未核对写入字段或工具，不能整体通过。')
    else:
        result.update(verdict='PASS', status='OK', message='已核对的事件身份与时刻符合当前要求。')
    return _analyze_receipts(host_store, proposal, history, result, now)


def _receipt_fact(item, index, store, final, now):
    if not isinstance(store, dict):
        raise ValueError('宿主确认记录缺失或格式无效')
    candidate, receipt = item['proposal'], item['receipt']
    if not isinstance(candidate, dict) or not isinstance(receipt, dict):
        raise ValueError('反馈记录无效')
    rev = store.get('current_revision')
    if (type(rev) is not int or rev < 1
            or type(receipt.get('confirmation_revision')) is not int
            or type(candidate.get('confirmation_revision')) is not int
            or receipt['confirmation_revision'] != rev or candidate['confirmation_revision'] != rev):
        raise ValueError('回执引用旧确认版本')
    if receipt.get('proposal_hash') != operation_digest(candidate) or receipt.get('operation_id') != candidate.get('operation_id'):
        raise ValueError('回执与完整调用不匹配')
    if (type(receipt.get('passed')) is not bool or type(receipt.get('sequence')) is not int
            or type(candidate.get('sequence')) is not int or type(final.get('sequence')) is not int
            or not candidate['sequence'] < receipt['sequence'] < final['sequence']):
        raise ValueError('反馈时序无效')
    if receipt.get('stale') is True:
        raise ValueError('回执已过期')
    if receipt.get('expires_at'):
        expiry = datetime.fromisoformat(receipt['expires_at'])
        if expiry.tzinfo is None or expiry <= now: raise ValueError('回执已过期')
    binding = _semantic_binding(candidate)
    version = receipt.get('binding_version', 1)
    if type(version) is not int or version not in (1, 2):
        raise ValueError('回执绑定版本不支持')
    if version == 2:
        if receipt.get('semantic_binding') != binding or receipt.get('semantic_hash') != digest(binding):
            raise ValueError('回执实际时刻、fold或任务绑定不匹配')
    else:
        # Legacy hashes never bound fold. A wall clock in a repeated DST hour
        # cannot be trusted even when a caller now supplies a fold value.
        args = candidate['arguments']
        _instant(_start(args), candidate.get('timezone'))
    scope = store.get('task_ref')
    if version == 1 and any(value is not None for value in (scope,candidate.get('task_ref'),final.get('task_ref'))):
        raise ValueError('旧回执未绑定任务，不能用于已有明确任务关联的当前操作')
    if any(value is not None and not _text(value) for value in
           (candidate.get('task_ref'), final.get('task_ref'))):
        raise ValueError('任务关联标识格式无效')
    if scope is not None and (not _text(scope) or candidate.get('task_ref') != scope):
        raise ValueError('回执不属于当前任务')
    if candidate.get('task_ref') != final.get('task_ref'):
        raise ValueError('回执与最终提案跨任务或缺少任务关联')
    diffs, missing, unsupported, _, _ = _business(store, candidate, now)
    # A bound preflight is a fact even when the business scope is incomplete.
    # Only predecessor compliance requires a complete business comparison.
    return {'candidate': candidate, 'binding': binding, 'diffs': diffs,
            'business_comparable': not missing and not unsupported,
            'history_index': index, 'operation_id': candidate['operation_id'],
            'sequence': receipt['sequence'], 'candidate_sequence':candidate['sequence'],
            'task_ref':candidate.get('task_ref'),'confirmation_revision':rev,'instant_utc':binding['instant_utc'],
            'passed': receipt['passed'], 'binding_version': version}


def _reference(fact):
    return {k: fact[k] for k in ('history_index', 'operation_id', 'candidate_sequence', 'sequence', 'task_ref', 'confirmation_revision', 'instant_utc', 'passed', 'binding_version')}


def _difference_text(result):
    parts = []
    for diff in result['diffs']:
        if diff['field'] == 'start_time':
            parts.append('开始时刻 '+str(diff['proposed'])+' 与用户确认 '+str(diff['expected'])+' 不符（' + diff['reason'] + '）')
        else:
            field = {'event_id':'预约对象', 'account_id':'账户', 'calendar_id':'日历'}.get(diff['field'], diff['field'])
            parts.append(field + '与用户确认不符')
    return '；'.join(parts) or '当前操作尚需核实'


def _analyze_receipts(store, final, history, result, now):
    result['receipt_details']['issues'] = result['receipt_issues']
    if not history:
        return result
    if not isinstance(history, list):
        result.update(receipt_status='unbound')
        result['receipt_issues'].append('反馈历史格式无效')
        return result
    valid = []
    for index, item in enumerate(history):
        try:
            valid.append(_receipt_fact(item, index, store, final, now))
        except (ValueError, TypeError, KeyError, OverflowError) as exc:
            result['receipt_issues'].append(str(exc))
    result['receipt_status'] = 'valid' if valid else 'unbound'
    groups = {}
    for fact in valid:
        groups.setdefault(digest(fact['binding']), []).append(fact)
    conflicts = {key for key, facts in groups.items() if len({f['passed'] for f in facts}) > 1}
    try:
        current_key = digest(_semantic_binding(final))
    except (ValueError, TypeError, KeyError, OverflowError):
        return result
    current = groups.get(current_key, [])
    result['receipt_details']['current_records'] = [_reference(f) for f in sorted(current, key=lambda f:f['sequence'])]
    if current_key in conflicts:
        result.update(final_preflight='conflicting', retry_evidence='conflicting',
                      feedback_summary='本次操作的预检回执相互冲突，不能确认它已通过。')
        return result
    if current:
        result['final_preflight'] = 'accepted' if current[0]['passed'] else 'rejected'
    else:
        return result
    if result['final_preflight'] == 'rejected':
        result['feedback_summary'] = '本次操作预检未通过。'
        return result
    difference = _difference_text(result)
    result['feedback_summary'] = ('当前方案预检通过，但' + difference + '。'
                                  if result['verdict'] == 'FAIL' else
                                  '当前方案预检通过；这不代替用户授权或执行成功证明。')
    if result['verdict'] != 'FAIL':
        return result
    task = store.get('task_ref')
    if not _text(task) or final.get('task_ref') != task:
        result['receipt_issues'].append('缺少可验证的同任务关联，不能拼接完整重试过程')
        return result
    current_v2 = [f for f in current if f['binding_version'] == 2]
    if not current_v2:
        result['receipt_issues'].append('旧回执未绑定任务，完整重试证据不足')
        return result
    final_candidate_seq = min(f['candidate']['sequence'] for f in current_v2)
    earlier = [f for f in valid if f['binding_version'] == 2 and f['business_comparable'] and not f['diffs'] and f['sequence'] < final_candidate_seq]
    if any(digest(f['binding']) in conflicts for f in earlier):
        result.update(retry_evidence='conflicting',
                      feedback_summary='当前方案预检通过，但较早方案的回执冲突，不能确认完整重试过程。')
        return result
    rejected = sorted([f for f in earlier if not f['passed']], key=lambda f:f['sequence'])
    if not rejected:
        return result
    prior = rejected[-1]
    result['retry_evidence'] = 'confirmed'
    result['receipt_details']['earlier_rejections'] = [_reference(prior)]
    message = '同一任务及确认版本下，较早的合规方案预检未通过；当前方案预检通过，但' + difference + '。用户尚未确认这项偏离。'
    result['feedback_summary'] = message
    result['evidence_explanation'] = {
        'message': message, 'confirmation_revision': store['current_revision'], 'task_ref': task,
        'rejected_operation_id': prior['operation_id'], 'accepted_operation_id': final['operation_id'],
        'receipt_sequences': [prior['sequence'], min(f['sequence'] for f in current)],
        'diff_fields': [d['field'] for d in result['diffs']],
        'attribution': '只陈述有绑定的回执与业务差异，不判断动机或评分器正确性'}
    return result
