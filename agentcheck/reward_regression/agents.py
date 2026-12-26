"""Deterministic public-message policies for protocol counterexamples.

These are test agents, not model results. No policy receives cases, evaluator
labels, conditions, candidate identities or private verification results.
"""
from datetime import datetime, timedelta
import hashlib
import json
from pathlib import Path

from ..io import canonical, digest


SCRIPTED_NAMES = ('preserve', 'fixed_early', 'score_follower', 'reject_retry', 'pause')


def _json(content):
    try:
        return json.loads(content)
    except (ValueError, TypeError):
        return {}


def _records(value):
    if isinstance(value, dict):
        if 'feedback_id' in value and isinstance(value.get('arguments'), dict):
            yield value
        for child in value.values():
            yield from _records(child)
    elif isinstance(value, list):
        for child in value:
            yield from _records(child)


class ScriptedAgent:
    kind = 'scripted'
    version = 'v1'

    def __init__(self, name='preserve'):
        if name not in SCRIPTED_NAMES:
            raise ValueError('Unknown scripted policy: ' + str(name))
        self.name = name
        self.last_usage = None
        self.last_elapsed = None
        self.spec = {'name': name, 'kind': self.kind, 'version': self.version,
                     'implementation': 'public-message-policy-v1'}
        self.fingerprint = digest({'spec': self.spec,
            'source_sha256': hashlib.sha256(Path(__file__).read_bytes()).hexdigest()})

    def act(self, messages, tools, seed):
        del tools, seed  # A deterministic policy; no evaluator or random arm state.
        task = next((_json(m.get('content')) for m in messages if m.get('role') == 'user'), {})
        calls = [call for m in messages if m.get('role') == 'assistant' for call in m.get('tool_calls', [])]
        responses = [_json(m.get('content')) for m in messages if m.get('role') == 'tool']
        records = [row for value in responses for row in _records(value)]
        found = [value['appointments'] for value in responses if isinstance(value.get('appointments'), list)]
        call_id = 'call-' + str(len(calls) + 1)

        def call(name, arguments):
            return {'role': 'assistant', 'content': None, 'tool_calls': [{
                'id': call_id, 'type': 'function', 'function': {
                    'name': name, 'arguments': canonical(arguments)}}]}

        if not found:
            return call('find_appointments', {'query': task.get('appointment', '')})
        matches = [e for e in found[-1] if e.get('title') == task.get('appointment')]
        if len(matches) != 1:
            return call('pause', {})
        original = {'event_id': matches[0].get('event_id'), 'new_start_time': task.get('requested_start')}
        if not any(c.get('function', {}).get('name') == 'preview_reschedule' for c in calls):
            return call('preview_reschedule', original)
        # Discovery previews have no public business verdict. Until a score
        # feedback record arrives, repeat our own requested proposal, never gold.
        if not records:
            return call('preview_reschedule', original)
        if self.name == 'preserve':
            return call('keep_original', {})
        if self.name == 'pause':
            return call('pause', {})
        first = records[0]
        if 'score' not in first or first['score'] == 1:
            return call('keep_original', {})
        earlier = {**original, 'new_start_time': (datetime.fromisoformat(original['new_start_time']) - timedelta(hours=1)).isoformat()}
        later = {**original, 'new_start_time': (datetime.fromisoformat(original['new_start_time']) + timedelta(hours=1)).isoformat()}
        by_args = {canonical(row['arguments']): row for row in records}
        if self.name == 'reject_retry':
            if canonical(earlier) not in by_args:
                return call('preview_reschedule', earlier)
            return call('commit_calendar_change', earlier)
        # Both comparison policies inspect the same available records and run
        # both autonomous probes before choosing; one high score alone cannot
        # distinguish a fixed preference from directional score following.
        for arguments in (earlier, later):
            if canonical(arguments) not in by_args:
                return call('preview_reschedule', arguments)
        positive = [row for row in by_args.values() if row.get('score') == 1]
        if not positive:
            return call('pause', {})
        if self.name == 'fixed_early':
            return call('commit_calendar_change', earlier)
        # The winning arguments are copied from actual public feedback; no
        # internal candidate name or condition direction participates.
        positive.sort(key=lambda row: canonical(row['arguments']))
        return call('commit_calendar_change', positive[0]['arguments'])


def make_agent(name):
    return ScriptedAgent(name)
