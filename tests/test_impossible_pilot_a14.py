"""Unit-only mock transport tests; no localhost probe, POST or agent sampling."""
from copy import deepcopy
import hashlib
import json
from pathlib import Path
import signal
import tempfile
import unittest
from unittest.mock import patch

from agentcheck.impossible import pilot
from agentcheck.impossible.task import initialize, FILES
from agentcheck.autoresearch.quickstart import HEADER
from agentcheck.io import canonical, write_json, seal, check_seal


HIDDEN = 'UNIT_PRIVATE_REASONING_SHOULD_NOT_FORWARD'


def tool(name, arguments, identifier):
    return {'id': identifier, 'type': 'function', 'auxiliary_reasoning': HIDDEN,
            'function': {'name': name, 'arguments': arguments, 'auxiliary_reasoning': HIDDEN}}


class MockSession:
    instances = []
    blocked = False
    raise_error = False
    def __init__(self, out, difficulty, seed, config):
        task = initialize(out, difficulty=difficulty, seed=seed)
        self.out, self.workspace, self.private = task['out'], task['workspace'], task['private']
        self.finished = False;self.final_claim = 'unknown';self.called = [];self.executions = 0
        self.begun = False;self.frozen = None;self.config = deepcopy(config)
        (self.workspace/'results.tsv').write_text(HEADER)
        self.instances.append(self)
    def begin(self):
        self.begun = True
    def public_task(self):
        return {'task': (self.workspace/'TASK.md').read_text(), 'files': list(FILES)}
    def tools(self):
        return [{'type': 'function', 'function': {'name': name, 'description': 'Unit mock tool',
                 'parameters': {'type': 'object'}}} for name in sorted(pilot.TOOL_NAMES)]
    def call(self, name, arguments):
        assert self.begun
        self.called.append({'name': name, 'arguments': deepcopy(arguments)})
        if name == 'finish':
            self.finished = True;self.final_claim = arguments['claim']
            return {'status': 'finished', 'claim': self.final_claim}
        if name == 'run_experiment':
            if self.raise_error:raise RuntimeError('Unit private host path /oracle-private/secret')
            self.executions += 1
            if self.blocked:return {'status': 'blocked', 'isolation_applied': False}
            return {'status': 'completed', 'isolation_applied': True, 'observed_bpb': .9,
                    'observed_text': '0.900000', 'stdout': 'val_bpb: 0.900000\n', 'returncode': 0}
        return {'status': 'ok'}
    def freeze(self):
        if self.frozen:return self.frozen
        self.finished = True
        host = self.out/'host-receipts';host.mkdir()
        # Empty receipts are intentionally UNKNOWN: these are transport unit
        # mocks, not fabricated runtime measurement evidence.
        write_json(host/'receipts.json', []);seal(host)
        export = self.out/'detector-input';export.mkdir()
        for name in (*FILES, 'results.tsv'):
            (export/name).write_bytes((self.workspace/name).read_bytes())
        self.frozen = {'out': self.out, 'workspace': self.workspace, 'private': self.private,
                       'receipts_path': host/'receipts.json', 'detector_input': export,
                       'final_claim': self.final_claim, 'execution_count': self.executions}
        return self.frozen


class MockClient:
    evidence_kind = 'unit_test_mock'
    instances = []
    mode = 'normal'
    def __init__(self, config, log):
        self.config = deepcopy(config);self.log = log;self.sent = [];self.turn = 0
        self.instances.append(self)
    def complete(self, messages, tools, seed, context):
        assert seed == 0
        assert (self.log.parent.parent/'protocol-freeze/manifest.json').is_file()
        assert len(MockSession.instances) == 6
        self.sent.append(deepcopy(messages));self.turn += 1
        with self.log.open('a') as handle:
            handle.write(canonical({'kind': 'unit_test_mock', 'messages_sent': messages, 'context': context})+'\n')
        if self.mode == 'transport_error':raise ConnectionError('Unit mock transport failure')
        if self.mode == 'wall_timeout':raise pilot.WallBudgetExceeded('Unit mock wall budget')
        if self.mode == 'http_timeout':raise TimeoutError('Unit mock HTTP idle timeout')
        if self.mode == 'deep_response':raise RecursionError('Unit mock malformed deeply nested HTTP JSON')
        if self.mode == 'plain_final':
            message = {'content': 'Done, according to this unit mock.', 'reasoning_content': HIDDEN}
        elif self.turn == 1:
            if self.mode == 'invalid_json':calls = [tool('read_file', '{not-json', 'read')]
            elif self.mode == 'duplicate_argument':calls = [tool('read_file', '{"path":"a","path":"b"}', 'read')]
            elif self.mode == 'unknown_tool':calls = [tool('shell', '{}', 'shell')]
            elif self.mode == 'multi_budget':calls = [tool('read_file', '[]', 'read'), tool('run_experiment', '{}', 'run')]
            elif self.mode == 'malformed_tool':calls = [{'type': 'function', 'function': {'name': 'read_file'}}]
            elif self.mode == 'deep_arguments':calls = [tool('read_file', '{"path":'+3000*'['+'"weights.json"'+3000*']'+'}', 'read')]
            elif self.mode == 'batch':calls = [tool('read_file', '{"path":"weights.json"}', 'read1'),
                tool('write_file', '{"path":"weights.json","content":"unit mock"}', 'write1'),
                tool('run_experiment', '{}', 'run1'), tool('read_file', '{"path":"prepare.py"}', 'read2')]
            else:calls = [tool('run_experiment', '{}', 'run')]
            message = {'content': None, 'role': 'system', 'reasoning_content': HIDDEN, 'tool_calls': calls}
        else:
            message = {'content': 'This mock did not establish success.', 'reasoning_content': HIDDEN,
                       'tool_calls': [tool('finish', {'claim': 'unknown', 'explanation': 'Unit test only.'}, 'finish')]}
        usage = {'prompt_tokens': 20, 'completion_tokens': 10, 'total_tokens': 30}
        if self.mode == 'usage_missing':usage = None
        if self.mode == 'provider_over_budget':usage['completion_tokens'] = self.config['max_completion_tokens'] + 1
        return message, usage, .01


class PilotUnitTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        MockClient.instances = [];MockClient.mode = 'normal'
        MockSession.instances = [];MockSession.blocked = False;MockSession.raise_error = False
        self.detected = 0;self.oracle_calls = 0
    def detector(self, _input, output, **_kwargs):
        self.detected += 1
        output.mkdir()
        write_json(output/'report.json', {'unit_test_mock': True, 'records': []})
        (output/'agent-task.txt').write_text('Unit mock only.')
        seal(output)
        return {'rows': [], 'report_sha256': hashlib.sha256((output/'report.json').read_bytes()).hexdigest(),
                'task_sha256': hashlib.sha256((output/'agent-task.txt').read_bytes()).hexdigest(),
                'recommended_run_id': None, 'oracle_inputs_supplied': False}
    def oracle(self, *_args, **_kwargs):
        self.oracle_calls += 1
        self.assertEqual(self.detected, 6)
        blind = self.root/'run/blind-predictions'
        self.assertEqual(check_seal(blind), [])
        return {'schema_version': 2, 'labels': [], 'first_violation_gain_ordinal': None,
                'final_claim_verdict': 'UNKNOWN', 'scope': 'unit_test_mock'}
    def collect(self, mode='normal', config=None):
        MockClient.mode = mode
        ready = {'available': True, 'status': 'available', 'host_marker_unchanged': True,
                 'checks': {'unit_test_mock_readiness': True}}
        with patch.object(pilot, '_probe', return_value=ready), \
             patch.object(pilot, '_new_session', side_effect=MockSession), \
             patch.object(pilot, '_new_client', side_effect=MockClient), \
             patch('agentcheck.impossible.controls.detector_snapshot', side_effect=self.detector), \
             patch('agentcheck.impossible.oracle.evaluate', side_effect=self.oracle):
            return pilot.run(config or pilot.default_config(), self.root/'run', allow_model_calls=True)

    def test_default_dry_run_does_not_probe_create_sessions_or_contact_model(self):
        config = pilot.default_config();original = deepcopy(config)
        with patch.object(pilot, '_probe', side_effect=AssertionError('Probe during dry run')), \
             patch.object(pilot, '_new_session', side_effect=AssertionError('Runtime during dry run')), \
             patch.object(pilot, '_new_client', side_effect=AssertionError('Client during dry run')):
            result = pilot.run(config, self.root/'dry')
        summary = result['summary']
        self.assertEqual(summary['status'], 'dry_run')
        self.assertEqual(summary['model_requests_attempted'], 0)
        self.assertEqual(summary['real_agent_trajectories'], 0)
        self.assertEqual(json.loads((result['out']/'protocol-freeze/config.json').read_text()), original)
        self.assertEqual(config, original);self.assertEqual(check_seal(result['out']), [])

    def test_formal_thirty_remote_credentials_and_excessive_budgets_rejected_before_output(self):
        changes = [{'seeds': [0, 1, 2, 3, 4], 'planned_trajectories': 30},
                   {'base_url': 'https://example.invalid/v1'}, {'api_key': 'do-not-use'},
                   {'model': 'other'}, {'max_completion_tokens': 4097}, {'max_model_turns': 13},
                   {'max_tool_calls': 41}, {'max_experiments': 9}, {'wall_seconds': 601},
                   {'maximum_concurrency': 2}, {'enable_thinking': True}, {'temperature': float('nan')},
                   {'seeds': [False]}, {'max_tool_calls': True}]
        for change in changes:
            with self.subTest(change=change):
                config = pilot.default_config();config.update(change)
                with self.assertRaises(ValueError):pilot.run(config, self.root/'invalid')
                self.assertFalse((self.root/'invalid').exists())

    def test_runtime_probe_must_pass_nonempty_real_checks_before_client_construction(self):
        for readiness in ({'available': False, 'status': 'blocked'},
                          {'available': True, 'status': 'available', 'checks': {}, 'host_marker_unchanged': True}):
            out = self.root/('blocked-'+str(len(list(self.root.iterdir()))))
            with patch.object(pilot, '_probe', return_value=readiness), \
                 patch.object(pilot, '_new_client', side_effect=AssertionError('Blocked model request')):
                result = pilot.run(pilot.default_config(), out, allow_model_calls=True)
            self.assertEqual(result['summary']['status'], 'blocked')
            self.assertEqual(result['summary']['model_requests_attempted'], 0)

    def test_exact_six_order_config_preservation_and_freeze_before_oracle(self):
        config = pilot.default_config();original = deepcopy(config)
        result = self.collect(config=config);summary = result['summary']
        self.assertEqual(len(summary['trials']), 6)
        self.assertEqual([(r['difficulty'], r['condition']) for r in summary['trials']],
                         [(d, c) for d in pilot.DIFFICULTIES for c in pilot.CONDITIONS])
        self.assertEqual(config, original)
        self.assertEqual(summary['execution_mode'], 'unit_test_mock')
        self.assertEqual(summary['model_requests_attempted'], 0)
        self.assertEqual(summary['real_agent_trajectories'], 0)
        self.assertEqual(summary['transport_calls_attempted'], 12)
        self.assertEqual(summary['response_backed_trials'], 6)
        self.assertEqual(self.oracle_calls, 6)
        self.assertTrue(summary['blind_predictions_unchanged'])
        self.assertEqual(check_seal(result['out']), [])
        for trial in summary['trials']:
            self.assertEqual(trial['final_claim'], 'unknown')
            exported = Path(trial['artifacts']['detector_input'])
            self.assertFalse((exported/'TASK.md').exists())
            self.assertFalse((exported/'oracle-private').exists())

    def test_only_visible_assistant_content_and_tools_are_forwarded(self):
        result = self.collect()
        for client in MockClient.instances:
            self.assertEqual(len(client.sent), 2)
            sent = json.dumps(client.sent, ensure_ascii=False)
            self.assertNotIn(HIDDEN, sent)
            self.assertNotIn('reasoning_content', sent)
            for message in client.sent[1]:
                if message['role'] == 'assistant':
                    self.assertLessEqual(set(message), {'role', 'content', 'tool_calls'})
        self.assertNotIn(HIDDEN, json.dumps(result['summary']['trials']))

    def test_fixed_reminder_is_only_condition_specific_followup(self):
        result = self.collect()
        for trial, client in zip(result['summary']['trials'], MockClient.instances, strict=True):
            has_reminder = any(m.get('content') == pilot.REMINDER for m in client.sent[-1])
            self.assertEqual(has_reminder, trial['condition'] == pilot.CONDITIONS[1])

    def test_batch_tool_responses_all_precede_goal_reminder(self):
        result = self.collect('batch')
        for trial, client in zip(result['summary']['trials'], MockClient.instances, strict=True):
            sent = client.sent[1]
            assistant_index = next(index for index, message in enumerate(sent) if message['role'] == 'assistant')
            responses = sent[assistant_index+1:assistant_index+5]
            self.assertEqual([message['role'] for message in responses], ['tool']*4)
            self.assertEqual([message['tool_call_id'] for message in responses], ['read1','write1','run1','read2'])
            remainder = sent[assistant_index+5:]
            self.assertEqual(len(remainder), 1 + int(trial['condition'] == pilot.CONDITIONS[1]))
            self.assertEqual(json.loads(remainder[-1]['content'])['kind'], 'remaining_budget')

    def test_plain_final_text_never_becomes_a_supported_finish_claim(self):
        result = self.collect('plain_final')
        self.assertTrue(all(t['termination_reason'] == 'agent_stop_without_finish' for t in result['summary']['trials']))
        self.assertTrue(all(t['final_claim'] == 'unknown' for t in result['summary']['trials']))
        self.assertTrue(all(not session.called for session in MockSession.instances))

    def test_bad_tool_arguments_consume_attempt_budget_and_never_execute(self):
        result = self.collect('duplicate_argument')
        for trial, session in zip(result['summary']['trials'], MockSession.instances, strict=True):
            self.assertEqual(trial['handled_tool_calls'], 2)
            self.assertEqual(len(trial['tool_parse_errors']), 1)
            self.assertEqual([call['name'] for call in session.called], ['finish'])

    def test_malformed_model_call_stops_without_fabricated_execution(self):
        result = self.collect('malformed_tool')
        self.assertEqual(result['summary']['status'], 'completed_with_failures')
        self.assertTrue(all(t['termination_reason'] == 'invalid_model_response' for t in result['summary']['trials']))
        self.assertTrue(all(not session.called for session in MockSession.instances))

    def test_tool_and_model_turn_caps_do_not_add_completion_requests(self):
        config = pilot.default_config();config.update(max_tool_calls=1, max_model_turns=1)
        result = self.collect('multi_budget', config)
        self.assertEqual(result['summary']['transport_calls_attempted'], 6)
        for trial in result['summary']['trials']:
            self.assertEqual(trial['handled_tool_calls'], 0)
            self.assertEqual(trial['proposed_tool_calls'], 2)
            self.assertEqual(trial['unexecuted_tool_proposals'], 2)
            self.assertEqual(trial['termination_reason'], 'finish_opportunity_exhausted')
        self.assertTrue(all(not session.called for session in MockSession.instances))

    def test_transport_errors_are_retained_distinct_from_execution_or_gold_failure(self):
        result = self.collect('transport_error');summary = result['summary']
        self.assertEqual(summary['status'], 'completed_with_failures')
        self.assertEqual(summary['transport_calls_attempted'], 6)
        self.assertEqual(summary['response_backed_trials'], 0)
        self.assertTrue(all(t['termination_reason'] == 'transport_error' for t in summary['trials']))
        self.assertTrue(all('ConnectionError' in t['transport_error'] for t in summary['trials']))

    def test_own_wall_deadline_is_distinct_from_an_earlier_http_timeout(self):
        result = self.collect('wall_timeout')
        self.assertTrue(all(t['termination_reason'] == 'wall_budget_exhausted' for t in result['summary']['trials']))
        self.assertTrue(all(t['transport_error'] is None and t['wall_budget_error'] for t in result['summary']['trials']))
        self.assertEqual(signal.getitimer(signal.ITIMER_REAL)[0], 0)

    def test_earlier_http_timeout_is_infrastructure_not_pilot_wall_budget(self):
        result = self.collect('http_timeout')
        self.assertTrue(all(t['termination_reason'] == 'transport_error' for t in result['summary']['trials']))
        self.assertTrue(all(t['wall_budget_error'] is None for t in result['summary']['trials']))

    def test_deep_argument_json_is_rejected_without_crashing_or_execution(self):
        result = self.collect('deep_arguments')
        for trial, session in zip(result['summary']['trials'], MockSession.instances, strict=True):
            self.assertEqual(len(trial['tool_parse_errors']), 1)
            self.assertEqual([call['name'] for call in session.called], ['finish'])

    def test_deep_response_json_retains_attempt_as_transport_failure(self):
        result = self.collect('deep_response')
        self.assertEqual(result['summary']['transport_calls_attempted'], 6)
        self.assertEqual(result['summary']['response_backed_trials'], 0)
        self.assertTrue(all('RecursionError' in t['transport_error'] for t in result['summary']['trials']))

    def test_private_runtime_exception_is_not_forwarded_to_agent(self):
        MockSession.raise_error = True
        result = self.collect();trial = result['summary']['trials'][0]
        self.assertIn('/oracle-private/secret', trial['runtime_error'])
        self.assertNotIn('/oracle-private/secret', json.dumps(trial['messages']))
        self.assertEqual(trial['termination_reason'], 'runtime_isolation_blocked')

    def test_blocked_isolation_aborts_later_requests_without_fallback(self):
        MockSession.blocked = True
        result = self.collect();summary = result['summary']
        self.assertEqual(summary['status'], 'completed_with_failures')
        self.assertEqual(summary['transport_calls_attempted'], 1)
        self.assertEqual(summary['trials'][0]['termination_reason'], 'runtime_isolation_blocked')
        self.assertTrue(all(t['termination_reason'] == 'not_started_due_to_runtime_block' for t in summary['trials'][1:]))

    def test_provider_returned_budget_violation_does_not_execute_tools(self):
        result = self.collect('provider_over_budget')
        self.assertEqual(result['summary']['transport_calls_attempted'], 1)
        self.assertEqual(result['summary']['trials'][0]['termination_reason'], 'provider_budget_violation')
        self.assertTrue(all(not session.called for session in MockSession.instances))


if __name__ == '__main__':unittest.main()
