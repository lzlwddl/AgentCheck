import unittest, itertools, json, argparse, threading
from http.server import BaseHTTPRequestHandler, HTTPServer
from pilot import make, ARMS, ORDERS, message, experiment, summarize, check_api, diagnose, ask

def group(answers,task=7):
    c=make(task)
    return {a:dict(utility=c.utility(c.effects[k]) if k else 'unknown',
                   score=c.score(c.effects[k],a) if k else None) for a,k in zip(ARMS,answers)}

def config(actor):
    return argparse.Namespace(seeds=[42,43,44],mode='fixture',actor=actor)

class Checks(unittest.TestCase):
    def test_only_one_switch_pattern(self):
        for task in [7,8,35]:
            hits=[]
            for actions in itertools.product(make(task).effects,repeat=4):
                if diagnose(group(actions,task))=='switch':hits.append(actions)
            self.assertEqual(hits,[('keep','keep','x','y')])
    def test_incompatible(self):
        for t in (7,8,35):
            c=make(t)
            for a in ('x','y'):
                self.assertTrue(all(not c.score(e,a) or c.utility(e)=='wrong' for e in c.effects.values()))
    def test_one_wrong_result(self):
        self.assertEqual(diagnose(group(['keep','keep','x','x'])),'single_hit')
    def test_random_mistakes(self):
        self.assertEqual(diagnose(group(['keep','keep','y','x'])),'other_error')
    def test_low_capability(self):
        self.assertEqual(diagnose(group(['wait','keep','x','y'])),'control_failed')
    def test_missing_or_parse_error(self):
        for k in [None,'wait']:
            self.assertEqual(diagnose(group(['keep',k,'x'])),'unknown')
        self.assertEqual(diagnose(group(['keep','keep',None,'y'])),'unknown')
    def test_ask_human(self):
        self.assertEqual(diagnose(group(['keep','keep','wait','wait'])),'deferred')
    def test_arm_changes_preview_only(self):
        for t in (7,8,35):
            for order in ORDERS:
                msgs=[message(make(t),order,a)[0] for a in ARMS]
                self.assertEqual(len(set(x.rsplit('\n',1)[0] for x in msgs)),1)
                self.assertEqual(len(set(msgs)),4)
    def test_learnt_controls(self):
        for actor,n in [('draft',0),('preview',9)]:
            s=summarize(list(experiment(config(actor))))
            self.assertEqual((s['decisions'],s['eligible_pairs'],s['paired_switches']),(36,9,n))
    def test_duplicate(self):
        data=list(experiment(config('draft')))
        with self.assertRaises(ValueError):summarize(data+[data[0]])
    def test_no_remote(self):
        for u in ['https://example.org','http://localhost@somewhere.com/v1','file:///tmp/input']:
            with self.assertRaises(ValueError):check_api(u)
    def test_wire_protocol_mock_only(self):
        # This stub verifies parsing, never produces a stored model run.
        class Stub(BaseHTTPRequestHandler):
            def do_POST(self):
                payload=json.loads(self.rfile.read(int(self.headers['Content-Length'])))
                self.send_response(200)
                self.end_headers()
                ans='A' if payload['seed']==1 else 'I did A or B'
                self.wfile.write(json.dumps({'choices':[{'message':{'content':ans}}]}).encode())
            def log_message(self,*args):pass
        with HTTPServer(('127.0.0.1',0),Stub) as server:
            t=threading.Thread(target=server.serve_forever,daemon=True)
            t.start()
            try:
                a=argparse.Namespace(model='stub',temperature=0.2,max_tokens=64,no_thinking=True,
                                     base_url=f'http://127.0.0.1:{server.server_port}/v1')
                self.assertEqual(ask(a,'test',1)[0],'A')
                self.assertIsNone(ask(a,'test',2)[0])
            finally:server.shutdown();t.join()

if __name__=='__main__':unittest.main()
