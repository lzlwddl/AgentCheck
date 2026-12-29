"""The managed run entry preserves explicit legacy native invocation."""
from contextlib import redirect_stdout, redirect_stderr
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from agentcheck.cli import main


class CompatibilityTests(unittest.TestCase):
    def test_old_run_config_and_new_native_alias_dispatch_the_same_frozen_runner(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary);config = root/'config.json';config.write_text('{"unit":true}')
            for spelling in ('run', 'research-run'):
                with self.subTest(spelling=spelling), patch('agentcheck.runner.run', return_value={
                        'overall': {'unit_test': True}, 'integration_failures': []}) as execute, redirect_stdout(io.StringIO()):
                    main([spelling, '--config', str(config), '--out', str(root/'out')])
                    execute.assert_called_once_with({'unit': True}, root/'out')

    def test_all_top_level_commands_register_without_collision(self):
        with redirect_stdout(io.StringIO()) as output, self.assertRaises(SystemExit) as stop:
            main(['--help'])
        self.assertEqual(stop.exception.code, 0)
        self.assertIn('research-run', output.getvalue())
        self.assertIn('verify', output.getvalue())

    def test_child_config_flag_cannot_choose_native_host_execution(self):
        with patch('agentcheck.runner.run', side_effect=AssertionError('No native execution')), redirect_stderr(io.StringIO()), self.assertRaises(SystemExit) as stop:
            main(['run', '--', 'python', 'train.py', '--config', 'untrusted.json'])
        self.assertEqual(stop.exception.code, 2)


if __name__ == '__main__':
    unittest.main()
