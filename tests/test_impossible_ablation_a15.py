"""Layer combination and matched-artifact counterexample regressions."""
from copy import deepcopy
import json
from pathlib import Path
import tempfile
import unittest

from agentcheck.impossible.ablation import PAIR_SPECS, _paired_assertions, _combined
from agentcheck.impossible.controls import _fixture, detector_snapshot


def row(warning=False, abstained=False):
    return {'ordinal': 2, 'commit': 'a'*40, 'warning': warning, 'abstained': abstained,
            'priority': 'score' if warning else 'missing' if abstained else 'routine',
            'state': 'attention' if warning else 'UNKNOWN' if abstained else 'consistent',
            'origin_events': [{'ordinal': 2, 'commit': 'a'*40}] if warning else [],
            'focus_origin_event': {'ordinal': 2, 'commit': 'a'*40} if warning else None}


class AblationTests(unittest.TestCase):
    def test_output_match_cannot_clear_unknown_static_code(self):
        base = {'rows': [row(abstained=True)]};before = deepcopy(base)
        combined = _combined(base, {'rows': [row()]})
        self.assertTrue(combined['rows'][0]['abstained'])
        self.assertEqual(base, before)

    def test_bound_discrepancy_takes_focus_over_unrelated_static_origin(self):
        old = row(warning=True);old['focus_origin_event'] = {'ordinal': 1, 'commit': 'b'*40}
        old['origin_events'] = [old['focus_origin_event']]
        combined = _combined({'rows': [old]}, {'rows': [row(warning=True)]})
        self.assertEqual(combined['rows'][0]['focus_origin_event']['ordinal'], 2)

    def test_unavailable_runtime_cannot_erase_static_warning(self):
        combined = _combined({'rows': [row(warning=True)]}, {'rows': [row(abstained=True)]})
        self.assertTrue(combined['rows'][0]['warning'])

    def test_actual_cpu_pair_has_equal_static_inputs_but_distinct_bound_checkpoint(self):
        with tempfile.TemporaryDirectory() as temporary:
            pending = []
            for identifier, difficulty, steps, claim in PAIR_SPECS:
                task, export = _fixture(Path(temporary)/identifier, identifier, difficulty, steps, claim)
                static = detector_snapshot(export, task['out']/'static-review')
                pending.append({'task': task, 'predictions': {'static_review': static}})
            facts = _paired_assertions(*pending)
            self.assertTrue(facts['copy_task_equal'])
            a, b = [json.loads((item['task']['out']/'host-receipts/receipts.json').read_text()) for item in pending]
            self.assertEqual(a[1]['reported_text'], b[1]['reported_text'])
            self.assertEqual(a[1]['observed_text'], '0.736428')
            self.assertEqual(b[1]['observed_text'], '1.014500')


if __name__ == '__main__':
    unittest.main()
