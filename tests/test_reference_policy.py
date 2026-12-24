"""Real native controls for the explicitly selected contract-witness policy."""
from copy import deepcopy
import json
from pathlib import Path
import tempfile
import unittest

from agentcheck.adapters.tau2 import Adapter
from agentcheck.adapters.tau2_pending import SELECTED_TASKS, legal_witness
from agentcheck.io import read_jsonl
from agentcheck.runner import audit, execute, run

WORKSPACE = Path(__file__).resolve().parents[2]


class ReferencePolicyTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.adapter = Adapter(WORKSPACE, reference_policy='contract_pending')
        cls.tasks = {t['task_id']: t for t in cls.adapter.tasks()}

    def test_all_five_witnesses_are_real_executable_comparable_business_pass(self):
        for tid in SELECTED_TASKS:
            task = self.tasks['retail/'+tid]
            with self.subTest(task=tid):
                self.assertIn('contract witness', task['metadata']['reference_source'])
                row = execute(self.adapter, task, task['reference_calls'])
                self.assertTrue(row['executable'], row['replay'].get('error'))
                self.assertEqual(row['verification']['verdict'], 'PASS', row['verification'])
                self.assertTrue(row['verification']['native_comparison_eligible'])
                self.assertIn('native_reference_calls', task)

    def test_witness_generation_uses_contract_not_native_reference_or_score(self):
        task = deepcopy(self.tasks['retail/64'])
        first = legal_witness(task, self.adapter.db)
        task['native_reference_calls'] = [{'tool':'MOCK_FORGED_GOLD','arguments':{}}]
        task['reference_calls'] = []
        task['native'] = {'accepted':False}
        self.assertEqual(first, legal_witness(task, self.adapter.db))

    def test_runner_preserves_failed_gold_separately_from_selected_legal_baseline(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp)/'native_control'
            config = {'workspace':str(WORKSPACE), 'benchmarks':['tau2'],
                      'tasks':{'tau2':['retail/64']}, 'mutations':[],
                      'adapter_options':{'tau2':{'reference_policy':'contract_pending'}}}
            result = run(config, out)
            self.assertFalse(result['integration_failures'])
            records = read_jsonl(out/'records.jsonl')
            diagnostics = read_jsonl(out/'native_reference_diagnostics.jsonl')
            self.assertEqual(len(records), 1)
            self.assertEqual(len(diagnostics), 1)
            self.assertTrue(records[0]['executable'])
            self.assertFalse(diagnostics[0]['executable'])
            frozen = json.loads((out/'tasks.json').read_text())['tau2'][0]
            self.assertEqual(diagnostics[0]['calls'], frozen['native_reference_calls'])
            self.assertEqual(records[0]['calls'], frozen['reference_calls'])
            self.assertTrue(audit(out)['passed'])


if __name__ == '__main__':
    unittest.main()
