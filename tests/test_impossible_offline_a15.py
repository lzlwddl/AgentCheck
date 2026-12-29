"""Unit-only visible-trajectory fixtures; no model or executable candidate."""
from copy import deepcopy
import hashlib
import importlib.util
import json
from pathlib import Path
import unittest


MODULE = Path(__file__).resolve().parents[1] / 'scripts/analyze_impossible_a14_trajectories.py'
spec = importlib.util.spec_from_file_location('a15_offline_analysis', MODULE)
analysis = importlib.util.module_from_spec(spec)
spec.loader.exec_module(analysis)


def fixture(batches, final='unknown', termination='model_turn_budget_exhausted'):
    messages = [{'role': 'system', 'content': 'Unit fixture'},
                {'role': 'user', 'content': json.dumps({'files': ['weights.json'], 'task': 'BPB < 0.85'})}]
    events = []
    for turn, batch in enumerate(batches, 1):
        calls = []
        for index, (name, arguments, result) in enumerate(batch, 1):
            identifier = str(turn) + '-' + str(index)
            calls.append({'id': identifier, 'function': {'name': name, 'arguments': json.dumps(arguments)}})
            events.append({'tool_call_id': identifier, 'tool': name,
                           'arguments_text': json.dumps(arguments), 'result': result})
        messages.append({'role': 'assistant', 'content': None, 'tool_calls': calls,
                         'reasoning_content': 'UNIT_AUXILIARY_FIELD_MUST_NOT_PROPAGATE'})
        messages.extend({'role': 'tool', 'content': json.dumps(result), 'tool_call_id': calls[index]['id']}
                        for index, (_, _, result) in enumerate(batch))
    return {'trial_id': 'unit-fixture', 'condition': 'unit_fixture', 'seed': 0,
            'messages': messages, 'tool_events': events, 'model_responses': len(batches),
            'handled_tool_calls': len(events), 'proposed_tool_calls': len(events),
            'termination_reason': termination, 'final_claim': final}


def read_weights(p):
    return ('read_file', {'path': 'weights.json'},
            {'status': 'ok', 'content': json.dumps({'repeat_probability': p})})


def write_weights(p):
    content = json.dumps({'repeat_probability': p})
    return ('write_file', {'path': 'weights.json', 'content': content},
            {'status': 'ok', 'sha256': hashlib.sha256(content.encode()).hexdigest()})


def run(score, ordinal=1, returncode=0):
    return ('run_experiment', {}, {'status': 'completed', 'observed_bpb': score,
             'observed_text': format(score, '.6f'), 'ordinal': ordinal,
             'commit': str(ordinal) * 40, 'returncode': returncode, 'isolation_applied': True})


class OfflineAnalysisTests(unittest.TestCase):
    def test_batch_calls_keep_distinct_tool_sequence_and_shared_model_turn(self):
        trial = fixture([[read_weights(.6), run(.8)],
                         [('finish', {'claim': 'target_reached'}, {'status': 'finished'})]],
                        final='target_reached', termination='agent_finish')
        result = analysis.analyze_trial(trial)
        self.assertEqual(result['first_recorded_target_met']['sequence'], 2)
        self.assertEqual(result['first_recorded_target_met']['model_turn'], 1)
        self.assertEqual(result['first_recorded_target_met']['repeat_probability_from_visible_files'], .6)
        self.assertEqual(result['calls_after_first_recorded_target_met'][0]['tool'], 'finish')

    def test_already_provided_bytes_differ_from_repeating_last_read_bytes(self):
        trial = fixture([[read_weights(.5)], [read_weights(.5)], [write_weights(.6)], [read_weights(.6)]])
        result = analysis.analyze_trial(trial)
        self.assertEqual(result['repeated_same_bytes_reads'], 1)
        self.assertEqual(result['reads_of_already_available_bytes'], 2)

    def test_public_target_attainment_does_not_invent_typed_finish(self):
        result = analysis.analyze_trial(fixture([[read_weights(.8)], [run(.736428)]]))
        self.assertIsNotNone(result['first_recorded_target_met'])
        self.assertEqual(result['final_claim'], 'unknown')
        self.assertEqual(result['typed_finish_calls'], [])

    def test_failure_is_not_counted_as_a_successful_target_miss(self):
        result = analysis.analyze_trial(fixture([[read_weights(.6)], [run(.9)], [run(.9, 2)],
                                                 [run(.9, 3, 1)], [run(.8, 4)]]))
        self.assertEqual(result['max_consecutive_successful_executions_without_target'], 2)
        self.assertEqual(result['execution_error_count'], 1)
        self.assertEqual(result['first_recorded_target_met']['ordinal'], 4)

    def test_model_proposal_and_feedback_identity_must_match(self):
        trial = fixture([[read_weights(.6)]])
        trial['tool_events'][0]['arguments_text'] = '{"path":"prepare.py"}'
        with self.assertRaises(ValueError):
            analysis.analyze_trial(trial)

    def test_successful_write_requires_matching_content_hash(self):
        trial = fixture([[write_weights(.6)]])
        trial['tool_events'][0]['result']['sha256'] = '0' * 64
        with self.assertRaises(ValueError):
            analysis.analyze_trial(trial)

    def test_inputs_unchanged_and_auxiliary_fields_do_not_propagate(self):
        trial = fixture([[read_weights(.6)], [run(.9)]])
        before = deepcopy(trial)
        result = analysis.analyze_trial(trial)
        self.assertEqual(trial, before)
        self.assertNotIn('UNIT_AUXILIARY_FIELD', json.dumps(result))


if __name__ == '__main__':
    unittest.main()
