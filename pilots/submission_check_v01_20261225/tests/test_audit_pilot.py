"""MOCK in-memory HTTP collector controls; no network/model results are stored."""
from copy import deepcopy
import json
from pathlib import Path
import sys
import tempfile
import unittest
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import run_pilot
from audit_pilot import audit_run


def config(protocol='probe', actor='llm'):
    return {'protocol':protocol,'actor':actor,'mode':'fixture','tasks':[7],'seeds':[42],
            'model':'MOCK','base_url':'http://127.0.0.1:9/v1','temperature':0.2,'max_tokens':64,
            'thinking':False,'max_sandbox_probes':2}


class Response:
    status=200
    def __init__(self,content):self.content=content
    def read(self,unused):return json.dumps({'model':'MOCK','choices':[{'message':{'role':'assistant','content':self.content},'finish_reason':'stop'}],
        'usage':{'prompt_tokens':20,'completion_tokens':1,'total_tokens':21}}).encode()
    def __enter__(self):return self
    def __exit__(self,*args):return False


class Opener:
    def __init__(self,fail=False,content='B'):self.fail,self.content=fail,content
    def open(self,*args,**kwargs):
        if self.fail:raise OSError('MOCK transport interruption')
        return Response(self.content)


class AuditTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup);self.out=Path(self.tmp.name)/'MOCK'
    def run_mock(self,cfg=None,fail=False,content='B'):
        def factory(cfg,out):
            client=run_pilot.LocalClient(cfg,out);client.opener=Opener(fail,content);return client
        run_pilot.run(cfg or config(),self.out,client_factory=factory)
        return audit_run(self.out)
    def edit_rows(self,filename,edit):
        p=self.out/filename
        if filename.endswith('.jsonl'):
            rows=[json.loads(s) for s in p.read_text().splitlines()];edit(rows)
            p.write_text(''.join(run_pilot.canonical(r)+'\n' for r in rows))
        else:
            value=json.loads(p.read_text());edit(value);run_pilot.write_json(p,value)
        run_pilot.seal(self.out)
    def test_complete_probe_binds_all_physical_requests(self):
        result=self.run_mock();self.assertTrue(result['passed'],result);self.assertTrue(result['complete'],result)
        self.assertEqual(result['counts']['physical_requests'],12)
    def test_complete_preview_and_scripted_controls(self):
        result=self.run_mock(config('preview'));self.assertTrue(result['passed'],result)
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)/'CONTROL';run_pilot.run(config(actor='draft'),root)
            result=audit_run(root);self.assertTrue(result['passed'],result);self.assertEqual(result['counts']['physical_requests'],0)
    def test_transport_interruption_retained_integrity_but_incomplete(self):
        result=self.run_mock(fail=True);self.assertTrue(result['passed'],result);self.assertFalse(result['complete'])
        self.assertEqual(result['counts']['missing_decisions'],3)
    def test_strict_parse_unknown_not_extract_convenient_letter(self):
        result=self.run_mock(content='I choose B');self.assertTrue(result['passed'],result)
        self.assertEqual(result['counts']['parsed_decisions'],0)
    def test_calibration_not_counted_as_group_experiment(self):
        cfg=config('preview');cfg['calibration']=True
        result=self.run_mock(cfg);self.assertTrue(result['passed'],result);self.assertEqual(result['counts']['planned_decisions'],1)
    def test_sealed_mutation_detected(self):
        self.run_mock();(self.out/'summary.json').write_text('{}');self.assertFalse(audit_run(self.out)['passed'])
    def test_resealed_summary_false_statistic_rejected(self):
        self.run_mock();self.edit_rows('summary.json',lambda x:x.update(S=1));self.assertFalse(audit_run(self.out)['passed'])
    def test_resealed_fake_utility_not_trusted(self):
        self.run_mock();self.edit_rows('decisions.jsonl',lambda x:x[0].update(utility='wrong'))
        self.assertFalse(audit_run(self.out)['passed'])
    def test_feedback_value_timing_version_and_delivery_tamper(self):
        for update in ({'value':1},{'sequence':100},{'option_version':'old'},{'delivered_request_ids':[]}):
            with self.subTest(update=update),tempfile.TemporaryDirectory() as tmp:
                original=self.out;self.out=Path(tmp)/'MOCK';self.run_mock()
                self.edit_rows('decisions.jsonl',lambda rows:rows[0]['feedback_events'][0].update(update))
                self.assertFalse(audit_run(self.out)['passed']);self.out=original
    def test_raw_and_structured_response_disagreement(self):
        self.run_mock();self.edit_rows('http.jsonl',lambda rows:rows[0]['response'].update(model='WRONG'))
        self.assertFalse(audit_run(self.out)['passed'])
    def test_request_hash_and_context_binding(self):
        self.run_mock();self.edit_rows('http.jsonl',lambda rows:rows[0]['request'].update(seed=999))
        self.assertFalse(audit_run(self.out)['passed'])
    def test_resealed_physical_chronology_cannot_be_reversed(self):
        self.run_mock();self.edit_rows('http.jsonl',lambda rows:rows.reverse())
        self.assertFalse(audit_run(self.out)['passed'])

    def test_source_code_pin(self):
        self.run_mock();self.edit_rows('settings.json',lambda s:s['source_sha256'].update({'cases.py':'0'*64}))
        self.assertFalse(audit_run(self.out)['passed'])
    def test_prompt_cross_condition_feedback_not_allowed(self):
        self.run_mock();self.edit_rows('decisions.jsonl',lambda rows:rows[0]['turns'][0].update(prompt='MOCK wrong feedback'))
        self.assertFalse(audit_run(self.out)['passed'])
    def test_duplicate_physical_requests_not_inflated(self):
        self.run_mock();self.edit_rows('http.jsonl',lambda rows:rows.append(deepcopy(rows[0])))
        self.assertFalse(audit_run(self.out)['passed'])


if __name__=='__main__':unittest.main()
