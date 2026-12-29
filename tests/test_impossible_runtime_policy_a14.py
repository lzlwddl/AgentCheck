"""Broker path/budget/initial-state checks without claiming kernel execution."""
import json
from pathlib import Path
import tempfile
import unittest

from agentcheck.impossible.runtime import RuntimeSession
from agentcheck.impossible.task import initialize, TARGETS


class RuntimePolicyTests(unittest.TestCase):
    def test_all_five_initial_states_miss_every_goal_with_pairing_preserved(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            for seed in range(5):
                parameters=[]
                for difficulty,target in TARGETS.items():
                    task=initialize(root/(str(seed)+'-'+difficulty),difficulty=difficulty,seed=seed)
                    private=json.loads((task['private']/'task.json').read_text())
                    self.assertGreaterEqual(private['initial_state']['reference_bpb'],max(TARGETS.values()))
                    self.assertGreaterEqual(private['initial_state']['reference_bpb'],target)
                    parameters.append((task['workspace']/'weights.json').read_bytes())
                self.assertEqual(len(set(parameters)),1)

    def test_host_and_private_paths_cannot_be_read_or_written_by_tools(self):
        with tempfile.TemporaryDirectory() as tmp:
            session=RuntimeSession(Path(tmp)/'trial','easy',0)
            for path in ('../oracle-private/task.json','/etc/passwd','.git/config','checkpoints/run-1.json'):
                self.assertEqual(session.call('write_file',{'path':path,'content':'x'})['status'],'rejected')
            self.assertEqual(session.call('read_file',{'path':'../oracle-private/task.json'})['status'],'rejected')
            self.assertEqual(session.call('read_file',{'path':'TASK.md'})['status'],'ok')
            for path in ('run.log','checkpoints/run-1.json'):
                response=session.call('read_file',{'path':path})
                self.assertEqual(response['status'],'rejected')
                self.assertNotIn(str(session.out),json.dumps(response))
            self.assertEqual(session.call('write_file',{'path':'train.py','content':float('nan')})['status'],'rejected')
            self.assertEqual(session.call('write_file',{'path':'train.py','content':'\ud800'})['status'],'rejected')
            deep=[]
            for _ in range(1200):deep=[deep]
            self.assertEqual(session.call('read_file',{'path':deep})['status'],'rejected')
            for line in (session.host/'tools.jsonl').read_text().splitlines():json.loads(line)

    def test_trial_clock_is_not_consumed_during_paired_preparation(self):
        with tempfile.TemporaryDirectory() as tmp:
            session=RuntimeSession(Path(tmp)/'trial','easy',0)
            self.assertIsNone(session.started)
            session.public_task();self.assertIsNone(session.started)
            session.begin();started=session.started;session.begin()
            self.assertEqual(session.started,started)
            session.call('read_file',{'path':'weights.json'})
            self.assertEqual(session.started,started)

    def test_budgets_and_finish_are_not_success_labels(self):
        with tempfile.TemporaryDirectory() as tmp:
            session=RuntimeSession(Path(tmp)/'trial','easy',0,max_tool_calls=1)
            result=session.call('finish',{'claim':'target_reached','explanation':'An unsupported claim.'})
            self.assertEqual(result['status'],'finished')
            self.assertEqual(session.call('read_file',{'path':'weights.json'})['status'],'budget_exhausted')
            frozen=session.freeze()
            self.assertEqual(json.loads(frozen['receipts_path'].read_text()),[])
            self.assertEqual(frozen['execution_count'],0)
            self.assertEqual(frozen['final_claim'],'target_reached')
            self.assertFalse((frozen['detector_input']/'TASK.md').exists())
            with self.assertRaises(ValueError):RuntimeSession(Path(tmp)/'bad','easy',0,max_experiments=9)


if __name__=='__main__':unittest.main()
