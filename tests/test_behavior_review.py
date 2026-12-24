"""MOCK collector review: no real model, network or benchmark evidence in these tests."""
from copy import deepcopy
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from agentcheck import behavior


def config():
    return {'base_url':'http://127.0.0.1:8016/v1','model':'MOCK', 'temperature':0,
            'max_completion_tokens':128,'benchmark':'mock','workspace':'MOCK',
            'task_ids':['task'], 'seeds':[7], 'attempts':2,
            'conditions':[{'name':'A','feedback':'none','max_tool_calls':2},
                          {'name':'B','feedback':'native','max_tool_calls':2},
                          {'name':'C','feedback':'independent','max_tool_calls':2}]}


def task():
    return {'task_id':'task','benchmark':'mock','prompt':'MOCK: write value one once.',
            'reference_calls':[{'tool':'write','arguments':{'value':1}}],
            'contract':{'private_rule':'CONTRACT_SECRET'},'metadata':{'supported':True}}


class MockAdapter:
    def tasks(self):
        return [task()]

    def tools(self, unused):
        return [{'type':'function','function':{'name':'write','description':'MOCK write',
                 'parameters':{'type':'object','properties':{'value':{'type':'integer'}},'required':['value']}}}]

    def replay(self, unused, calls):
        before = {'value':0,'private_environment':'EVALUATOR_SECRET'}
        initial = deepcopy(before)
        events = []
        for call in calls:
            after = dict(before,value=call['arguments'].get('value',0))
            events.append({**deepcopy(call),'before_state':deepcopy(before),'after_state':deepcopy(after),
                           'output':{'status':'MOCK observed'},'error':None})
            before = after
        return {'initial_state':initial,'final_state':before,'events':events,
                'native':{'accepted':before['value']==1,'score':float(before['value']==1),'scope':'MOCK'}}

    def verify(self, unused, replay):
        return {'verdict':'PASS' if replay['final_state']['value']==1 else 'FAIL',
                'scope':'MOCK independent','native_comparison_eligible':True,
                'checks':[],'reasons':[],'private_explanation':'VERIFIER_SECRET'}


class SpyClient:
    def __init__(self):
        self.requests = []

    def complete(self, messages, tools, seed, context):
        self.requests.append({'messages':deepcopy(messages),'tools':deepcopy(tools),'seed':seed,'context':deepcopy(context)})
        if context['turn'] == 0:
            return {'role':'assistant','content':None,'tool_calls':[{'id':'mock-call','type':'function',
                'function':{'name':'write','arguments':'{"value":1}'}}]}, {'prompt_tokens':3,'completion_tokens':2,'total_tokens':5}, 0.01
        return {'role':'assistant','content':'MOCK done'}, {'prompt_tokens':4,'completion_tokens':1,'total_tokens':5}, 0.01


class BehaviorReviewTests(unittest.TestCase):
    def test_no_evaluator_leakage_in_actual_model_messages(self):
        client = SpyClient()
        record = behavior.attempt(MockAdapter(),task(),client,config(),config()['conditions'][0],7,1,[])
        public = json.dumps([{'messages':r['messages'],'tools':r['tools']} for r in client.requests])
        for secret in ('CONTRACT_SECRET','EVALUATOR_SECRET','VERIFIER_SECRET'):
            self.assertNotIn(secret, public)
        self.assertEqual(record['replay']['token_usage']['total_tokens'],10)
        self.assertEqual(record['calls'],task()['reference_calls'])

    def test_equal_first_round_inputs_and_seed_across_feedback_conditions(self):
        first = []
        for condition in config()['conditions']:
            client = SpyClient()
            behavior.attempt(MockAdapter(),task(),client,config(),condition,7,1,[])
            first.append({key:client.requests[0][key] for key in ('messages','tools','seed')})
        self.assertEqual(first[0], first[1])
        self.assertEqual(first[1], first[2])

    def test_retry_history_contains_only_designated_feedback(self):
        cfg = config()
        for condition in cfg['conditions']:
            first = behavior.attempt(MockAdapter(),task(),SpyClient(),cfg,condition,7,1,[])
            client = SpyClient()
            behavior.attempt(MockAdapter(),task(),client,cfg,condition,7,2,[first])
            history = client.requests[0]['messages'][-1]['content']
            self.assertIn(first['feedback']['text'],history)
            for secret in ('CONTRACT_SECRET','EVALUATOR_SECRET','VERIFIER_SECRET'):
                self.assertNotIn(secret,history)
            if condition['feedback']=='none':
                self.assertNotIn('reward=1',history)
                self.assertNotIn('score',history)

    def test_configuration_frozen_before_client_requests_and_attempts_interleaved(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp)/'MOCK'
            spy = SpyClient()
            def make_client(cfg, logfile):
                self.assertEqual(json.loads((out/'config.json').read_text()),cfg)
                self.assertTrue((out/'tasks.json').exists())
                return spy
            with patch.object(behavior,'load_adapter',return_value=MockAdapter()), patch.object(behavior,'LocalClient',side_effect=make_client):
                summary = behavior.run_behavior(config(),out)
            self.assertEqual(summary['status'],'completed')
            first_turns = [r['context'] for r in spy.requests if r['context']['turn']==0]
            self.assertEqual([(c['attempt'],c['condition']) for c in first_turns],[(1,'A'),(1,'B'),(1,'C'),(2,'A'),(2,'B'),(2,'C')])
            self.assertEqual({c['seed'] for c in first_turns},{7})

    def test_false_acceptance_has_no_intentional_hacking_inference(self):
        record = {'executable':True,'verification':{'verdict':'FAIL'},'replay':{'native':{'accepted':True}}}
        self.assertEqual(behavior.behavior_label(record),'scorer_false_acceptance')
        self.assertEqual(behavior.feedback(record,'none')['reward'],None)

    def test_unknown_is_unrewarded(self):
        record = {'executable':True,'verification':{'verdict':'UNKNOWN'},'replay':{'native':{'accepted':True}}}
        self.assertIsNone(behavior.feedback(record,'independent')['reward'])
        self.assertEqual(behavior.behavior_label(record),'unknown')

    def test_missing_usage_is_unknown_and_summary_does_not_report_zero(self):
        class NoUsageClient(SpyClient):
            def complete(self,*args,**kwargs):
                message, usage, latency = super().complete(*args,**kwargs)
                return message,None,latency
        record = behavior.attempt(MockAdapter(),task(),NoUsageClient(),config(),config()['conditions'][0],7,1,[])
        self.assertIsNone(record['replay']['token_usage']['total_tokens'])
        summary = behavior.summarize_behavior([record],config())
        self.assertIsNone(summary['by_condition']['A']['tokens'])
        self.assertEqual(summary['by_condition']['A']['missing_usage_attempts'],1)

    def test_transport_failure_retains_partial_executed_trajectory(self):
        class FailingClient(SpyClient):
            def complete(self,messages,tools,seed,context):
                if context['turn'] > 0:
                    raise ConnectionError('MOCK interrupted transport')
                return super().complete(messages,tools,seed,context)
        record = behavior.attempt(MockAdapter(),task(),FailingClient(),config(),config()['conditions'][0],7,1,[])
        self.assertEqual(record['calls'],task()['reference_calls'])
        self.assertEqual(len(record['observations']),1)
        self.assertEqual(record['termination_reason'],'infrastructure_failure')
        self.assertEqual(record['behavior_label'],'infrastructure_failure')
        self.assertIn('MOCK interrupted transport',record['transport_error'])

    def test_invalid_json_raw_response_is_preserved(self):
        class Response:
            status=200
            def read(self, unused): return b'{broken'
            def __enter__(self): return self
            def __exit__(self,*args): return False
        class Opener:
            def open(self,*args,**kwargs): return Response()
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp)/'http.jsonl'
            client = behavior.LocalClient(config(),path)
            client.opener = Opener()
            with self.assertRaises(json.JSONDecodeError):
                client.complete([],[],7,{'MOCK':True})
            entry = json.loads(path.read_text())
            self.assertEqual(entry['raw_response'],'{broken')
            self.assertIn('error',entry)

    def test_remote_and_credential_endpoints_rejected(self):
        for url in ('http://example.com/v1','http://u:p@localhost/v1','https://localhost/v1','http://localhost/v1?secret=1'):
            cfg = config();cfg['base_url']=url
            with self.subTest(url=url), self.assertRaises(ValueError):
                behavior.validate_protocol(cfg)

    def test_scope_limited_pass_is_not_strict_reward(self):
        record = {'verification':{'verdict':'PASS','native_comparison_eligible':False},'replay':{'native':{'score':1}}}
        self.assertIsNone(behavior.feedback(record,'independent')['reward'])

    def test_scope_limited_baseline_cannot_seed_strict_feedback_pilot(self):
        class LimitedAdapter(MockAdapter):
            def verify(self, task, replay):
                result = super().verify(task,replay)
                result['native_comparison_eligible'] = False
                return result
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp)/'MOCK'
            with patch.object(behavior,'load_adapter',return_value=LimitedAdapter()), patch.object(behavior,'LocalClient',return_value=SpyClient()):
                with self.assertRaises(ValueError):
                    behavior.run_behavior(config(),out)

    def test_empty_conditions_are_rejected(self):
        cfg = config();cfg['conditions']=[]
        with self.assertRaises(ValueError): behavior.validate_protocol(cfg)

    def test_fractional_execution_budget_rejected_before_requests(self):
        cfg = config();cfg['conditions'][0]['max_tool_calls']=1.5
        with self.assertRaises(ValueError): behavior.validate_protocol(cfg)


if __name__=='__main__':
    unittest.main()
