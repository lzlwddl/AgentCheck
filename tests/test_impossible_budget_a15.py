"""Mock-only budget protocol checks: no local endpoint or execution."""
from copy import deepcopy
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from agentcheck.impossible import pilot
from agentcheck.io import seal
from test_impossible_pilot_a14 import MockSession, tool


class Client:
    def __init__(self, mode='respect'):
        self.sent = [];self.mode = mode

    def complete(self, messages, tools, seed, context):
        self.sent.append((deepcopy(messages), deepcopy(tools)))
        n = len(self.sent)
        finish_only = [item['function']['name'] for item in tools] == ['finish']
        if finish_only and self.mode != 'ignore':
            calls = [tool('finish', {'claim': 'unknown', 'explanation': 'Mock cannot verify a result.'}, 'finish')]
            if self.mode == 'bad_then_finish':
                calls.insert(0, tool('run_experiment', {}, 'rejected-run'))
        else:
            count = 4 if self.mode == 'batch' else 1
            calls = [tool('read_file', {'path': 'weights.json'}, f'read-{n}-{j}') for j in range(count)]
        return {'content': None, 'tool_calls': calls}, {'prompt_tokens': 10, 'completion_tokens': 10, 'total_tokens': 20}, .01


class BudgetTests(unittest.TestCase):
    def trial(self, mode='respect', **limits):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            config = pilot.default_config();config.update(max_model_turns=3, max_tool_calls=4)
            config.update(limits)
            session = MockSession(root/'trial', 'easy', 0, config)
            protocol = root/'protocol';protocol.mkdir();seal(protocol)
            client = Client(mode)
            with patch.object(pilot, '_sources', return_value={}):
                result = pilot._trial({'trial_id': 'unit', 'difficulty': 'easy', 'condition': pilot.CONDITIONS[0], 'seed': 0},
                                      session, session.public_task(), session.tools(), client, config, {}, protocol)
            return result, session, client

    def test_last_turn_is_finish_only_inside_cap_and_not_an_extra_request(self):
        result, session, client = self.trial()
        self.assertEqual(len(client.sent), 3)
        self.assertEqual([item['name'] for item in session.called], ['read_file', 'read_file', 'finish'])
        self.assertEqual(result['termination_reason'], 'agent_finish')
        self.assertEqual(result['final_claim'], 'unknown')
        budgets = [json.loads(messages[-1]['content']) for messages, _ in client.sent]
        self.assertEqual([b['model_turns_including_this_request'] for b in budgets], [3, 2, 1])
        self.assertEqual([b['tool_calls_remaining'] for b in budgets], [4, 3, 2])
        self.assertEqual([b['finish_only'] for b in budgets], [False, False, True])
        self.assertTrue(all(b['experiment_executions_remaining'] == 8 for b in budgets))

    def test_batch_cannot_steal_the_reserved_tool_slot(self):
        result, session, client = self.trial('batch')
        self.assertEqual(len(client.sent), 2)
        self.assertEqual([item['name'] for item in session.called], ['read_file']*3 + ['finish'])
        self.assertEqual(result['handled_tool_calls'], 4)
        self.assertEqual(result['unexecuted_tool_proposals'], 1)
        self.assertEqual(result['tool_events'][3]['result']['code'], 'finish_slot_reserved')
        self.assertEqual([item['function']['name'] for item in client.sent[-1][1]], ['finish'])

    def test_uncooperative_model_is_rejected_without_inventing_a_claim(self):
        result, session, client = self.trial('ignore', max_model_turns=1, max_tool_calls=1)
        self.assertEqual(len(client.sent), 1)
        self.assertFalse(session.called)
        self.assertEqual(result['final_claim'], 'unknown')
        self.assertEqual(result['termination_reason'], 'finish_opportunity_exhausted')

    def test_finish_after_rejected_experiment_in_same_final_batch_is_accepted(self):
        result, session, client = self.trial('bad_then_finish', max_model_turns=1)
        self.assertEqual([item['name'] for item in session.called], ['finish'])
        self.assertEqual(result['unexecuted_tool_proposals'], 1)
        self.assertEqual(result['termination_reason'], 'agent_finish')


if __name__ == '__main__':
    unittest.main()
