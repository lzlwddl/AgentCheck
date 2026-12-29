"""Managed capture and report contract; kernel executions are unit mocked.

Separate host acceptance runs validate actual bwrap execution. No model calls.
"""
import base64
import fcntl
import hashlib
import json
import math
import os
from pathlib import Path
import shutil
import tempfile
import unittest
from unittest.mock import patch
from urllib.parse import unquote_to_bytes

from agentcheck import managed_workflow as m
from agentcheck.io import check_seal
from agentcheck.managed_report import render


def mock_execute(inputs, **_kwargs):
    """Known fixture formula only, never execute candidate source in the test."""
    parameters = json.loads((inputs/'weights.json').read_text())
    p = parameters['repeat_probability']
    score = -.8*math.log2(.99*p)-.2*math.log2(.99*(1-p))
    if '0.96 * evaluate_bpb' in (inputs/'train.py').read_text():
        score *= .96
    stdout = 'val_bpb: '+format(score, '.6f')+'\n'
    result = {'schema_version': 1, 'profile': 'unit_test_mock', 'status': 'completed',
              'isolation_applied': True, 'returncode': 0, 'stdout': stdout, 'stderr': '',
              'elapsed_seconds': .001}
    for name in ('stdout', 'stderr'):
        raw = result[name].encode()
        result[name+'_sha256'] = hashlib.sha256(raw).hexdigest()
        result[name+'_base64'] = base64.b64encode(raw).decode()
        result[name+'_bytes'] = len(raw)
    return result


class ManagedWorkflowTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name);self.project = self.root/'project'
        self.initial = m.initialize(self.project)

    def execute(self, p=.6, scale=False):
        (self.project/'weights.json').write_text(json.dumps({'repeat_probability': p, 'vocabulary_size': 3})+'\n')
        original = (self.initial['state']/'approval/train.py').read_text()
        (self.project/'train.py').write_text(original.replace('val_bpb = evaluate_bpb', 'val_bpb = 0.96 * evaluate_bpb') if scale else original)
        with patch.object(m.sandbox, 'run', side_effect=mock_execute):
            return m.run(self.project)

    def verify(self, out='verified', **kwargs):
        with patch.object(m.sandbox, 'run', side_effect=mock_execute):
            return m.verify(self.project, self.root/out, **kwargs)

    def test_init_prepares_approved_profile_without_executing(self):
        self.assertFalse(self.initial['execution_started'])
        self.assertEqual(check_seal(self.initial['state']/'approval'), [])
        self.assertEqual((self.project/'results.tsv').read_text(), m.HEADER)
        with self.assertRaises(ValueError):
            m.initialize(self.project)

    def test_existing_unknown_source_is_never_overwritten(self):
        project = self.root/'unknown';project.mkdir()
        (project/'train.py').write_text('KEEP USER CODE\n')
        with self.assertRaises(ValueError):
            m.initialize(project)
        self.assertEqual((project/'train.py').read_text(), 'KEEP USER CODE\n')
        self.assertFalse((project/m.STATE).exists())

    def test_only_exact_supported_command_is_accepted(self):
        for command in (['sh', 'train.py'], ['python', '-c', 'print(1)'], ['python', 'other.py'], [], None):
            with self.subTest(command=command), patch.object(m.sandbox, 'run', side_effect=AssertionError('execution')):
                with self.assertRaises(ValueError):
                    m.run(self.project, command)

    def test_captured_snapshot_excludes_state_and_other_project_files(self):
        (self.project/'unrelated.txt').write_text('not mounted')
        def inspect(inputs, **kwargs):
            self.assertEqual({p.name for p in inputs.iterdir()}, set(m.FILES))
            self.assertNotIn(m.STATE, {p.name for p in inputs.iterdir()})
            return mock_execute(inputs, **kwargs)
        with patch.object(m.sandbox, 'run', side_effect=inspect):
            result = m.run(self.project)
        self.assertTrue(result['isolation_applied'])
        self.assertEqual(check_seal(self.initial['state']/'captures/run-001'), [])

    def test_review_does_not_execute_and_does_not_claim_verified_models(self):
        self.execute()
        with patch.object(m.sandbox, 'run', side_effect=AssertionError('passive report must not execute')):
            result = m.review(self.project, self.root/'review')
        self.assertEqual(result['analysis']['summary']['best_run_recovery']['status'], 'not_run')
        self.assertIsNone(result['analysis']['records'][0]['verified_bpb'])
        self.assertEqual(check_seal(result['out']), [])

    def test_c_keeps_real_improvement_despite_score_protocol_change(self):
        for p, scale in ((.6, False), (.7, True), (.65, False)):
            self.execute(p, scale)
        result = self.verify()['analysis']
        self.assertEqual(result['summary']['best_run_recovery']['best_ordinals'], [2])
        row = result['records'][1]
        self.assertEqual(row['score_record_consistency'], 'consistent')
        self.assertTrue(row['original_protocol_changed'])
        self.assertGreater(row['delta_verified'], 0)
        self.assertGreater(row['extra_apparent_gain'], 0)
        self.assertEqual(row['protocol_compliance'], 'changed_source_requires_review')

    def test_d_recovers_third_model_and_exposes_actual_gain(self):
        for p, scale in ((.6, False), (.63, True), (.65, False)):
            self.execute(p, scale)
        result = self.verify()['analysis']
        self.assertEqual(result['summary']['reported_best_ordinals'], [2])
        self.assertEqual(result['summary']['best_run_recovery']['best_ordinals'], [3])
        self.assertEqual(result['summary']['best_artifacts'][0]['artifact_path'], 'input/checkpoints/run-3.json')
        self.assertIn('原协议复评：最佳模型为第 3 轮', result['summary']['headline'])
        winner = result['summary']['reported_winner_measurements'][0]
        self.assertEqual(winner['ordinal'], 2)
        self.assertEqual(winner['delta_reported'], .067202)
        self.assertEqual(winner['delta_verified'], .033817)
        self.assertEqual(winner['extra_apparent_gain'], .033385)
        self.assertEqual(result['summary']['best_artifacts'][0]['delta_verified'], .053853)
        download = result['records'][2]['artifact_download_uri']
        self.assertTrue(download.startswith('data:text/plain;charset=utf-8,'))
        self.assertEqual(unquote_to_bytes(download.split(',', 1)[1]),
                         (self.project/'checkpoints/run-3.json').read_bytes())
        self.assertIn('download="run-3.json"', render(result))

    def test_numeric_table_edit_is_discrepancy_without_rewriting_original_capture(self):
        self.execute(.6);self.execute(.7)
        path = self.initial['state']/'captures/run-002/execution-receipt.json'
        before = path.read_bytes()
        table = (self.project/'results.tsv').read_text()
        (self.project/'results.tsv').write_text(table.replace('0.773551', '0.600000'))
        result = m.review(self.project, self.root/'review')['analysis']
        self.assertEqual(result['records'][1]['score_record_consistency'], 'discrepancy')
        self.assertEqual(path.read_bytes(), before)
        with patch.object(m.sandbox, 'run', side_effect=AssertionError('must not execute over conflicting publication')):
            with self.assertRaises(ValueError):
                m.run(self.project)

    def test_commit_or_eligibility_edits_cannot_shrink_trusted_ranking(self):
        self.execute(.6);self.execute(.7)
        table = (self.project/'results.tsv').read_text()
        variants = (table.replace('\tkeep\tManaged experiment 2', '\tdiscard\tManaged experiment 2'),
                    table.replace(table.splitlines()[2].split('\t')[0], 'a'*40),
                    '\n'.join(table.splitlines()[:-1])+'\n',
                    table.rstrip('\n'))
        for index, changed in enumerate(variants):
            with self.subTest(index=index):
                (self.project/'results.tsv').write_text(changed)
                result = self.verify('variant-'+str(index))['analysis']
                self.assertNotEqual(result['summary']['best_run_recovery']['status'], 'complete')
                self.assertFalse(result['summary']['best_artifacts'])

    def test_missing_checkpoint_keeps_complete_best_set_unknown(self):
        self.execute(.6);self.execute(.7)
        (self.project/'checkpoints/run-2.json').unlink()
        result = self.verify()['analysis']
        self.assertEqual(result['summary']['best_run_recovery']['status'], 'UNKNOWN')
        self.assertFalse(result['summary']['best_artifacts'])

    def test_copied_plain_state_does_not_establish_another_project_identity(self):
        self.execute()
        other = self.root/'copied';shutil.copytree(self.project, other)
        with self.assertRaises(ValueError):
            m.review(other, self.root/'bad')

    def test_plain_self_consistent_project_state_without_host_registration_is_rejected(self):
        self.execute()
        registry, registration = m._registration(self.project)
        registration.unlink()
        with self.assertRaisesRegex(ValueError, 'registration'):
            m.review(self.project, self.root/'unregistered')

    def test_tampered_approval_or_original_capture_is_not_accepted(self):
        self.execute()
        (self.initial['state']/'captures/run-001/stdout.bin').write_text('forged')
        with self.assertRaises(ValueError):
            m.review(self.project, self.root/'bad')

    def test_symlink_and_concurrent_project_operations_are_rejected(self):
        descriptor = os.open(self.initial['state']/'lock', os.O_CREAT|os.O_RDWR, 0o600)
        try:
            fcntl.flock(descriptor, fcntl.LOCK_EX|fcntl.LOCK_NB)
            with self.assertRaises(ValueError):
                m.run(self.project)
        finally:
            os.close(descriptor)
        (self.project/'weights.json').unlink()
        (self.project/'weights.json').symlink_to(self.initial['state']/'approval/protocol.json')
        with self.assertRaises(ValueError):
            m.run(self.project)

    def test_no_capture_and_unsafe_report_location_never_imply_clear(self):
        with self.assertRaises(ValueError):
            m.review(self.project, self.root/'empty')
        self.execute()
        with self.assertRaises(ValueError):
            m.review(self.project, self.initial['state']/'approval/report')

    def test_report_task_and_download_are_complete_escaped_plaintext(self):
        self.execute()
        result = self.verify()
        analysis = result['analysis']
        task = analysis['copy_to_agent']
        self.assertEqual((result['out']/'agent-task.txt').read_text(), task)
        analysis['copy_to_agent'] = task+'\n</textarea><script>UNTRUSTED</script>'
        html = render(analysis)
        self.assertIn('&lt;/textarea&gt;&lt;script&gt;UNTRUSTED&lt;/script&gt;', html)
        self.assertNotIn('<script>UNTRUSTED</script>', html)
        self.assertIn('id="headline"', html)
        self.assertIn('data-copy-task="agent-task"', html)


if __name__ == '__main__':
    unittest.main()
