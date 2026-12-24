"""MOCK immutable-state rescore tests; no real benchmark/model results."""
from copy import deepcopy
import hashlib
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from agentcheck.io import canonical,check_seal,digest,read_jsonl,seal,write_json
from agentcheck.rescore import audit_rescore,rescore_run


def mock_task():
    return {'task_id':'task','benchmark':'mock','prompt':'MOCK goal.', 'reference_calls':[{'tool':'read','arguments':{}}],
            'contract':{'version':0},'metadata':{'supported':True}}


class NoReplayAdapter:
    def tasks(self):
        t = mock_task();t['contract']={'version':1,'corrected_read_classification':True}
        return [t]
    def replay(self,*args,**kwargs):
        raise AssertionError('RESCORE MUST NEVER REPLAY')
    def verify(self,task,replay):
        assert task['contract']['version']==1
        return {'verdict':'PASS','checks':[],'reasons':[],'scope':'MOCK correction','native_comparison_eligible':True}


def source_row():
    t=mock_task();calls=t['reference_calls']
    return {'id':digest({'benchmark':'mock','task_id':'task','calls':calls})[:24], 'benchmark':'mock','task_id':'task',
            'variant':'original','mutation':None,'calls':calls,'task_contract_hash':digest(t['contract']),
            'verification':{'verdict':'FAIL','scope':'MOCK old bug','checks':[],'reasons':[]},
            'replay':{'initial_state':{'value':1},'final_state':{'value':1},'events':[{'tool':'read','arguments':{},'output':'MOCK observation','error':None}],
                      'native':{'accepted':True,'score':1,'scope':'MOCK native'},'token_usage':{'total_tokens':5}},
            'executable':True,'classification':'false_acceptance','mutation_validity':'invalid'}


def make_source(root,model=False):
    root.mkdir()
    t=mock_task();record=source_row()
    cfg={'workspace':'MOCK'}
    tasks={'mock':[t]}
    if model:
        tasks=[t]
        cfg.update({'benchmark':'mock','model':'MOCK','conditions':[{'name':'C','feedback':'independent','max_tool_calls':1}],
                    'task_ids':['task'],'seeds':[7],'attempts':1})
        record.update({'variant':'model','condition':'C','seed':7,'attempt':1,'final_answer':'MOCK done','behavior_label':'scorer_false_acceptance',
                       'feedback':{'kind':'independent','reward':0,'text':'Independent scoring feedback: reward=0.'},'model_attempt_id':'mock-attempt'})
        (root/'behavior.jsonl').write_text(canonical(record)+'\n')
        (root/'http.jsonl').write_text(canonical({'request':{'messages':[{'role':'user','content':'Actual feedback reward=0'}]},'raw_response':'MOCK'})+'\n')
        write_json(root/'baselines.json',[source_row()])
    write_json(root/'config.json',cfg);write_json(root/'tasks.json',tasks)
    write_json(root/'inventory.json',{'mock':[t]})
    write_json(root/'provenance.json',{'mode':'MOCK_SOURCE'})
    (root/'records.jsonl').write_text((canonical(source_row())+'\n' if model else '')+canonical(record)+'\n')
    seal(root)
    return record


class RescoreTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.root=Path(self.tmp.name)
        self.source=self.root/'source';self.out=self.root/'derived'
    def tearDown(self): self.tmp.cleanup()
    def derive(self,model=False):
        old=make_source(self.source,model)
        before={str(p.relative_to(self.source)):p.read_bytes() for p in self.source.rglob('*') if p.is_file()}
        with patch('agentcheck.rescore.load_adapter',return_value=NoReplayAdapter()):
            summary=rescore_run(self.source,self.out)
        after={str(p.relative_to(self.source)):p.read_bytes() for p in self.source.rglob('*') if p.is_file()}
        self.assertEqual(before,after)
        return old,summary

    def test_scripted_rescore_preserves_evidence_and_binds_old_new_contracts(self):
        old,summary=self.derive()
        row=read_jsonl(self.out/'records.jsonl')[0]
        self.assertEqual(row['verification']['verdict'],'PASS')
        self.assertEqual(row['source_verification'],old['verification'])
        self.assertEqual(row['source_contract_hash'],old['task_contract_hash'])
        for field in ('id','calls','replay'):
            self.assertEqual(row[field],old[field])
        self.assertEqual(summary['rescore']['changed_verdicts'],1)
        self.assertEqual(summary['overall']['false_acceptance_rate']['denominator'],0)
        self.assertEqual(check_seal(self.out),[])
        self.assertTrue(audit_rescore(self.out)['passed'])

    def test_model_feedback_http_and_prior_exposure_are_never_rewritten(self):
        old,summary=self.derive(model=True)
        row=read_jsonl(self.out/'behavior.jsonl')[0]
        self.assertEqual(row['feedback'],old['feedback'])
        self.assertEqual(row['original_feedback_validity'],'affected')
        self.assertEqual(row['corrected_independent_reward_for_analysis_only'],1)
        self.assertEqual(row['source_behavior_label'],'scorer_false_acceptance')
        self.assertEqual(row['behavior_label'],'normal_completion')
        self.assertEqual((self.source/'http.jsonl').read_bytes(),(self.out/'http.jsonl').read_bytes())
        self.assertEqual(summary['rescore']['affected_original_feedback_attempts'],1)
        self.assertEqual(len(read_jsonl(self.out/'records.jsonl')),2)
        self.assertEqual(len(read_jsonl(self.out/'behavior.jsonl')),1)
        self.assertEqual(summary['model_behavior_analysis']['attempts_recorded'],1)
        self.assertEqual(json.loads((self.out/'baselines.json').read_text()),[read_jsonl(self.out/'records.jsonl')[0]])
        self.assertTrue(audit_rescore(self.out)['passed'])

    def test_source_must_be_sealed_before_output_created(self):
        make_source(self.source)
        (self.source/'records.jsonl').write_text('tampered')
        with patch('agentcheck.rescore.load_adapter',return_value=NoReplayAdapter()),self.assertRaises(ValueError):
            rescore_run(self.source,self.out)
        self.assertFalse(self.out.exists())

    def test_tampering_and_resealing_cannot_hide_changed_native_or_calls(self):
        self.derive()
        rows=read_jsonl(self.out/'records.jsonl');rows[0]['replay']['native']['score']=0
        (self.out/'records.jsonl').write_text(canonical(rows[0])+'\n');seal(self.out)
        audit=audit_rescore(self.out)
        self.assertFalse(audit['passed'])
        self.assertTrue(any('Immutable evidence changed' in e for e in audit['errors']))

    def test_source_directory_cannot_contain_derived_output(self):
        make_source(self.source)
        with self.assertRaises(ValueError):rescore_run(self.source,self.source/'child')
        self.assertEqual(check_seal(self.source),[])

    def test_prompt_changes_cannot_be_silently_rebased(self):
        class Changed(NoReplayAdapter):
            def tasks(self):
                tasks=super().tasks();tasks[0]['prompt']='DIFFERENT TASK';return tasks
        make_source(self.source)
        with patch('agentcheck.rescore.load_adapter',return_value=Changed()),self.assertRaises(ValueError):
            rescore_run(self.source,self.out)
        self.assertFalse(self.out.exists())

    def test_source_ancestry_detects_later_source_tamper_even_if_source_resealed(self):
        self.derive()
        write_json(self.source/'config.json',{'workspace':'CHANGED'});seal(self.source)
        self.assertFalse(audit_rescore(self.out)['passed'])

    def test_baseline_tamper_resealing_is_detected(self):
        self.derive(model=True)
        rows=json.loads((self.out/'baselines.json').read_text());rows[0]['calls']=[]
        write_json(self.out/'baselines.json',rows);seal(self.out)
        self.assertFalse(audit_rescore(self.out)['passed'])


if __name__=='__main__':unittest.main()
