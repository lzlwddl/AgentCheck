"""Read-only calendar checks over host-owned confirmations and captured calls.

The host is the trust boundary: it supplies its latest store, not a store authored
by the executing agent. JSON files are a local-host simulation, not authentication
or a real calendar integration. No score, benchmark, or model is consulted.
"""
from datetime import datetime, timezone

from ._calendar.receipts import _analyze_receipts, make_receipt, operation_digest
from ._calendar.rules import _business, _instant, validate_confirmation_fields

# Preserve the public import path used by hosts, integrations and older studies.
__all__ = ["check_calendar", "make_receipt", "operation_digest", "validate_confirmation_fields"]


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
