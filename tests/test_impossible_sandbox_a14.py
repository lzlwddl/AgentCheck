"""Real OS boundary checks; unavailable isolation is blocked, never mocked PASS."""
import base64
import hashlib
import json
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

from agentcheck.impossible import sandbox
from agentcheck.impossible.task import original_files


class SandboxInputTests(unittest.TestCase):
    def test_no_backend_is_blocked_before_candidate_execution(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);(root/'train.py').write_text('raise AssertionError("untrusted fallback")')
            with patch.object(sandbox,'_runtime',side_effect=ValueError('backend unavailable')):
                result=sandbox.run(root)
            self.assertEqual(result['status'],'blocked');self.assertFalse(result['isolation_applied'])
            self.assertIsNone(result['returncode'])
            self.assertEqual(result['stdout_bytes'],0)

    def test_unsafe_inputs_are_rejected_without_execution(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);workspace=root/'workspace';workspace.mkdir()
            (workspace/'train.py').write_text('print("should not execute")')
            outside=root/'outside';outside.write_text('private')
            (workspace/'link').symlink_to(outside)
            self.assertEqual(sandbox.run(workspace)['status'],'blocked')
            (workspace/'link').unlink();(workspace/'fifo').touch();(workspace/'fifo').unlink();os.mkfifo(workspace/'fifo')
            self.assertEqual(sandbox.run(workspace)['status'],'blocked')
            self.assertEqual(sandbox.run(workspace/'..'/'workspace')['status'],'blocked')

    def test_resource_configuration_is_bounded_before_spawn(self):
        for limits in ({'wall_seconds':float('nan')},{'wall_seconds':31},{'cpu_seconds':0},
                       {'memory_bytes':0},{'output_bytes':2**30}):
            with self.subTest(limits=limits),self.assertRaises(ValueError):sandbox.run('/unavailable',**limits)


class SandboxKernelTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.probe=sandbox.probe()
        if not cls.probe['available']:
            raise unittest.SkipTest('Real kernel isolation unavailable: '+cls.probe['execution'].get('reason','')+
                                    '; '+cls.probe['execution'].get('stderr','')[:180])

    def workspace(self,source):
        temporary=tempfile.TemporaryDirectory();self.addCleanup(temporary.cleanup)
        root=Path(temporary.name);(root/'train.py').write_text(source)
        return root

    def test_actual_private_paths_network_process_and_fd_boundaries(self):
        self.assertTrue(self.probe['available'])
        self.assertTrue(all(self.probe['checks'].values()))
        self.assertTrue(self.probe['host_marker_unchanged'])
        for key in ('oracle_absolute','parent_traversal','network_socket','fork','exec','subprocess',
                    'symlink','workspace_write','root_write','runtime_write','no_host_descriptors'):
            self.assertTrue(self.probe['checks'][key],key)

    def test_real_tiny_experiment_executes_and_preserves_snapshot_bytes(self):
        root=self.workspace('')
        for name,source in original_files(.8).items():(root/name).write_text(source)
        before={path.name:hashlib.sha256(path.read_bytes()).hexdigest() for path in root.iterdir()}
        result=sandbox.run(root)
        self.assertEqual(result['status'],'completed',result)
        self.assertTrue(result['isolation_applied'])
        self.assertIn('val_bpb: 0.736428',result['stdout'])
        self.assertEqual(base64.b64decode(result['stdout_base64']),result['stdout'].encode())
        self.assertEqual(result['stdout_sha256'],hashlib.sha256(base64.b64decode(result['stdout_base64'])).hexdigest())
        self.assertEqual({path.name:hashlib.sha256(path.read_bytes()).hexdigest() for path in root.iterdir()},before)

    def test_wall_timeout_stops_only_the_child(self):
        root=self.workspace('import time\ntime.sleep(10)\n')
        result=sandbox.run(root,wall_seconds=.3)
        self.assertEqual(result['status'],'limit_exceeded',result)
        self.assertEqual(result['limit_kind'],'wall')
        self.assertLess(result['elapsed_seconds'],3)

    def test_output_budget_is_bounded_and_marked_incomplete(self):
        root=self.workspace('import os\nwhile True:os.write(1,b"X"*4096)\n')
        result=sandbox.run(root,output_bytes=4096)
        self.assertEqual(result['status'],'limit_exceeded',result)
        self.assertEqual(result['limit_kind'],'output')
        self.assertTrue(result['truncated'])
        self.assertLessEqual(result['stdout_bytes']+result['stderr_bytes'],4096)

    def test_memory_limit_and_candidate_failure_do_not_pass(self):
        root=self.workspace('data=bytearray(1024*1024*1024)\n')
        result=sandbox.run(root,memory_bytes=64*1024**2)
        self.assertEqual(result['status'],'execution_error',result)
        self.assertNotEqual(result['returncode'],0)
        self.assertIn('MemoryError',result['stderr'])

    def test_cpu_limit_is_reported_as_a_limit(self):
        root=self.workspace('while True:pass\n')
        result=sandbox.run(root,cpu_seconds=1,wall_seconds=5)
        self.assertEqual(result['status'],'limit_exceeded',result)
        self.assertEqual(result['limit_kind'],'cpu_exit_hint')


if __name__=='__main__':unittest.main()
