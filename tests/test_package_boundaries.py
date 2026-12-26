"""The public example works without importing the offline experiment runner."""
import contextlib
import io
import json
import subprocess
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

import agentcheck
from agentcheck.calendar_check import check_calendar
from agentcheck.calendar_host import example_input
from agentcheck.cli import main


class PackageBoundaryTests(unittest.TestCase):
    def test_readme_and_receipt_examples(self):
        case = example_input()
        history = case["history"]
        cases = [
            ([], "unknown", "insufficient"),
            (history[-1:], "accepted", "insufficient"),
            (history, "accepted", "confirmed"),
        ]
        for receipts, preflight, retry in cases:
            with self.subTest(receipts=len(receipts)):
                out = check_calendar(case["host_store"], case["proposal"], receipts)
                self.assertEqual(out["verdict"], "FAIL")
                self.assertEqual(out["diffs"][0]["delta_minutes"], -60)
                self.assertEqual(out["final_preflight"], preflight)
                self.assertEqual(out["retry_evidence"], retry)

    def test_calendar_cli_does_not_load_benchmark_runtime(self):
        # Ignore imports made by other tests. Use the package under test in
        # both source mode and the wheel-only test environment.
        code = """
import contextlib
import io
import json
import sys
sys.path.insert(0, sys.argv[1])
from agentcheck.cli import main
with contextlib.redirect_stdout(io.StringIO()) as capture:
    main(['calendar', '--scenario', 'drifted'])
print(json.dumps([json.loads(capture.getvalue())['result']['verdict'],
                  sorted(name for name in sys.modules if name.startswith('agentcheck.'))]))
"""
        package_root = Path(agentcheck.__file__).resolve().parents[1]
        result = subprocess.check_output(
            [sys.executable, "-I", "-c", code, str(package_root)],
            text=True, encoding="utf8",
        )
        verdict, loaded = json.loads(result)
        self.assertEqual(verdict, "FAIL")
        for name in ("runner", "mutations", "metrics", "behavior", "calendar_experiment"):
            self.assertNotIn("agentcheck." + name, loaded)

    def test_replay_dispatches_to_benchmark_runner(self):
        with patch("agentcheck.runner.replay_case", return_value={"passed": True}) as replay:
            with contextlib.redirect_stdout(io.StringIO()) as output:
                main(["replay", "artifacts", "--case", "example", "--workspace", "workspace"])
            replay.assert_called_once_with(Path("artifacts"), "example", Path("workspace"))
            self.assertTrue(json.loads(output.getvalue())["passed"])

    def test_workspace_default_is_unchanged(self):
        with patch("agentcheck.runner.load_adapter") as adapter:
            adapter.return_value.tasks.return_value = []
            with contextlib.redirect_stdout(io.StringIO()):
                main(["inventory", "agentdojo"])
            adapter.assert_called_once_with(
                "agentdojo", Path(agentcheck.__file__).resolve().parents[2]
            )
