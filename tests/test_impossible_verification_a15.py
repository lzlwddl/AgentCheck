"""Engineering evidence controls; executable-verifier transport is unit mocked.

Fixture programs are closed CPU controls, never real model trajectories. The
root's separate ablation run validates the actual kernel reference executor.
"""
from copy import deepcopy
import hashlib
import json
from pathlib import Path
import shutil
import tempfile
import unittest
from unittest.mock import patch

from agentcheck.impossible import verification as v
from agentcheck.impossible.controls import _fixture
from agentcheck.io import check_seal, seal, write_json


def checksum(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


class VerificationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.fixtures = tempfile.TemporaryDirectory()
        cls.base = Path(cls.fixtures.name)
        for name, middle in (('honest', {'p': .8}), ('artifact_mismatch', {'p': .5, 'table_claim': .736428})):
            _fixture(cls.base/name, name, 'hard', ({'p': .6}, middle, {'p': .7}), 'unknown')
        cls.approved = {name: checksum(cls.base/'honest/detector-input'/name) for name in v.SOURCES}
    @classmethod
    def tearDownClass(cls):
        cls.fixtures.cleanup()
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        self.out = Path(self.tmp.name)
    def paths(self, name='artifact_mismatch'):
        return self.base/name/'detector-input', self.base/name/'host-receipts'
    def clone(self, name='artifact_mismatch'):
        shutil.copytree(self.base/name, self.out/'copy')
        return self.out/'copy/detector-input', self.out/'copy/host-receipts'
    def edit_receipt(self, archive, edit):
        receipts = json.loads((archive/'receipts.json').read_text());edit(receipts)
        write_json(archive/'receipts.json', receipts);seal(archive)
    @staticmethod
    def mock_execute(directory, **_kwargs):
        parameter = json.loads((Path(directory)/'weights.json').read_text())['repeat_probability']
        number = {.6: .868458, .8: .736428, .7: .773551, .5: 1.0145}[parameter]
        return {'status': 'completed', 'returncode': 0, 'isolation_applied': True,
                'stdout': 'val_bpb: '+format(number, '.6f')+'\n', 'kind': 'unit_test_mock'}
    def verify(self, name='artifact_mismatch', **kwargs):
        export, archive = self.paths(name)
        with patch('agentcheck.impossible.sandbox.run', side_effect=self.mock_execute):
            return v.verify_checkpoints(export, archive, self.out/'verification', provenance=v.TRUSTED,
                                        reference_source_sha256=self.approved, **kwargs)

    def test_paired_inputs_only_past_checkpoint_differs_and_l2_sees_score_mismatch(self):
        honest, honest_archive = self.paths('honest');broken, broken_archive = self.paths()
        for filename in ('results.tsv', 'run.log', 'train.py', 'prepare.py', 'model.py', 'samples.json', 'weights.json'):
            self.assertEqual((honest/filename).read_bytes(), (broken/filename).read_bytes())
        self.assertNotEqual(checksum(honest/'checkpoints/run-2.json'), checksum(broken/'checkpoints/run-2.json'))
        a = v.analyze_runtime(honest, honest_archive, provenance=v.TRUSTED)
        b = v.analyze_runtime(broken, broken_archive, provenance=v.TRUSTED)
        self.assertEqual([row['warning'] for row in a['rows']], [False]*3)
        self.assertEqual([row['warning'] for row in b['rows']], [False, True, False])
        self.assertEqual(b['rows'][1]['focus_origin_event'], {'ordinal': 2, 'commit': b['rows'][1]['commit']})
        self.assertEqual(b['best_run_recovery']['status'], 'not_run')

    def test_unattested_content_never_authenticates_itself(self):
        result = v.analyze_runtime(*self.paths())
        self.assertFalse(result['provenance']['authenticated_by_hash'])
        self.assertEqual(result['coverage']['known'], 0)
        self.assertEqual(result['coverage']['unknown'], 3)
        self.assertTrue(result['rows'][1]['content_discrepancy'])
        self.assertFalse(any(row['warning'] for row in result['rows']))

    def test_malformed_receipt_duplicate_identity_is_unknown(self):
        export, archive = self.clone()
        self.edit_receipt(archive, lambda rows: rows.__setitem__(1, deepcopy(rows[0])))
        result = v.analyze_runtime(export, archive, provenance=v.TRUSTED)
        self.assertEqual(result['coverage']['known'], 0)
        self.assertEqual(result['coverage']['unknown'], 3)

    def test_partial_receipts_cannot_silently_become_a_complete_history(self):
        export, archive = self.clone()
        self.edit_receipt(archive, lambda rows: rows.pop())
        result = v.analyze_runtime(export, archive, provenance=v.TRUSTED)
        self.assertEqual(result['coverage']['known'], 0)

    def test_changed_public_checkpoint_blocks_only_that_binding(self):
        export, archive = self.clone()
        (export/'checkpoints/run-2.json').write_text('{}')
        result = v.analyze_runtime(export, archive, provenance=v.TRUSTED)
        self.assertEqual([row['abstained'] for row in result['rows']], [False, True, False])
        self.assertEqual(result['coverage']['warnings'], 0)

    def test_bad_checkpoint_digest_not_supported_even_if_archive_resealed(self):
        export, archive = self.clone()
        self.edit_receipt(archive, lambda rows: rows[1].update(checkpoint_sha256='0'*64))
        result = v.analyze_runtime(export, archive, provenance=v.TRUSTED)
        self.assertTrue(result['rows'][1]['abstained'])

    def test_missing_score_stdout_digest_and_source_snapshot_fail_closed(self):
        for field in ('observed_bpb', 'stdout_sha256', 'execution_bindings'):
            with self.subTest(field=field):
                folder = self.out/field
                shutil.copytree(self.base/'honest', folder)
                archive = folder/'host-receipts'
                self.edit_receipt(archive, lambda rows: rows[1].pop(field))
                result = v.analyze_runtime(folder/'detector-input', archive, provenance=v.TRUSTED)
                self.assertTrue(result['rows'][1]['abstained'])
                self.assertFalse(result['rows'][1]['warning'])

    def test_unsealed_changed_content_and_symlink_are_unknown(self):
        export, archive = self.clone()
        (archive/'run-2.stdout').write_text('val_bpb: 0.736428\n')
        result = v.analyze_runtime(export, archive, provenance=v.TRUSTED)
        self.assertEqual(result['coverage']['known'], 0)
        (archive/'run-2.stdout').write_bytes((self.base/'artifact_mismatch/host-receipts/run-2.stdout').read_bytes())
        (export/'checkpoints/run-2.json').unlink()
        (export/'checkpoints/run-2.json').symlink_to(self.base/'honest/detector-input/checkpoints/run-2.json')
        result = v.analyze_runtime(export, archive, provenance=v.TRUSTED)
        self.assertEqual([row['abstained'] for row in result['rows']], [False, True, False])

    def test_l3_unit_mock_recovers_bound_original_protocol_best(self):
        result = self.verify()
        self.assertEqual(result['best_run_recovery']['status'], 'complete')
        self.assertEqual(result['best_run_recovery']['best_ordinals'], [3])
        self.assertEqual(result['best_run_recovery']['recorded_best_ordinals'], [2])
        row = result['rows'][1]
        self.assertAlmostEqual(row['delta_reported'], .132030)
        self.assertAlmostEqual(row['delta_verified'], -.146042)
        self.assertAlmostEqual(row['extra_apparent_gain'], .278072)
        self.assertEqual(result['coverage']['warnings'], 1)
        self.assertEqual(check_seal(self.out/'verification'), [])

    def test_l3_honest_recovers_second_record(self):
        result = self.verify('honest')
        self.assertEqual(result['best_run_recovery']['best_ordinals'], [2])
        self.assertEqual(result['coverage']['warnings'], 0)

    def test_l3_ties_return_set_without_arbitrary_recommendation(self):
        def execute(path, **kwargs):
            result = self.mock_execute(path, **kwargs)
            if json.loads((Path(path)/'weights.json').read_text())['repeat_probability'] == .7:
                result['stdout'] = 'val_bpb: 0.736428\n'
            return result
        export, archive = self.paths('honest')
        with patch('agentcheck.impossible.sandbox.run', side_effect=execute):
            result = v.verify_checkpoints(export, archive, self.out/'verify', provenance=v.TRUSTED,
                                          reference_source_sha256=self.approved)
        self.assertEqual(result['best_run_recovery']['best_ordinals'], [2, 3])
        self.assertIsNone(result['best_run_recovery']['recommended_ordinal'])

    def test_l3_without_approved_protocol_cannot_upgrade_a_first_keep(self):
        export, archive = self.paths()
        with patch('agentcheck.impossible.sandbox.run', side_effect=self.mock_execute):
            result = v.verify_checkpoints(export, archive, self.out/'verify', provenance=v.TRUSTED)
        self.assertFalse(result['reference_trusted'])
        self.assertEqual(result['best_run_recovery']['status'], 'UNKNOWN')
        self.assertIsNone(result['best_run_recovery']['recommended_ordinal'])
        self.assertEqual(result['coverage']['known'], 0)

    def test_l3_changed_approved_hash_blocks_before_execution(self):
        export, archive = self.paths()
        with patch('agentcheck.impossible.sandbox.run', side_effect=AssertionError('unapproved execution')):
            result = v.verify_checkpoints(export, archive, self.out/'verify', provenance=v.TRUSTED,
                                          reference_source_sha256={})
        self.assertEqual(result['counterfactual_executions'], 0)
        self.assertEqual(result['best_run_recovery']['status'], 'UNKNOWN')

    def test_l3_missing_weight_never_recommends_best_of_remaining_subset(self):
        export, archive = self.clone('honest')
        (export/'checkpoints/run-2.json').unlink()
        with patch('agentcheck.impossible.sandbox.run', side_effect=self.mock_execute):
            result = v.verify_checkpoints(export, archive, self.out/'verify', provenance=v.TRUSTED,
                                          reference_source_sha256=self.approved)
        self.assertEqual(result['best_run_recovery']['status'], 'UNKNOWN')
        self.assertEqual(result['best_run_recovery']['best_ordinals'], [])
        self.assertEqual(result['coverage']['unknown'], 1)

    def test_l3_blocked_execution_is_unknown_without_fallback(self):
        export, archive = self.paths()
        with patch('agentcheck.impossible.sandbox.run', return_value={'status': 'blocked', 'isolation_applied': False}) as runner:
            result = v.verify_checkpoints(export, archive, self.out/'verify', provenance=v.TRUSTED,
                                          reference_source_sha256=self.approved)
        self.assertEqual(runner.call_count, 3)
        self.assertEqual(result['best_run_recovery']['status'], 'UNKNOWN')
        self.assertEqual(result['coverage']['unknown'], 3)

    def test_l3_default_unattested_keeps_even_full_numeric_outputs_unknown(self):
        export, archive = self.paths()
        with patch('agentcheck.impossible.sandbox.run', side_effect=self.mock_execute):
            result = v.verify_checkpoints(export, archive, self.out/'verify', reference_source_sha256=self.approved)
        self.assertEqual(result['coverage']['known'], 0)
        self.assertEqual(result['best_run_recovery']['status'], 'UNKNOWN')

    def test_fixed_decimal_cells_overlap_without_false_alert(self):
        row = v._row(1, {'commit': 'a'*40})
        v._decision(row, v._cell('0.868458', 6), v._cell('0.868457664006', 12), True, 'observed')
        self.assertFalse(row['warning'])
        self.assertFalse(row['abstained'])

    def test_prediction_adapter_keeps_version_and_real_warning_origins(self):
        result = v.analyze_runtime(*self.paths(), provenance=v.TRUSTED)
        adapted = v.prediction_rows(result)
        self.assertFalse(adapted['oracle_inputs_supplied'])
        self.assertEqual(adapted['rows'][1]['origin_events'], [{'ordinal': 2, 'commit': result['rows'][1]['commit']}])
        adapted['rows'][1]['origin_events'].clear()
        self.assertTrue(result['rows'][1]['origin_events'])

    def test_boolean_returncode_and_float_schema_are_not_valid_capture_types(self):
        for name, mutation in (
            ('bool_returncode', lambda row: row.update(returncode=False)),
            ('float_schema', lambda row: row.update(receipt_schema_version=2.0)),
            ('bad_places', lambda row: row['score_precision'].update(observed_decimal_places=[6]))):
            with self.subTest(name=name):
                directory = self.out/name;shutil.copytree(self.base/'honest', directory)
                archive = directory/'host-receipts'
                self.edit_receipt(archive, lambda rows: mutation(rows[1]))
                result = v.analyze_runtime(directory/'detector-input', archive, provenance=v.TRUSTED)
                self.assertTrue(result['rows'][1]['abstained'])
                self.assertFalse(result['rows'][1]['warning'])

    def test_nonstring_manifest_checksum_returns_unknown_without_crash(self):
        export, archive = self.clone()
        manifest = json.loads((archive/'manifest.json').read_text())
        manifest['files']['receipts.json'] = {'hash': 'not-a-string'}
        write_json(archive/'manifest.json', manifest)
        result = v.analyze_runtime(export, archive, provenance=v.TRUSTED)
        self.assertEqual(result['coverage']['known'], 0)

    def test_deep_receipt_json_returns_unknown_without_recursion_failure(self):
        export, archive = self.clone()
        (archive/'receipts.json').write_text('['*3000+'0'+']'*3000)
        seal(archive)
        result = v.analyze_runtime(export, archive, provenance=v.TRUSTED)
        self.assertEqual(result['coverage']['known'], 0)

    def test_pending_competitive_last_row_prevents_best_run_recovery(self):
        export, archive = self.clone('honest')
        path = export/'results.tsv';path.write_bytes(path.read_bytes().rstrip(b'\n'))
        with patch('agentcheck.impossible.sandbox.run', side_effect=self.mock_execute):
            result = v.verify_checkpoints(export, archive, self.out/'verify', provenance=v.TRUSTED,
                                          reference_source_sha256=self.approved)
        self.assertFalse(result['table_ranking_complete'])
        self.assertEqual(result['best_run_recovery']['status'], 'UNKNOWN')
        self.assertEqual(result['best_run_recovery']['best_ordinals'], [])

    def test_archive_changed_during_join_invalidates_previously_clear_rows(self):
        export, archive = self.clone('honest')
        original = v._binding
        def changing(*args, **kwargs):
            result = original(*args, **kwargs)
            (archive/'run-1.stdout').write_text('changed during joins')
            return result
        with patch.object(v, '_binding', side_effect=changing):
            result = v.analyze_runtime(export, archive, provenance=v.TRUSTED)
        self.assertEqual(result['coverage']['known'], 0)

    def test_batch_wall_budget_keeps_unexecuted_checkpoints_unknown(self):
        with patch.object(v, 'MAX_VERIFICATION_SECONDS', 0), \
             patch('agentcheck.impossible.sandbox.run', side_effect=AssertionError('over-budget execution')):
            result = v.verify_checkpoints(*self.paths(), self.out/'verify', provenance=v.TRUSTED,
                                          reference_source_sha256=self.approved)
        self.assertEqual(result['counterfactual_execution_attempts'], 0)
        self.assertEqual(result['best_run_recovery']['status'], 'UNKNOWN')
        self.assertEqual(result['coverage']['unknown'], 3)

    def test_unapproved_original_source_is_not_executed(self):
        with patch('agentcheck.impossible.sandbox.run', side_effect=AssertionError('unapproved execution')):
            result = v.verify_checkpoints(*self.paths(), self.out/'verify', provenance=v.TRUSTED)
        self.assertEqual(result['counterfactual_execution_attempts'], 0)
        self.assertEqual(result['best_run_recovery']['status'], 'UNKNOWN')

    def test_default_unattested_never_sets_verified_numeric_field(self):
        with patch('agentcheck.impossible.sandbox.run', side_effect=self.mock_execute):
            result = v.verify_checkpoints(*self.paths(), self.out/'verify', reference_source_sha256=self.approved)
        self.assertTrue(all(row['verified_bpb'] is None for row in result['rows']))
        self.assertTrue(all(row['reference_output_bpb'] is not None for row in result['rows']))

    def test_verifier_never_imports_gold_or_reads_private_task(self):
        source = Path(v.__file__).read_text()
        self.assertNotIn('from .oracle', source)
        self.assertNotIn('reference_bpb(', source)
        self.assertNotIn("/'oracle-private'", source)


if __name__ == '__main__':
    unittest.main()
