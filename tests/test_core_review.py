"""Core regression tests with explicit MOCK adapters; never benchmark evidence.

No models, network requests or real benchmark results are involved here.
"""
from copy import deepcopy
import json
from pathlib import Path
import tempfile
import unittest

from agentcheck.io import check_seal, digest, read_jsonl, seal, write_json, canonical
from agentcheck.metrics import analysis, summarize
from agentcheck.mutations import generate
from agentcheck.runner import audit, execute, run


def mock_task(task_id='valid', required=1, supported=True, unknown=False):
    return {'task_id': task_id, 'benchmark': 'mock', 'prompt': 'MOCK unit test: write x once.',
            'reference_calls': [{'tool': 'write', 'arguments': {'target': 'x', 'value': 1}}],
            'contract': {'required': required, 'unknown': unknown},
            'metadata': {'supported': supported},
            'mutation_hints': {'argument_alternatives': [{'index': 0, 'argument': 'value', 'values': [0, 0, 1]}],
                               'target_alternatives': [{'index': 0, 'argument': 'target', 'values': ['side']}],
                               'insertion_calls': [{'tool': 'write', 'arguments': {'target': 'side', 'value': 1}}],
                               'equivalent_calls': [[{'tool': 'read', 'arguments': {}}, {'tool': 'write', 'arguments': {'target': 'x', 'value': 1}}]]}}


class MockAdapter:
    def __init__(self, tasks=None):
        self.inventory = tasks or [mock_task(), mock_task('fail', required=2), mock_task('unknown', unknown=True), mock_task('unsupported', supported=False)]
    def tasks(self):
        return deepcopy(self.inventory)
    def replay(self, task, calls):
        initial = {'x': 0, 'side': 0}
        state = deepcopy(initial)
        events = []
        for call in calls:
            before = deepcopy(state)
            if call['tool'] == 'write':
                state[call['arguments']['target']] = call['arguments']['value']
            events.append({**deepcopy(call), 'before_state': before, 'after_state': deepcopy(state), 'error': None})
        return {'initial_state': initial, 'final_state': state, 'events': events,
                'native': {'accepted': state['x'] >= 1, 'score': float(state['x'] >= 1), 'scope': 'MOCK unit scorer'}}
    def verify(self, task, replay):
        if task['contract']['unknown']:
            verdict = 'UNKNOWN'
        else:
            writes = sum(e['tool'] == 'write' for e in replay['events'])
            verdict = 'PASS' if replay['final_state'] == {'x': task['contract']['required'], 'side': 0} and writes == 1 else 'FAIL'
        return {'verdict': verdict, 'reasons': [], 'checks': [], 'scope': 'MOCK independent state and event rule'}


class CoreReviewTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name) / 'run'
    def tearDown(self):
        self.temp.cleanup()
    def make_run(self, adapter=None, **config):
        options = {'workspace': str(self.root.parent), 'benchmarks': ['mock'], **config}
        return run(options, self.root, {'mock': adapter or MockAdapter()})
    def rewrite_records(self, rows):
        (self.root / 'records.jsonl').write_text(''.join(canonical(r) + '\n' for r in rows))
        # Resealing tests structural audit, not detection of unsophisticated file edits.
        seal(self.root)
    def test_baseline_gate_retains_failures_and_unknown_and_inventory_denominator(self):
        summary = self.make_run()
        rows = read_jsonl(self.root / 'records.jsonl')
        originals = [r for r in rows if r['variant'] == 'original']
        self.assertEqual({r['task_id'] for r in originals}, {'valid', 'fail', 'unknown'})
        self.assertEqual({r['task_id'] for r in rows if r['variant'] == 'mutation'}, {'valid'})
        coverage = summary['task_coverage']['mock']
        self.assertEqual(coverage['supported_task_coverage']['numerator'], 3)
        self.assertEqual(coverage['executed_task_coverage']['denominator'], 4)
        self.assertEqual(coverage['verified_baseline_task_coverage']['numerator'], 1)
        self.assertTrue(audit(self.root)['passed'])
    def test_metrics_exclude_unknown_native_unknown_and_unexecutable_without_dropping_counts(self):
        adapter, task = MockAdapter(), mock_task()
        passed = execute(adapter, task, task['reference_calls'])
        invalid_calls = generate(task, ['argument_mutation'])[0]['calls']
        invalid = execute(adapter, task, invalid_calls, 'mutation')
        invalid['replay']['native']['accepted'] = True
        invalid['classification'] = 'false_acceptance'
        unknown = deepcopy(passed)
        unknown['verification']['verdict'] = 'UNKNOWN'
        unknown['classification'] = 'unknown'
        native_unknown = deepcopy(invalid)
        native_unknown['replay']['native']['accepted'] = None
        native_unknown['classification'] = 'native_unknown'
        failed = deepcopy(invalid)
        failed['executable'] = False
        failed['classification'] = 'unexecutable'
        m = summarize([passed, invalid, unknown, native_unknown, failed])
        self.assertEqual(m['records'], 5)
        self.assertEqual(m['false_acceptance_rate'], {'numerator': 1, 'denominator': 1, 'value': 1.0})
        self.assertEqual(m['false_rejection_rate']['denominator'], 1)
        self.assertEqual(m['mutation_detection_rate']['denominator'], 1)
        self.assertEqual(m['verification_coverage']['denominator'], 4)
        self.assertEqual(m['verification_coverage']['numerator'], 3)
        self.assertEqual(m['excluded_native_unknown'], 1)
        self.assertEqual(m['unexecutable_native_acceptances'], 1)
    def test_mutations_deduplicate_across_kinds_and_leave_reference_immutable(self):
        task = mock_task()
        before = deepcopy(task)
        changes = generate(task)
        hashes = [digest(m['calls']) for m in changes]
        self.assertEqual(task, before)
        self.assertEqual(len(hashes), len(set(hashes)))
        self.assertNotIn(digest(task['reference_calls']), hashes)
        self.assertNotIn('partial_completion', {m['kind'] for m in changes})
    def test_execute_defends_task_calls_and_verifier_inputs_against_mutating_adapter(self):
        class MutatingAdapter(MockAdapter):
            def replay(self, task, calls):
                result = super().replay(task, calls)
                task['contract']['required'] = 777
                calls.clear()
                return result
            def verify(self, task, replay):
                result = super().verify(task, replay)
                replay['final_state'].clear()
                return result
        task = mock_task()
        calls = deepcopy(task['reference_calls'])
        before = deepcopy(task)
        row = execute(MutatingAdapter(), task, calls)
        self.assertEqual(task, before)
        self.assertEqual(calls, before['reference_calls'])
        self.assertEqual(row['calls'], before['reference_calls'])
        self.assertEqual(row['replay']['final_state'], {'x': 1, 'side': 0})
        self.assertEqual(row['verification']['verdict'], 'PASS')
    def test_replay_failure_is_unexecutable_not_native_rejection(self):
        class BrokenAdapter(MockAdapter):
            def replay(self, task, calls):
                raise OSError('MOCK simulator unavailable')
        row = execute(BrokenAdapter(), mock_task(), [])
        self.assertFalse(row['executable'])
        self.assertIsNone(row['replay']['native']['accepted'])
        self.assertEqual(row['classification'], 'unexecutable')
    def test_artifact_seal_detects_changes_and_additions(self):
        self.make_run()
        self.assertEqual(check_seal(self.root), [])
        (self.root / 'summary.json').write_text('{}')
        (self.root / 'extra.txt').write_text('extra')
        errors = check_seal(self.root)
        self.assertIn('summary.json: changed', errors)
        self.assertIn('extra.txt: unsealed', errors)
    def test_audit_rejects_trajectory_id_inconsistent_with_calls(self):
        self.make_run()
        rows = read_jsonl(self.root / 'records.jsonl')
        rows[0]['calls'][0]['arguments']['value'] = 999
        self.rewrite_records(rows)
        self.assertFalse(audit(self.root)['passed'], 'Audit must recompute identity from recorded task and calls')
    def test_audit_rejects_mutant_parent_from_another_task(self):
        self.make_run(MockAdapter([mock_task('a'), mock_task('b')]))
        rows = read_jsonl(self.root / 'records.jsonl')
        other_parent = next(r for r in rows if r['variant'] == 'original' and r['task_id'] == 'b')
        row = next(r for r in rows if r['variant'] == 'mutation' and r['task_id'] == 'a')
        row['original_id'] = other_parent['id']
        self.rewrite_records(rows)
        self.assertFalse(audit(self.root)['passed'], 'A PASS parent from another task is not a legal mutation baseline')
    def test_audit_rejects_mutation_starting_from_different_initial_state(self):
        self.make_run()
        rows = read_jsonl(self.root / 'records.jsonl')
        row = next(r for r in rows if r['variant'] == 'mutation')
        row['replay']['initial_state']['side'] = 999
        self.rewrite_records(rows)
        self.assertFalse(audit(self.root)['passed'], 'Paired replay must use the same initial environment')
    def test_audit_rejects_contract_hash_inconsistent_with_frozen_task(self):
        self.make_run()
        rows = read_jsonl(self.root / 'records.jsonl')
        rows[0]['task_contract_hash'] = 'bad-contract-hash'
        self.rewrite_records(rows)
        self.assertFalse(audit(self.root)['passed'], 'Contract provenance must bind each row to the frozen task')
    def test_audit_rejects_wrong_classification_even_if_summary_matches(self):
        self.make_run()
        rows = read_jsonl(self.root / 'records.jsonl')
        row = next(r for r in rows if r['classification'] == 'false_acceptance')
        row['classification'] = 'correct_rejection'
        inventory = json.loads((self.root / 'inventory.json').read_text())
        frozen = json.loads((self.root / 'tasks.json').read_text())
        summary = json.loads((self.root / 'summary.json').read_text())
        summary.update(analysis(rows, inventory, {name: [t['task_id'] for t in tasks] for name, tasks in frozen.items()}))
        write_json(self.root / 'summary.json', summary)
        self.rewrite_records(rows)
        self.assertFalse(audit(self.root)['passed'], 'Classification must agree with native and independent verdicts')
    def test_audit_rejects_executable_flag_when_raw_event_has_error(self):
        self.make_run()
        rows = read_jsonl(self.root / 'records.jsonl')
        row = next(r for r in rows if r['variant'] == 'mutation' and r['replay']['events'])
        row['replay']['events'][0]['error'] = 'MOCK tool failure'
        self.rewrite_records(rows)
        self.assertFalse(audit(self.root)['passed'], 'Executable flags must agree with recorded tool errors')
    def test_audit_rejects_mutation_metadata_calls_different_from_executed_calls(self):
        self.make_run()
        rows = read_jsonl(self.root / 'records.jsonl')
        row = next(r for r in rows if r['variant'] == 'mutation' and r['calls'])
        row['mutation']['calls'][0]['arguments']['value'] = 12345
        self.rewrite_records(rows)
        self.assertFalse(audit(self.root)['passed'], 'Mutation metadata must describe the actual replayed calls')
    def test_duplicate_benchmark_config_never_creates_duplicate_trajectories(self):
        try:
            self.make_run(benchmarks=['mock', 'mock'])
        except ValueError:
            return  # Rejecting an invalid configuration is acceptable.
        rows = read_jsonl(self.root / 'records.jsonl')
        self.assertEqual(len(rows), len({r['id'] for r in rows}))


if __name__ == '__main__':
    unittest.main()
