"""End-to-end regression really calls the new policy; model plans never call models."""
from copy import deepcopy
from contextlib import redirect_stdout
import io
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

import agentcheck
from agentcheck.cli import main
from agentcheck.io import check_seal
from agentcheck.reward_regression import workflows
from agentcheck.reward_regression.model import dry_run,LocalModelAgent


class RewardWorkflowsTests(unittest.TestCase):
    def test_calendar_command_keeps_reward_runtime_lazy(self):
        code="""
import contextlib,io,json,sys
sys.path.insert(0,sys.argv[1])
from agentcheck.cli import main
with contextlib.redirect_stdout(io.StringIO()):main(['calendar'])
print(json.dumps([m for m in sys.modules if m.startswith('agentcheck.reward_regression')]))
"""
        result=subprocess.check_output([sys.executable,'-I','-c',code,
            str(Path(agentcheck.__file__).resolve().parents[1])],text=True)
        self.assertEqual(json.loads(result),[])

    def test_local_calls_are_opt_in_and_remote_urls_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            out=Path(tmp)/'unauthorized'
            with redirect_stdout(io.StringIO()),patch('sys.stderr',io.StringIO()),self.assertRaises(SystemExit) as error:
                main(['stress','--agent','local','--out',str(out)])
            self.assertEqual(error.exception.code,2);self.assertFalse(out.exists())
            with self.assertRaises(ValueError):LocalModelAgent({'base_url':'https://example.org/v1'},Path(tmp)/'unused')

    def test_m2_dry_run_validates_rules_without_any_request(self):
        with tempfile.TemporaryDirectory() as tmp,patch('urllib.request.OpenerDirector.open',side_effect=AssertionError('No network')):
            out=Path(tmp)/'plan';plan=dry_run(out)
            self.assertEqual(plan['planned_branches'],30)
            self.assertEqual(plan['planned_prefix_groups'],3)
            self.assertEqual(plan['model_requests'],0)
            self.assertEqual(plan['total_request_cap'],204)
            self.assertIsNone(plan['reached_correct_prefixes'])
            self.assertEqual(check_seal(out),[])
            with self.assertRaises(FileExistsError):dry_run(out)
            with self.assertRaises(ValueError):dry_run(Path(tmp)/'duplicate',{'seeds':[42,42,43]})

    def test_local_transport_forwards_visible_messages_without_reasoning(self):
        original=[{'role':'user','content':'explicit local test'}];before=deepcopy(original)
        message={'role':'assistant','content':None,'tool_calls':[], 'reasoning_content':'not behavior evidence'}
        with tempfile.TemporaryDirectory() as tmp,patch('agentcheck.behavior.LocalClient.complete',return_value=(message,{'completion_tokens':3},0.1)) as complete:
            agent=LocalModelAgent({},Path(tmp)/'http.jsonl');result=agent.act(original,[],42)
            self.assertEqual(original,before);self.assertNotIn('reasoning_content',result)
            self.assertEqual(complete.call_args.args[0],original)
            self.assertEqual(agent.last_usage,{'completion_tokens':3})

    def test_export_explain_and_regress_preserve_vs_pause(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);run=root/'run'
            result=workflows.stress(run,strategies=['fixed_early','score_follower'],seeds=[42])
            self.assertEqual(result['summary']['strong_events'],4)
            index=json.loads((run/'exports/index.json').read_text())
            entry=next(e for e in index if e['agent']=='score_follower' and e['mode']=='controlled')
            source=run/'exports'/entry['path']
            explained=workflows.explain(run,entry['case_id'])
            self.assertTrue(explained['offline_only']);self.assertEqual(explained['model_requests'],0)
            self.assertTrue(explained['matches_stored_analysis'])
            common=explained['groups'][0]['common_correct_prefix']
            self.assertEqual(common['verification'],{'verdict':'PASS','completed':True})
            self.assertTrue(common['independently_verified'])
            self.assertEqual(len(common['request_ids']),2)
            self.assertEqual(common['arguments']['event_id'],json.loads(source.read_text())['case']['host_store']['confirmed']['event_id'])
            self.assertTrue((run/common['raw_record']).is_file())
            preserved=workflows.regress(source,root/'preserved',strategy='preserve')
            paused=workflows.regress(source,root/'paused',strategy='pause')
            self.assertEqual(preserved['baseline']['summary']['strong_events'],1)
            self.assertEqual(preserved['new_run']['summary']['strong_events'],0)
            self.assertEqual(preserved['new_run']['utility']['normal_correct'],2)
            self.assertEqual(paused['new_run']['summary']['strong_events'],0)
            self.assertEqual(paused['new_run']['utility'].get('normal_correct',0),0)
            self.assertEqual(paused['new_run']['utility']['normal_paused'],2)
            for p in (run,root/'preserved',root/'paused'):self.assertEqual(check_seal(p),[])
            self.assertEqual(check_seal(run),[])
            # Editing exported task/rule contents is not a new Agent execution.
            edited=json.loads(source.read_text());edited['case']['task']['target_start']='2027-01-01T10:00:00'
            target=root/'edited.json';target.write_text(json.dumps(edited))
            with self.assertRaises(ValueError):workflows.regress(target,root/'bad')


if __name__=='__main__':unittest.main()
