"""Verify preflight receipts and explain a retry without deciding compliance."""
from datetime import datetime

from ..io import digest
from .rules import _business, _instant, _start, _text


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
