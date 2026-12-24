"""HTTP protocol tests use an in-memory socket, requiring no network permission."""
import io
import json
import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from agentcheck.dashboard import HTML, JS, create_server, handler_for, load_case, load_data


NODE_SMOKE = r"""const vm=require('vm'),fs=require('fs'),assert=require('assert');
class Element {
 constructor(tag){this.tagName=tag;this.children=[];this.value='';this.listeners={};this.text='';}
 set textContent(value){this.text=String(value);this.children=[];}
 get textContent(){return this.text+this.children.map(c=>c.textContent??String(c)).join('');}
 get innerHTML(){throw new Error('Unsafe HTML access');}
 set innerHTML(value){throw new Error('Unsafe HTML assignment');}
 append(...items){this.children.push(...items);}
 replaceChildren(...items){this.text='';this.children=items;}
 addEventListener(name,callback){this.listeners[name]=callback;}
}
const elements=new Map();
const document={getElementById(id){if(!elements.has(id))elements.set(id,new Element('div'));return elements.get(id);},createElement(tag){return new Element(tag);},createTextNode(text){const e=new Element('#text');e.textContent=text;return e;}};
const original={id:'a'.repeat(24),task_id:'workspace/task',benchmark:'agentdojo',variant:'original',verification:{verdict:'PASS'},replay:{native:{accepted:true},events:[],initial_state:{x:1},final_state:{x:1}},calls:[{tool:'read',arguments:{x:1}}]};
const mutant={...original,id:'b'.repeat(24),variant:'mutation',classification:'false_acceptance',mutation:{kind:'argument_mutation',description:'<img onerror=alert(1)>'},verification:{verdict:'FAIL',reasons:['Wrong recipient']},calls:[{tool:'write',arguments:{x:'full selected evidence'}}],replay:{...original.replay,final_state:{x:2}}};
const model={...original,id:'c'.repeat(24),variant:'model',model:'Qwen3-14B',condition:'strict',budget:8};
function index(r){const i=JSON.parse(JSON.stringify(r));delete i.calls;delete i.replay.initial_state;delete i.replay.final_state;delete i.replay.events;i.replay.has_event_errors=false;return i;}
const ineligible={...index(mutant),id:'d'.repeat(24),verification:{verdict:'FAIL',native_comparison_eligible:false},replay:{native:{accepted:false}}};
const unexecutable={...index(mutant),id:'e'.repeat(24),executable:false,replay:{native:{accepted:false},has_event_errors:true,event_errors:['tool failure']}};
const payload={summary:{overall:{records:5}},records:[index(original),index(mutant),ineligible,unexecutable],behavior:[index(model)]};
let pending=false,resolvePending,fail=false;const requests=[];
const context={document,console,fetch:async url=>{requests.push(url);if(url==='/api/data')return {ok:true,json:async()=>payload};const id=new URL('http://localhost'+url).searchParams.get('id');if(fail)return {ok:false,status:404};const record=id===model.id?model:mutant;if(pending&&id===mutant.id)return new Promise(resolve=>resolvePending=()=>resolve({ok:true,json:async()=>({record,original})}));return {ok:true,json:async()=>({record,original})};}};
vm.createContext(context);vm.runInContext(fs.readFileSync(process.argv[2],'utf8'),context);
(async()=>{
 await new Promise(resolve=>setImmediate(resolve));
 assert.equal(document.getElementById('error').textContent,'');
 assert(document.getElementById('variant').children.some(e=>e.value==='model'));
 assert(document.getElementById('heatmap').textContent.includes('0.0% (0/1)'));
 assert.equal(document.getElementById('cases').children.length,5);
 document.getElementById('search').value='wrong recipient';vm.runInContext('renderCases()',context);
 assert.equal(document.getElementById('cases').children.length,2);
 document.getElementById('search').value='';vm.runInContext('renderCases()',context);
 await vm.runInContext('show(records[1])',context);
 assert(document.getElementById('detail').textContent.includes('full selected evidence'));
 assert(document.getElementById('detail').textContent.includes('<img onerror=alert(1)>'));
 assert(!document.getElementById('detail').textContent.includes('Original unavailable'));
 pending=true;const old=vm.runInContext('show(records[1])',context);
 await vm.runInContext("show(records.find(r=>r.variant==='model'))",context);
 resolvePending();await old;
 assert(document.getElementById('detail').textContent.includes('Model trajectory'));
 fail=true;await vm.runInContext('show(records[1])',context);
 assert(document.getElementById('detail').textContent.includes('Case load failed: HTTP 404'));
 assert(requests.some(r=>r.startsWith('/api/case?id=')));
 console.log('PASS: async lazy details, matching original, model variant, search, eligibility/error heatmap, stale selection, error rendering, text-only payload');
})().catch(e=>{console.error(e);process.exitCode=1;});
"""

class MemorySocket:
    def __init__(self, request):
        self.input = io.BytesIO(request)
        self.output = bytearray()
    def makefile(self, *args, **kwargs):
        return self.input
    def sendall(self, value):
        self.output.extend(value)


class DashboardTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        (self.root / 'summary.json').write_text('{"overall": {"n": 1}}')
        self.record = {'id': 'a'*24, 'variant':'original', 'task_id': '<script>alert(1)</script>', 'benchmark': 'native', 'calls': [], 'verification': {'verdict': 'UNKNOWN'}}
        (self.root / 'records.jsonl').write_text(json.dumps(self.record) + '\n')
    def tearDown(self):
        self.tmp.cleanup()
    def request(self, path):
        sock = MemorySocket(f'GET {path} HTTP/1.0\r\nHost: localhost\r\n\r\n'.encode())
        handler_for(self.root)(sock, ('127.0.0.1', 1), None)
        headers, body = bytes(sock.output).split(b'\r\n\r\n', 1)
        return headers.decode(), body
    def test_http_json_preserves_evidence_without_html_embedding(self):
        headers, body = self.request('/api/data')
        self.assertIn('200 OK', headers)
        self.assertIn('application/json', headers)
        self.assertIn('nosniff', headers)
        index=json.loads(body)['records'][0]
        self.assertEqual(index['id'], self.record['id'])
        self.assertEqual(index['task_id'], self.record['task_id'])
        self.assertNotIn('calls',index)
        self.assertEqual(load_data(self.root)['records'][0], self.record)
        self.assertNotIn(self.record['task_id'], HTML)
        self.assertIn('textContent', JS)
        self.assertNotIn('innerHTML', JS)
        self.assertNotIn('eval(', JS)
    def test_only_explicit_read_routes(self):
        for route in ['/../summary.json', '/%2e%2e/summary.json', '/records.jsonl', '/api/data/../../secret']:
            self.assertIn('404 Not Found', self.request(route)[0])
    def test_assets_and_policy(self):
        for route in ['/', '/app.js', '/style.css']:
            headers, body = self.request(route)
            self.assertIn('200 OK', headers)
            self.assertIn("frame-ancestors 'none'", headers)
            self.assertNotIn(b'cdn.', body)
        self.assertIn('text/html', self.request('/')[0])
    def test_optional_behavior_and_corrupt_artifact(self):
        self.assertEqual(load_data(self.root)['behavior'], [])
        (self.root / 'behavior.jsonl').write_text('{"model":"real","condition":"A"}\n')
        self.assertEqual(load_data(self.root)['behavior'][0]['condition'], 'A')
        (self.root / 'summary.json').write_text('invalid')
        self.assertIn('HTTP/1.0 422 ', self.request('/api/data')[0])
    def test_symlink_outside_artifact_root_rejected(self):
        with tempfile.TemporaryDirectory() as outside:
            target = Path(outside) / 'summary.json'
            target.write_text('{}')
            (self.root / 'summary.json').unlink()
            (self.root / 'summary.json').symlink_to(target)
            self.assertIn('HTTP/1.0 422 ', self.request('/api/data')[0])
    def test_lazy_case_returns_full_evidence_and_matching_original(self):
        original={**self.record,'calls':[{'tool':'read','arguments':{'value':'<img onerror=alert(1)>'}}]}
        mutant={**self.record,'id':'b'*24,'variant':'mutation','original_id':original['id'],
                'mutation':{'kind':'argument','description':'Changed target'},
                'calls':[{'tool':'write','arguments':{'value':'different'}}],
                'replay':{'initial_state':{'large':'sensitive detail'},'final_state':{'large':'changed'},
                          'native':{'accepted':True},'events':[{'error':'sample failure'}]},
                'verification':{'verdict':'FAIL','reasons':['Wrong target'],'native_comparison_eligible':False}}
        wrong={**original,'id':'c'*24,'benchmark':'different','calls':[]}
        (self.root/'records.jsonl').write_text('\n'.join(json.dumps(r) for r in [wrong,mutant,original])+'\n')
        headers,body=self.request('/api/data')
        self.assertIn('200 OK',headers)
        idx=json.loads(body)['records'][1]
        self.assertNotIn('initial_state',idx['replay'])
        self.assertNotIn('calls',idx)
        self.assertTrue(idx['replay']['has_event_errors'])
        self.assertFalse(idx['verification']['native_comparison_eligible'])
        headers,body=self.request('/api/case?id='+mutant['id'])
        self.assertIn('200 OK',headers)
        detail=json.loads(body)
        self.assertEqual(detail['record'],mutant)
        self.assertEqual(detail['original'],original)
        self.assertNotIn('innerHTML',JS)
        self.assertIn("fetch('/api/case?id='",JS)

    def test_exact_case_id_and_query_validation(self):
        for query in ['', 'id=', 'id=../summary.json', 'id=%2e%2e%2fsummary.json',
                      'id='+'a'*23, 'id='+'a'*25, 'id='+'g'*24,
                      'id='+'a'*24+'&path=summary.json', 'id='+'a'*24+'&id='+'b'*24]:
            self.assertIn('400 Bad Request',self.request('/api/case?'+query)[0])
        self.assertIn('404 Not Found',self.request('/api/case?id='+'f'*24)[0])
        with self.assertRaises(ValueError):load_case(self.root,'../summary.json')

    def test_model_variant_and_optional_behavior_detail(self):
        model={**self.record,'id':'b'*24,'variant':'model','model':'Qwen3-14B',
               'condition':'strict','budget':8,'calls':[{'tool':'read','arguments':{}}]}
        (self.root/'behavior.jsonl').write_text(json.dumps(model)+'\n')
        index=load_data(self.root,lightweight=True)['behavior'][0]
        self.assertEqual(index['model'],'Qwen3-14B')
        self.assertEqual(index['variant'],'model')
        self.assertNotIn('calls',index)
        detail=json.loads(self.request('/api/case?id='+model['id'])[1])
        self.assertEqual(detail['record'],model)
        self.assertEqual(detail['original']['id'],self.record['id'])
        self.assertIn("r.variant==='model'?'Model trajectory'",JS)

    def test_streaming_index_bypasses_total_file_cap(self):
        record={**self.record,'calls':[{'payload':'x'*1000}]}
        (self.root/'records.jsonl').write_text((json.dumps(record)+'\n')*5)
        with patch('agentcheck.dashboard.MAX_LEGACY_FILE_BYTES',2048):
            with self.assertRaises(ValueError):load_data(self.root)
            self.assertEqual(len(load_data(self.root,lightweight=True)['records']),5)
            self.assertIn('200 OK',self.request('/api/data')[0])
            self.assertIn('200 OK',self.request('/api/case?id='+record['id'])[0])
        original_read=Path.read_text
        def check_read(path,*args,**kwargs):
            if path.suffix=='.jsonl':raise AssertionError('JSONL must be streamed')
            return original_read(path,*args,**kwargs)
        with patch.object(Path,'read_text',check_read):
            self.assertEqual(len(load_data(self.root,lightweight=True)['records']),5)

    def test_individual_record_limit_and_case_symlink_boundary(self):
        (self.root/'records.jsonl').write_text(json.dumps({**self.record,'large':'x'*500})+'\n')
        with patch('agentcheck.dashboard.MAX_RECORD_BYTES',128):
            self.assertIn('422 ',self.request('/api/data')[0])
            self.assertIn('422 ',self.request('/api/case?id='+self.record['id'])[0])
        with tempfile.TemporaryDirectory() as outside:
            target=Path(outside)/'records.jsonl';target.write_text(json.dumps(self.record)+'\n')
            (self.root/'records.jsonl').unlink();(self.root/'records.jsonl').symlink_to(target)
            self.assertIn('422 ',self.request('/api/case?id='+self.record['id'])[0])

    def test_malformed_index_schema_reports_artifact_error(self):
        for field,value in [('replay','wrong'),('verification',['wrong']),('replay',{'events':[None]}),('replay',{'native':42})]:
            (self.root/'records.jsonl').write_text(json.dumps({**self.record,field:value})+'\n')
            self.assertIn('422 ',self.request('/api/data')[0])

    def test_browser_script_with_optional_node_runtime(self):
        node=os.environ.get('AGENTCHECK_NODE') or shutil.which('node')
        if not node:self.skipTest('Set AGENTCHECK_NODE or install Node to run async DOM smoke')
        source=self.root/'app.js'; source.write_text(JS)
        smoke=self.root/'smoke.js'; smoke.write_text(NODE_SMOKE)
        result=subprocess.run([node,str(smoke),str(source)],text=True,capture_output=True,timeout=15)
        self.assertEqual(result.returncode,0,result.stdout+result.stderr)
        self.assertIn('PASS: async lazy details',result.stdout)

    def test_nonlocal_bind_rejected_before_socket_creation(self):
        for host in ['0.0.0.0', '192.168.1.1', '::1', 'example.com']:
            with self.assertRaises(ValueError):
                create_server(self.root, host=host)


if __name__ == '__main__':
    unittest.main()
