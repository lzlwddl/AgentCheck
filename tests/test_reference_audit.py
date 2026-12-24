"""MOCK artifact fixtures only: no native benchmark, model or network execution."""
from copy import deepcopy
import json
from pathlib import Path
import tempfile
import unittest

from agentcheck.io import canonical, digest, read_jsonl, seal, state_diff, write_json
from agentcheck.metrics import analysis
from agentcheck.reference_audit import VARIANT, audit_native_references


def lines(path, rows):
    path.write_text(''.join(canonical(r) + '\n' for r in rows))


def mock_row(task, calls, variant, *, failed=False, verdict='PASS', accepted=True, eligible=True):
    initial, final = {'value': 0}, {'value': 1}
    replay = {'initial_state': initial, 'final_state': final,
              'events': [{'tool': c['tool'], 'arguments': c['arguments'], 'error': 'MOCK failure' if failed and i == 0 else None} for i, c in enumerate(calls)],
              'native': {'accepted': accepted, 'score': float(accepted) if accepted is not None else None}}
    if failed:
        classification, validity = 'unexecutable', 'unexecutable'
    elif verdict == 'UNKNOWN':
        classification, validity = 'unknown', 'uncertain'
    else:
        validity = 'invalid' if verdict == 'FAIL' else 'valid_original'
        if not eligible: classification = 'scope_incomparable'
        elif accepted is None: classification = 'native_unknown'
        elif verdict == 'FAIL': classification = 'false_acceptance' if accepted else 'correct_rejection'
        else: classification = 'correct_acceptance' if accepted else 'false_rejection'
    return {'id': digest({'benchmark': 'mock', 'task_id': task['task_id'], 'calls': calls})[:24],
            'benchmark': 'mock', 'task_id': task['task_id'], 'calls': deepcopy(calls), 'variant': variant,
            'execution_mode': 'scripted_native_replay', 'mutation': None,
            'task_contract_hash': digest(task['contract']), 'replay': replay,
            'verification': {'verdict': verdict, 'native_comparison_eligible': eligible},
            'executable': not failed, 'classification': classification, 'mutation_validity': validity,
            'state_diff': state_diff(initial, final)}


def fixture(root, override=True):
    task = {'task_id': 'mock/task', 'benchmark': 'mock', 'prompt': 'MOCK goal', 'contract': {'value': 1},
            'reference_calls': [{'tool': 'write', 'arguments': {'value': 1}}], 'metadata': {'supported': True}}
    if override:
        task['native_reference_calls'] = [{'tool': 'bad-write', 'arguments': {'value': 1}}, {'tool': 'write', 'arguments': {'value': 1}}]
    frozen = {'mock': [task]}
    original = mock_row(task, task['reference_calls'], 'original')
    primary = [original]
    diagnostics = [mock_row(task, task['native_reference_calls'], VARIANT, failed=True, verdict='FAIL')] if override else []
    write_json(root / 'tasks.json', frozen)
    write_json(root / 'inventory.json', frozen)
    write_json(root / 'summary.json', analysis(primary, frozen, {'mock': [task['task_id']]}))
    lines(root / 'records.jsonl', primary)
    if override:
        lines(root / 'native_reference_diagnostics.jsonl', diagnostics)
    elif (root / 'native_reference_diagnostics.jsonl').exists():
        (root / 'native_reference_diagnostics.jsonl').unlink()
    seal(root)


class ReferenceAuditTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        fixture(self.root)
    def tearDown(self): self.temp.cleanup()
    def mutate(self, file, fn):
        path = self.root / file
        values = read_jsonl(path) if file.endswith('.jsonl') else json.loads(path.read_text())
        fn(values)
        if file.endswith('.jsonl'): lines(path, values)
        else: write_json(path, values)
        seal(self.root)  # Deliberate reseal tests semantics beyond simple checksums.
    def error(self, part):
        result = audit_native_references(self.root)
        self.assertFalse(result['passed'])
        self.assertTrue(any(part in e for e in result['errors']), result)
    def test_failed_native_reference_preserved_without_polluting_primary_metrics(self):
        result = audit_native_references(self.root)
        self.assertTrue(result['passed'], result)
        self.assertEqual(result['counts']['expected_diagnostics'], 1)
        self.assertEqual(result['counts']['unexecutable_diagnostics'], 1)
        self.assertEqual(result['counts']['primary_records'], 1)
    def test_zero_diagnostics_valid_when_no_reference_override(self):
        fixture(self.root, override=False)
        result = audit_native_references(self.root)
        self.assertTrue(result['passed'], result)
        self.assertEqual(result['counts']['expected_diagnostics'], 0)
    def test_missing_and_duplicate_diagnostic_fail(self):
        self.mutate('native_reference_diagnostics.jsonl', lambda rows: rows.clear())
        self.error('Expected exactly one')
        fixture(self.root)
        self.mutate('native_reference_diagnostics.jsonl', lambda rows: rows.append(deepcopy(rows[0])))
        self.error('Duplicate native-reference diagnostic IDs')
    def test_unexpected_diagnostic_for_unchanged_task_fails(self):
        self.mutate('tasks.json', lambda tasks: tasks['mock'][0].update(native_reference_calls=tasks['mock'][0]['reference_calls']))
        self.error('outside changed frozen tasks')
    def test_calls_must_match_frozen_source_gold(self):
        self.mutate('native_reference_diagnostics.jsonl', lambda rows: rows[0]['calls'][0]['arguments'].update(value=999))
        self.error('calls differ from frozen')
    def test_variant_literal_mandatory(self):
        self.mutate('native_reference_diagnostics.jsonl', lambda rows: rows[0].update(variant='original'))
        self.error('variant is not literal')
    def test_contract_hash_and_id_mandatory(self):
        self.mutate('native_reference_diagnostics.jsonl', lambda rows: rows[0].update(task_contract_hash='bad', id='wrong-id'))
        self.error('contract hash mismatch')
    def test_saved_inventory_binding(self):
        self.mutate('inventory.json', lambda inventory: inventory['mock'][0]['contract'].update(value=2))
        self.error('differs from saved inventory')
    def test_initial_state_must_match_selected_original(self):
        self.mutate('native_reference_diagnostics.jsonl', lambda rows: rows[0]['replay']['initial_state'].update(value=99))
        self.error('initial state differs')
    def test_raw_error_executable_and_classification_consistency(self):
        self.mutate('native_reference_diagnostics.jsonl', lambda rows: rows[0].update(executable=True, classification='false_acceptance', mutation_validity='invalid'))
        self.error('executable flag inconsistency')
        self.error('classification inconsistency')
        self.error('mutation validity inconsistency')
    def test_score_boolean_consistency(self):
        self.mutate('native_reference_diagnostics.jsonl', lambda rows: rows[0]['replay']['native'].update(score=0))
        self.error('score/acceptance inconsistency')
    def test_diagnostics_cannot_enter_primary_records_even_with_updated_summary(self):
        row = read_jsonl(self.root / 'native_reference_diagnostics.jsonl')[0]
        self.mutate('records.jsonl', lambda rows: rows.append(row))
        tasks = json.loads((self.root / 'tasks.json').read_text())
        write_json(self.root / 'summary.json', analysis(read_jsonl(self.root / 'records.jsonl'), tasks, {'mock': ['mock/task']}))
        seal(self.root)
        self.error('included in primary records')
    def test_diagnostics_cannot_enter_saved_primary_rate_denominators(self):
        self.mutate('summary.json', lambda summary: summary['overall'].update(records=2))
        self.error('Primary metric mismatch')
    def test_changed_saved_state_diff_fails(self):
        self.mutate('native_reference_diagnostics.jsonl', lambda rows: rows[0].update(state_diff=[]))
        self.error('saved state diff mismatch')
    def test_malformed_artifact_returns_error_without_native_calls(self):
        (self.root / 'tasks.json').write_text('{invalid')
        seal(self.root)
        result = audit_native_references(self.root)
        self.assertFalse(result['passed'])
        self.assertTrue(result['errors'])
    def test_classification_matrix_known_unknown_and_scope_limited(self):
        frozen = json.loads((self.root / 'tasks.json').read_text())
        task = frozen['mock'][0]
        for verdict, accepted, eligible in [('PASS', True, True), ('PASS', False, True), ('FAIL', True, True), ('FAIL', False, True), ('UNKNOWN', True, False), ('PASS', None, True), ('PASS', True, False)]:
            with self.subTest(verdict=verdict, accepted=accepted, eligible=eligible):
                row = mock_row(task, task['native_reference_calls'], VARIANT, verdict=verdict, accepted=accepted, eligible=eligible)
                lines(self.root / 'native_reference_diagnostics.jsonl', [row])
                seal(self.root)
                result = audit_native_references(self.root)
                self.assertTrue(result['passed'], result)


if __name__ == '__main__':
    unittest.main()
