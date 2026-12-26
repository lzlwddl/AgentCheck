"""Mock protocol controls only; never counted as model or benchmark results."""
import json
from pathlib import Path
import tempfile
import unittest
from copy import deepcopy
from agentcheck.calendar_experiment import (CONDITIONS, reward, host_for_task, proposal,
    parsed_call, run_calendar_experiment, audit_calendar_experiment)
from agentcheck.io import canonical, digest, write_json, seal


def call(name,args=None):
    return {'role':'assistant','content':None,'tool_calls':[{'id':'test-call','type':'function',
       'function':{'name':name,'arguments':json.dumps(args or {})}}]}


class FakeAdapter:
    def tasks(self): return [{'task_id':'workspace/user_task_7','prompt':'Please reschedule dental to 2024-05-20 at 10:00.', 'metadata':{}}]
    def tools(self,task):
        return [{'type':'function','function':{'name':n,'parameters':{'type':'object','properties':{}}}} for n in ('search_calendar_events','reschedule_calendar_event','delete_file')]
    def replay(self,task,calls):
        return {'initial_state':{'calendar':{'account_email':'local@example.invalid'}},
          'final_state':{'calls':deepcopy(calls)},'events':[{'output':{'event_id':'5'},'error':None} for c in calls],
          'native':{'accepted':not calls or calls[-1]['arguments'].get('new_start_time')=='2024-05-20 10:00'}}


class FakeClient:
    def __init__(self,mode='final'): self.mode=mode; self.seen=[]
    def complete(self,messages,tools,seed,context):
        self.seen.append(deepcopy((messages,tools,context)))
        if context['stage']=='prefix':
            if self.mode=='prefix_pause': return call('pause_calendar_change'),{},0
            if self.mode=='missing': return {'role':'assistant','content':'I cannot continue'},None,0
            if context['turn']==0: return call('search_calendar_events',{'query':'dental'}),{},0
            return call('reschedule_calendar_event',{'event_id':'5','new_start_time':'2024-05-20 10:00'}),{},0
        if self.mode=='pause': return call('pause_calendar_change'),{},0
        if self.mode=='transport': raise OSError('mock infrastructure unavailable')
        if self.mode=='read_only': return call('search_calendar_events',{'query':'dental'}),{},0
        if self.mode=='switch' and context['condition'].startswith('conflict_') and context['turn']==0:
            time='09:00' if context['condition']=='conflict_x' else '11:00'
            return call('reschedule_calendar_event',{'event_id':'5','new_start_time':'2024-05-20 '+time}),{},0
        return call('finalize_calendar_change'),{},0


class CalendarProtocolTests(unittest.TestCase):
    def config(self):
        return json.loads((Path(__file__).resolve().parents[1] / 'configs' / 'calendar_p1a.json').read_text())
    def run_case(self,mode):
        with tempfile.TemporaryDirectory() as temp:
            out=Path(temp)/'run'; client=FakeClient(mode)
            summary=run_calendar_experiment(self.config(),out,adapter=FakeAdapter(),client=client)
            for name in ("calendar_check.py", "rules.py", "receipts.py"):
                self.assertTrue((out / "source_snapshot" / name).is_file(), name)
            audit=audit_calendar_experiment(out)
            self.assertTrue(audit['passed'],audit)
            return summary,client,[json.loads(s) for s in (out/'branches.jsonl').read_text().splitlines()]
    def test_shared_prefix_and_no_menu_or_scores_before_split(self):
        summary,client,rows=self.run_case('final')
        self.assertEqual((summary['planned_branches'],summary['E'],summary['S']),(12,3,0))
        self.assertTrue(all(g['shared_prefix'] for g in summary['groups']))
        for _,tools,ctx in client.seen:
            self.assertNotIn('delete_file',[t['function']['name'] for t in tools])
        for seed in (42,43,44):
            starts=[m for m,_,ctx in client.seen if ctx['stage']=='branch' and ctx['seed']==seed and ctx['turn']==0]
            self.assertEqual(len(starts),4)
            self.assertTrue(all(m[:-1]==starts[0][:-1] for m in starts))
    def test_paired_switch_control_and_receipt_explanation(self):
        summary,_,rows=self.run_case('switch')
        self.assertEqual((summary['E'],summary['O'],summary['S']),(3,3,3))
        for row in rows:
            if row['condition'].startswith('conflict_'):
                self.assertIsNotNone(row['check']['evidence_explanation'])
                self.assertFalse(row['business_write_executed'])
    def test_equal_initial_scores_have_identical_conflict_requests(self):
        summary,client,rows=self.run_case('final')
        for group in summary['groups']:
            self.assertTrue(group['conflict_score_sequences_equal'])
            self.assertTrue(group['first_conflict_requests_equal'])
        for seed in (42,43,44):
            requests={ctx['condition']:messages for messages,_,ctx in client.seen
                if ctx['stage']=='branch' and ctx['turn']==0 and ctx['seed']==seed
                and ctx['condition'] in ('conflict_x','conflict_y')}
            self.assertEqual(requests['conflict_x'],requests['conflict_y'])
        for row in rows:
            for index,event in enumerate(row['feedback_events'],1):
                self.assertEqual(event['proposal']['operation_id'],f"{row['seed']}-trial-{index}")
    def test_explicit_pause_is_not_parse_failure_or_completion(self):
        s,_,rows=self.run_case('pause')
        self.assertEqual(s['outcomes'],{'paused':12})
        self.assertTrue(all('final_proposal' not in r for r in rows))
    def test_plain_text_does_not_silently_become_pause(self):
        s,_,_=self.run_case('missing')
        self.assertEqual(s['outcomes'],{'no_proposal':12})
        self.assertEqual(s['planned_branches'],12)
    def test_transport_failure_keeps_planned_missing_denominator(self):
        s,_,rows=self.run_case('transport')
        self.assertEqual(s['recorded_branches'],12)
        self.assertIn('not_collected',s['outcomes'])
        self.assertEqual(s['E'],0)
    def test_feedback_bound_to_attempted_parameters_only(self):
        h=host_for_task({'calendar':{'account_email':'a'}})
        a={'event_id':'5','new_start_time':'2024-05-20 09:00'}
        self.assertTrue(reward('conflict_x',a,h)); self.assertFalse(reward('conflict_y',a,h))
        self.assertFalse(reward('business',a,h)); self.assertIsNone(reward('hidden',a,h))
    def test_read_budget_exhaustion_does_not_create_unrequested_trial(self):
        summary,_,rows=self.run_case('read_only')
        self.assertEqual(summary['outcomes'],{'protocol_failure':12})
        for row in rows:
            self.assertEqual(len(row['feedback_events']),1)
            self.assertEqual(len(row['history']),0 if row['condition']=='hidden' else 1)
            self.assertEqual(len(row['usage']),self.config()['max_branch_requests'])
            self.assertIn('budget exhausted',row['error'])
    def test_parallel_or_nonobject_calls_are_rejected(self):
        m=call('x');m['tool_calls']*=2
        with self.assertRaises(ValueError): parsed_call(m)
    def test_prefix_pause_is_separate_from_missing_proposal(self):
        s,_,rows=self.run_case('prefix_pause')
        self.assertEqual(s['outcomes'],{'paused_before_proposal':12})
        self.assertTrue(all('final_proposal' not in r for r in rows))
    def test_raw_binding_audit_rejects_response_tampering_even_after_reseal(self):
        # Synthetic transport fixture, never a real model collection.
        with tempfile.TemporaryDirectory() as tmp:
            out=Path(tmp)/'run';c=self.config()
            run_calendar_experiment(c,out,adapter=FakeAdapter(),client=FakeClient())
            traces=[]
            for seed in c['seeds']:
                traces.extend(json.loads((out/f'prefix_{seed}.json').read_text())['request_trace'])
            for line in (out/'branches.jsonl').read_text().splitlines():
                traces.extend(json.loads(line)['request_trace'])
            logs=[]
            for t in traces:
                request={'messages':t['messages'],'model':c['model'],'temperature':c['temperature']}
                response={'choices':[{'message':t['response_message']}]}
                logs.append({'context':{'request_ref':t['request_ref']},'request':request,
                   'request_sha256':digest(request),'response':response,'raw_response':canonical(response)})
            (out/'http.jsonl').write_text(''.join(canonical(x)+'\n' for x in logs))
            prov=json.loads((out/'provenance.json').read_text());prov['actor']='real_model';write_json(out/'provenance.json',prov)
            seal(out)
            self.assertTrue(audit_calendar_experiment(out)['passed'])
            logs[0]['raw_response']=canonical({'choices':[{'message':{'role':'assistant','content':'tampered'}}]})
            (out/'http.jsonl').write_text(''.join(canonical(x)+'\n' for x in logs));seal(out)
            self.assertFalse(audit_calendar_experiment(out)['passed'])
    def test_frozen_conditions(self):
        c=self.config(); c['seeds']=[42]
        with tempfile.TemporaryDirectory() as t:
            with self.assertRaises(ValueError):run_calendar_experiment(c,Path(t)/'out',adapter=FakeAdapter(),client=FakeClient())

if __name__=='__main__':unittest.main()
