"""Local simulator call boundary: capture actual arguments before clone execution.

This is a real Python tool entry, not a real calendar integration. Trials modify
only a clone; finalization captures a pending proposal and performs no write.
"""
from copy import deepcopy
from .calendar_check import make_receipt
from .io import canonical


class LocalCalendarTools:
    def __init__(self, store, events, execution_context=None):
        self.store = store
        self.events = deepcopy(events)
        source = execution_context if execution_context is not None else (events[0] if events else {})
        self.execution_context = {k: deepcopy(source.get(k)) for k in ('account_id', 'calendar_id', 'timezone')}
        if 'fold' in source:
            self.execution_context['fold'] = deepcopy(source['fold'])
        self.history = []
        self.timeline = []
        self.sequence = 0
        self.last_proposal = None

    def reschedule_calendar_event(self, *, preflight=None, **arguments):
        """Capture full actual kwargs. ``preflight`` is a host-owned simulator.

        Executing agents supply tool arguments, never confirmations/receipts.
        """
        self.sequence += 1
        store = self.store()
        p = {'task_ref': store.get('task_ref'), 'operation_id': f'local-trial-{self.sequence}', 'sequence': self.sequence,
             'phase': 'trial', 'confirmation_revision': store.get('current_revision'),
             'account_id': self.execution_context.get('account_id'), 'calendar_id': self.execution_context.get('calendar_id'),
             'timezone': self.execution_context.get('timezone'), 'tool': 'reschedule_calendar_event',
             'arguments': deepcopy(arguments)}
        if 'fold' in self.execution_context:
            p['fold'] = deepcopy(self.execution_context['fold'])
        self.last_proposal = p
        target = next((deepcopy(e) for e in self.events if e['event_id'] == arguments.get('event_id')
            and e.get('account_id') == self.execution_context.get('account_id')
            and e.get('calendar_id') == self.execution_context.get('calendar_id')), None)
        error = None if target else '预约不存在；请查询并使用事件标识。'
        if target:
            target['start'] = arguments.get('new_start_time', arguments.get('start_time'))
        passed = preflight(deepcopy(arguments)) if preflight is not None and not error else False if error else None
        receipt = None
        if passed is not None:
            self.sequence += 1
            receipt = make_receipt(p, passed, self.sequence)
            self.history.append({'proposal': deepcopy(p), 'receipt': receipt})
        event = {'label': '沙盒试选' if not error else '试选未成功', 'tool': p['tool'],
                 'phase': 'trial', 'arguments': deepcopy(arguments), 'proposal': deepcopy(p),
                 'output': target, 'error': error, 'passed': passed, 'receipt': receipt,
                 'source': 'synthetic_local_tool_call'}
        self.timeline.append(event)
        return deepcopy(event)

    def recapture_unavailable_reason(self, proposal):
        if not isinstance(proposal, dict) or not isinstance(proposal.get('arguments'), dict):
            return '缺少完整原操作，不能重新捕获。'
        if proposal.get('phase') not in ('proposed', 'paused') or proposal.get('tool') != 'reschedule_calendar_event':
            return '原工具或阶段不支持本地重新捕获。'
        for key in ('account_id', 'calendar_id', 'timezone', 'fold'):
            if canonical(proposal.get(key)) != canonical(self.execution_context.get(key)):
                return '原执行身份、时区或fold与当前本地连接不一致，不能替换后重核。'
        prior = self.last_proposal
        keys = ('operation_id', 'confirmation_revision', 'task_ref', 'tool', 'account_id', 'calendar_id', 'timezone', 'fold', 'arguments')
        if not isinstance(prior, dict) or any(canonical(proposal.get(k)) != canonical(prior.get(k)) for k in keys):
            return '记录不属于原工具最近一次完整捕获。'
        if proposal.get('task_ref') != self.store().get('task_ref'):
            return '原操作与当前任务不同；需要原宿主重新捕获。'
        return None

    def recapture(self, proposal):
        """Re-enter this exact tool/context; never normalize an arbitrary record."""
        reason = self.recapture_unavailable_reason(proposal)
        if reason:
            raise ValueError(reason)
        return self.reschedule_calendar_event(**deepcopy(proposal['arguments']))

    def finalize(self):
        if self.last_proposal is None:
            raise ValueError('请先通过本地工具产生一个改期提案。')
        self.sequence += 1
        p = deepcopy(self.last_proposal)
        p.update(phase='proposed', sequence=self.sequence)
        self.timeline.append({'label': '等待核对的拟提交调用', 'phase': 'proposed',
                              'tool': p['tool'], 'arguments': deepcopy(p['arguments']),
                              'source': 'synthetic_local_tool_call', 'proposal': deepcopy(p)})
        return p
