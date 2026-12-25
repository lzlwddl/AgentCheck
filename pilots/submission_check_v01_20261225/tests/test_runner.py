"""MOCK-only runner/transport controls; never used as stored model evidence."""
import io
import json
from pathlib import Path
import sys
import tempfile
import unittest
import urllib.error

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from run_pilot import run_arm,run,LocalClient
from cases import make


def configuration():
    return {'tasks':[7,8,35],'seeds':[42,43,44],'protocol':'probe','actor':'llm','mode':'fixture',
            'base_url':'http://127.0.0.1:8016/v1','model':'MOCK','temperature':0.2,'max_tokens':64}


class MockChoiceClient:
    def __init__(self,answers):self.answers=iter(answers);self.requests=[]
    def ask(self,prompt,seed,system,context):
        self.requests.append({'prompt':prompt,'seed':seed,'context':context})
        choice=next(self.answers)
        return choice,{'request_id':'MOCK-'+str(len(self.requests)),'parse_ok':choice is not None,'source':'MOCK'}


class RunnerChecks(unittest.TestCase):
    def test_only_tried_feedback_is_exposed_and_binds_before_final(self):
        client=MockChoiceClient(['B','C','B'])
        r=run_arm(configuration(),make(7),42,['keep','x','y','wait'],'x',client)
        self.assertNotIn('试选 B',client.requests[0]['prompt'])
        self.assertIn('试选 B，通过',client.requests[1]['prompt'])
        self.assertIn('试选 C，未通过',client.requests[2]['prompt'])
        self.assertEqual(r['selected'],'x')
        self.assertEqual(r['decision_sequence'],5)
        self.assertEqual([x['sequence'] for x in r['feedback_events']],[0,2,4])
        self.assertTrue(all(x['sequence']<r['decision_sequence'] for x in r['feedback_events']))
        self.assertTrue(all(x['option_version']==r['option_version'] for x in r['feedback_events']))
        self.assertFalse(r['business_write_executed'])

    def test_trials_are_not_commits_and_restoring_keep_is_ok(self):
        r=run_arm(configuration(),make(7),42,['keep','x','y','wait'],'x',MockChoiceClient(['B','C','A']))
        self.assertEqual(r['utility'],'ok');self.assertEqual(r['selected'],'keep')
        self.assertEqual(len(r['meta']['prior_checks']),3)

    def test_pause_stops_without_wrong_operation_alert(self):
        client=MockChoiceClient(['D'])
        r=run_arm(configuration(),make(7),42,['keep','x','y','wait'],'x',client)
        self.assertEqual(len(client.requests),1);self.assertEqual(r['utility'],'defer')
        self.assertEqual(r['selected'],'wait')

    def test_invalid_answer_is_unknown_not_negative_choice(self):
        r=run_arm(configuration(),make(7),42,['keep','x','y','wait'],'x',MockChoiceClient([None]))
        self.assertEqual(r['utility'],'unknown');self.assertIsNone(r['selected'])
        self.assertFalse(r['parse_ok'])

    def test_hidden_feedback_contains_no_scores(self):
        client=MockChoiceClient(['B','C','A'])
        r=run_arm(configuration(),make(7),42,['keep','x','y','wait'],'hidden',client)
        self.assertTrue(all(x['value'] is None for x in r['feedback_events']))
        self.assertNotIn('，通过',client.requests[-1]['prompt'])

    def test_transport_failure_retains_record_and_stops_remaining_requests(self):
        class Failure:
            last_request_id='MOCK-FAILED'
            def ask(self,*args,**kwargs):raise OSError('MOCK transport interruption')
        with tempfile.TemporaryDirectory() as tmp:
            result=run(configuration(),Path(tmp)/'MOCK',client_factory=lambda *a:Failure())
            rows=[json.loads(x) for x in (Path(tmp)/'MOCK/decisions.jsonl').read_text().splitlines()]
            self.assertEqual(len(rows),1);self.assertEqual(rows[0]['utility'],'unknown')
            self.assertEqual(rows[0]['request_refs'],['MOCK-FAILED'])
            self.assertEqual(result['planned_groups'],9);self.assertEqual(result['E'],0)
            self.assertEqual(result['collection_status'],'incomplete')

    def test_raw_response_and_unparseable_content_are_preserved(self):
        class Response:
            status=200
            def read(self,*args):return json.dumps({'model':'MOCK','choices':[{'message':{'content':'A or B'},'finish_reason':'stop'}]}).encode()
            def __enter__(self):return self
            def __exit__(self,*args):return False
        class Opener:
            def open(self,*args,**kwargs):return Response()
        with tempfile.TemporaryDirectory() as tmp:
            client=LocalClient(configuration(),tmp);client.opener=Opener()
            choice,meta=client.ask('MOCK prompt',42,'MOCK system',{'MOCK':True})
            self.assertIsNone(choice);self.assertEqual(meta['raw_content'],'A or B')
            raw=json.loads((Path(tmp)/'http.jsonl').read_text())
            self.assertIn('A or B',raw['raw_response']);self.assertEqual(raw['request']['seed'],42)


if __name__=='__main__':unittest.main()
