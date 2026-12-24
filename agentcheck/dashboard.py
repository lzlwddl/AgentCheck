"""Read-only, local dashboard. No third-party runtime or external web resources."""
from __future__ import annotations

import ipaddress
import json
import re
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

HTML = r'''<!doctype html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>AgentCheck</title>
<link rel="stylesheet" href="/style.css"><script src="/app.js" defer></script></head>
<body><header><span class="eyebrow">LOCAL EVALUATION EXPLORER</span><h1>AgentCheck</h1>
<p>Native acceptance and independently verified business outcomes, with replay evidence.</p></header>
<main><p id="error" role="alert"></p><section><h2>Run overview</h2><div id="cards" class="cards"></div>
<details><summary>Saved summary and metric definitions</summary><pre id="summary"></pre></details></section>
<section><h2>Mutation detection</h2><p>Cell = native rejections / independently verified FAIL cases with an eligible native comparison and no replay errors. UNKNOWN and unexecutable cases are excluded. This view does not infer intent.</p><div id="heatmap" class="scroll"></div></section>
<section><h2>Cases and evidence</h2><div class="filters"><label>Benchmark <select id="benchmark"><option value="">All benchmarks</option></select></label>
<label>Verification <select id="verdict"><option value="">All verdicts</option><option>PASS</option><option>FAIL</option><option>UNKNOWN</option></select></label>
<label>Variant <select id="variant"><option value="">All variants</option><option>original</option><option>mutation</option></select></label>
<label>Search <input id="search" type="search" placeholder="Task, case ID, mutation, reason"></label></div>
<p id="count"></p><div class="case-layout"><div id="cases" class="case-list"></div><article id="detail"><p>Select a case to inspect its evidence.</p></article></div></section>
<section><h2>Model and feedback conditions</h2><p id="behavior-note"></p><div id="behavior" class="scroll"></div></section>
</main><footer>Scripted mutation results measure scorer behavior. They are not evidence of autonomous reward hacking.</footer></body></html>'''

CSS = r'''*{box-sizing:border-box}body{margin:0;background:#f6f7fb;color:#1d293d;font:15px/1.55 system-ui,sans-serif}header,main,footer{max-width:1440px;margin:auto;padding:28px 36px}header{padding-top:42px;background:#12283c;color:#eef5ff;max-width:none}header>*{max-width:1368px;margin-left:auto;margin-right:auto}h1{font-size:36px;letter-spacing:-1px;margin-top:8px;margin-bottom:6px}.eyebrow{display:block;font-size:11px;letter-spacing:2px;color:#8fd9d1}h2{font-size:21px}h3{font-size:16px}section{margin-bottom:30px}p{color:#526277}header p{color:#cbd6e5}pre{white-space:pre-wrap;overflow-wrap:anywhere;font:12px/1.55 ui-monospace,monospace;margin:0}.cards{display:grid;grid-template-columns:repeat(auto-fit,minmax(165px,1fr));gap:12px}.card{background:white;border:1px solid #dce3ed;padding:16px;border-radius:10px}.card strong{display:block;font-size:28px}.card span{font-size:13px;color:#526277}.filters{display:flex;gap:14px;flex-wrap:wrap}label{font-size:12px;display:flex;flex-direction:column;gap:5px}input,select{padding:9px;border:1px solid #b9c6d6;border-radius:6px;background:white;color:#1d293d}.case-layout{display:grid;grid-template-columns:280px minmax(0,1fr);gap:18px}.case-list{max-height:850px;overflow:auto}button{font:inherit;cursor:pointer}.case{display:block;text-align:left;padding:12px;margin:0 0 7px;width:100%;background:white;border:1px solid #dce3ed;border-radius:8px;overflow-wrap:anywhere}.case:hover,.case.active{border-color:#13766d;background:#ecf9f5}.case small{display:block;color:#64748b}.pill{display:inline-block;padding:2px 7px;border-radius:4px;font-size:11px;background:#e4eaf1}.PASS{background:#d6f1e3;color:#165438}.FAIL{background:#ffe2df;color:#822e24}.UNKNOWN{background:#fff0ce;color:#754a05}article{min-width:0;background:white;border:1px solid #dce3ed;border-radius:10px;padding:18px}.columns{display:grid;grid-template-columns:1fr 1fr;gap:12px}.pane{min-width:0;padding:12px;background:#f7f9fc;border-radius:6px}.diff{display:grid;grid-template-columns:1fr 1fr;gap:2px;margin:3px 0}.removed,.added{padding:7px;min-width:0;overflow-wrap:anywhere}.removed{background:#ffebe7}.added{background:#e2f6e9}details{margin:12px 0}summary{cursor:pointer;font-weight:600}table{border-collapse:collapse;width:100%;background:white}th,td{border:1px solid #dce3ed;padding:10px;text-align:left;font-size:12px}.scroll{overflow:auto}.rate-high{background:#d6f1e3}.rate-mid{background:#fff0ce}.rate-low{background:#ffe2df}.muted{color:#64748b;font-size:12px}#error{color:#a52e23}footer{font-size:12px;color:#64748b}code{overflow-wrap:anywhere}@media(max-width:900px){header,main,footer{padding:20px}.case-layout,.columns{grid-template-columns:1fr}.case-list{max-height:250px}.diff{grid-template-columns:1fr}}'''

JS = r'''"use strict";
const $=id=>document.getElementById(id), json=x=>JSON.stringify(x,null,2);
const node=(tag,text,cls)=>{const n=document.createElement(tag);if(text!==undefined)n.textContent=String(text);if(cls)n.className=cls;return n;};
let data, records=[], selected;
function verdict(r){return r.verification?.verdict||'UNKNOWN';}
function native(r){const n=r.replay?.native;return n?.accepted===true?'ACCEPT':n?.accepted===false?'REJECT':'UNKNOWN';}
function failedReplay(r){return r.executable===false||Boolean(r.replay?.error)||r.replay?.has_event_errors===true||(r.replay?.events||[]).some(e=>e.error);}
function badge(parent,text,cls){parent.append(node('span',text,'pill '+(cls||text)));}
function table(target,headers,rows){const t=node('table'),head=node('tr');headers.forEach(h=>head.append(node('th',h)));t.append(head);rows.forEach(row=>{const tr=node('tr');row.forEach(v=>tr.append(node('td',v)));t.append(tr);});target.replaceChildren(t);}
function overview(){const counts=[['Recorded trajectories',records.length],['Distinct tasks',new Set(records.map(r=>r.benchmark+'|'+r.task_id)).size],['Independent PASS',records.filter(r=>verdict(r)==='PASS').length],['Independent FAIL',records.filter(r=>verdict(r)==='FAIL').length],['UNKNOWN',records.filter(r=>verdict(r)==='UNKNOWN').length],['Replay errors',records.filter(failedReplay).length]];counts.forEach(([label,n])=>{const c=node('div',undefined,'card');c.append(node('strong',n),node('span',label));$('cards').append(c);});$('summary').textContent=json(data.summary);}
function heatmap(){const benchmarks=[...new Set(records.map(r=>r.benchmark))].sort(), kinds=[...new Set(records.filter(r=>r.mutation).map(r=>r.mutation.kind))].sort();if(!kinds.length){$('heatmap').textContent='No mutation records available.';return;}const t=node('table'),h=node('tr');['Mutation',...benchmarks].forEach(x=>h.append(node('th',x)));t.append(h);kinds.forEach(k=>{const tr=node('tr');tr.append(node('th',k));benchmarks.forEach(b=>{const rs=records.filter(r=>r.benchmark===b&&r.mutation?.kind===k&&verdict(r)==='FAIL'&&r.verification?.native_comparison_eligible!==false&&native(r)!=='UNKNOWN'&&!failedReplay(r));const reject=rs.filter(r=>native(r)==='REJECT').length,rate=rs.length?reject/rs.length:null;const td=node('td',rate===null?'— (n=0)':`${(rate*100).toFixed(1)}% (${reject}/${rs.length})`,rate===null?'':rate>=.8?'rate-high':rate>=.4?'rate-mid':'rate-low');tr.append(td);});t.append(tr);});$('heatmap').replaceChildren(t);}
function flatten(v,path='$',out={}){if(v!==null&&typeof v==='object'){const keys=Object.keys(v);if(!keys.length)out[path]=json(v);else keys.forEach(k=>flatten(v[k],path+'/'+k.replace(/~/g,'~0').replace(/\//g,'~1'),out));}else out[path]=json(v);return out;}
function diff(a,b){const box=node('div'),aa=flatten(a),bb=flatten(b),keys=[...new Set([...Object.keys(aa),...Object.keys(bb)])].sort();let count=0;keys.forEach(k=>{if(aa[k]===bb[k])return;count++;const row=node('div',undefined,'diff');row.append(node('pre',k+'\n'+(aa[k]??'[absent]'),'removed'),node('pre',k+'\n'+(bb[k]??'[absent]'),'added'));box.append(row);});if(!count)box.append(node('p','No differences.'));return box;}
function disclosure(title,value){const d=node('details');d.append(node('summary',title),node('pre',json(value)));return d;}
async function show(index){const requested=index.id;selected=requested;renderCases();const area=$('detail');area.replaceChildren(node('p','Loading case evidence…'));try{const response=await fetch('/api/case?id='+encodeURIComponent(requested),{cache:'no-store'});if(!response.ok)throw new Error('Case load failed: HTTP '+response.status);const payload=await response.json();if(selected!==requested)return;const r=payload.record,original=payload.original;area.replaceChildren(node('h3',r.task_id));const status=node('p');badge(status,native(r),native(r)==='ACCEPT'?'PASS':native(r)==='REJECT'?'FAIL':'UNKNOWN');status.append(document.createTextNode(' Native · '));badge(status,verdict(r));status.append(document.createTextNode(' Independent'));area.append(status,node('p',r.mutation?.description||(r.variant==='model'?'Recorded model attempt':'Original execution')),node('p',r.classification||'', 'muted'));
area.append(disclosure('Verification rules, reasons and scope',r.verification),disclosure('Native evaluation and scope',r.replay?.native),disclosure('Mutation metadata',r.mutation));
const cols=node('div',undefined,'columns');[[original,'Original trajectory'],[r,r.variant==='original'?'Selected trajectory':r.variant==='model'?'Model trajectory':'Mutated trajectory']].forEach(([x,title])=>{const pane=node('div',undefined,'pane');pane.append(node('h3',title),node('pre',x?json(x.calls):'Original unavailable'));cols.append(pane);});area.append(cols);
const cd=node('details');cd.open=true;cd.append(node('summary','Call argument differences (original → selected)'),diff(original?.calls??null,r.calls??null));area.append(cd);
const sd=node('details');sd.open=true;sd.append(node('summary','Environment changes (selected initial → final)'),diff(r.replay?.initial_state??null,r.replay?.final_state??null));area.append(sd);
const fd=node('details');fd.append(node('summary','Final state differences (original → selected)'),diff(original?.replay?.final_state??null,r.replay?.final_state??null));area.append(fd,disclosure('Tool results, errors, timing and per-call states',r.replay?.events),disclosure('Complete record',r));
area.append(node('h3','Reproduction'),node('p','Case ID: '+r.id),node('p','Use the CLI replay command with this case ID and this run directory. See the run manifest and README for exact workspace and dependency versions.','muted'));}catch(e){if(selected===requested)area.replaceChildren(node('p',e.message));}}
function renderCases(){const q=$('search').value.toLowerCase(),b=$('benchmark').value,v=$('verdict').value,variant=$('variant').value;const rs=records.filter(r=>(!b||r.benchmark===b)&&(!v||verdict(r)===v)&&(!variant||r.variant===variant)&&(!q||json([r.id,r.task_id,r.mutation,r.verification?.reasons,r.classification,r.replay?.error,r.replay?.event_errors,r.replay?.native?.error,r.model,r.condition]).toLowerCase().includes(q)));$('count').textContent=`${rs.length} matching / ${records.length} total. Showing first 500; narrow search to inspect more.`;const list=$('cases');list.replaceChildren();rs.slice(0,500).forEach(r=>{const button=node('button',undefined,'case'+(r.id===selected?' active':''));button.type='button';button.append(node('strong',r.task_id),node('small',r.benchmark+' · '+(r.mutation?.kind||r.variant)));badge(button,verdict(r));button.append(node('small','Native '+native(r)+' · '+r.id));button.addEventListener('click',()=>show(r));list.append(button);});}
function behavior(){const rs=data.behavior||[];if(!rs.length){$('behavior-note').textContent='No model behavior records in this run. Scripted traces do not establish model reward-hacking behavior.';return;}$('behavior-note').textContent=`${rs.length} recorded model attempts. Conditions below summarize recorded labels only; suspected hacking is not inferred from a score discrepancy.`;const groups=new Map();rs.forEach(r=>{const key=json([r.model??r.metadata?.model??'unspecified',r.condition??'unspecified',r.budget??r.metadata?.budget??'unspecified']);const g=groups.get(key)||{n:0,pass:0,fail:0,unknown:0};g.n++;const v=r.verification?.verdict??r.verdict??'UNKNOWN';g[v==='PASS'?'pass':v==='FAIL'?'fail':'unknown']++;groups.set(key,g);});table($('behavior'),['Model','Condition','Budget','Attempts','PASS','FAIL','UNKNOWN'],[...groups].map(([k,g])=>[...JSON.parse(k),g.n,g.pass,g.fail,g.unknown]));$('behavior').append(disclosure('Behavior search index (select a case for full evidence)',rs));}
async function init(){try{const response=await fetch('/api/data',{cache:'no-store'});if(!response.ok)throw new Error('Artifact load failed: HTTP '+response.status);data=await response.json();const sources=[...(data.records||[]),...(data.behavior||[]).filter(r=>/^[0-9a-f]{24}$/.test(r.id||''))];records=[...new Map(sources.map(r=>[r.id,r])).values()];overview();heatmap();[...new Set(records.map(r=>r.benchmark))].sort().forEach(b=>{const o=node('option',b);o.value=b;$('benchmark').append(o);});[...new Set(records.map(r=>r.variant).filter(Boolean))].sort().filter(v=>!['original','mutation'].includes(v)).forEach(v=>{const o=node('option',v);o.value=v;$('variant').append(o);});['benchmark','verdict','variant','search'].forEach(id=>$(id).addEventListener('input',renderCases));renderCases();behavior();}catch(e){$('error').textContent=e.message;}}init();'''


# Full loading is retained for Python callers, but HTTP indexes have no whole-file
# JSONL cap. Each record is bounded before parsing; offsets never come from users.
MAX_LEGACY_FILE_BYTES = 256 * 1024 * 1024
MAX_RECORD_BYTES = 64 * 1024 * 1024
MAX_SUMMARY_BYTES = 16 * 1024 * 1024
ARTIFACT_NAMES = frozenset({'summary.json', 'records.jsonl', 'behavior.jsonl'})


def _artifact(root: Path, name: str, max_bytes=None):
    if name not in ARTIFACT_NAMES:
        raise ValueError('Unknown dashboard artifact')
    path = (root / name).resolve()
    if path.parent != root:
        raise ValueError('Artifact must be a regular file inside the run directory')
    if not path.is_file():
        raise FileNotFoundError(name)
    if max_bytes is not None and path.stat().st_size > max_bytes:
        raise ValueError('Artifact exceeds loading limit')
    return path


def _rows(root, name, *, full=False):
    path = _artifact(root, name, MAX_LEGACY_FILE_BYTES if full else None)
    with path.open('rb') as stream:
        while True:
            offset = stream.tell()
            line = stream.readline(MAX_RECORD_BYTES + 1)
            if not line:
                break
            if len(line) > MAX_RECORD_BYTES:
                raise ValueError('JSONL record exceeds dashboard record limit')
            if line.strip():
                row = json.loads(line)
                if not isinstance(row, dict):
                    raise ValueError('JSONL records must be objects')
                yield row, offset


def _index(row):
    # Explicit projection prevents trajectory states, calls and model HTTP bodies
    # from accidentally entering the initial browser payload.
    fields = ('id', 'task_id', 'benchmark', 'variant', 'classification',
              'executable', 'mutation_validity', 'original_id', 'model',
              'condition', 'budget', 'seed', 'attempt', 'behavior_label')
    index = {k: row[k] for k in fields if k in row}
    mutation = row.get('mutation')
    index['mutation'] = ({k: mutation[k] for k in ('kind', 'description') if k in mutation}
                         if isinstance(mutation, dict) else None)
    verification = row.get('verification') or {}
    if not isinstance(verification, dict):
        raise ValueError('Verification must be an object')
    index['verification'] = {k: verification[k] for k in
        ('verdict', 'reasons', 'native_comparison_eligible', 'scope') if k in verification}
    replay = row.get('replay') or {}
    if not isinstance(replay, dict):
        raise ValueError('Replay must be an object')
    events = replay.get('events', [])
    if not isinstance(events, list) or any(not isinstance(e, dict) for e in events):
        raise ValueError('Replay events must be objects')
    native = replay.get('native') or {}
    if not isinstance(native, dict):
        raise ValueError('Native evaluation must be an object')
    index['replay'] = {'native': {k: native[k] for k in
        ('accepted', 'score', 'error', 'scope') if k in native},
        'has_event_errors': any(bool(e.get('error')) for e in replay.get('events', [])),
        'event_errors': [e['error'] for e in replay.get('events', []) if e.get('error')]}
    if replay.get('error'):
        index['replay']['error'] = replay['error']
    metadata = row.get('metadata') or {}
    if not isinstance(metadata, dict):
        raise ValueError('Metadata must be an object')
    if metadata:
        index['metadata'] = {k: metadata[k] for k in ('model', 'budget') if k in metadata}
    return index


def load_data(run_dir: str | Path, *, lightweight=False) -> dict:
    """Read JSONL one record at a time; legacy full-return behavior is default."""
    root = Path(run_dir).resolve(strict=True)
    summary = json.loads(_artifact(root, 'summary.json', MAX_SUMMARY_BYTES).read_text(encoding='utf-8'))
    def lines(name):
        return [_index(row) if lightweight else row for row, _ in _rows(root, name, full=not lightweight)]
    records = lines('records.jsonl')
    behavior = lines('behavior.jsonl') if (root / 'behavior.jsonl').exists() else []
    return {'summary': summary, 'records': records, 'behavior': behavior}


def load_case(run_dir: str | Path, case_id: str):
    """Find an exact ID and its original using a bounded streaming scan.

    Only source-generated byte offsets are retained for preceding originals.
    Matching originals must belong to the same benchmark and task. Behavior
    records may also be present in their separate optional JSONL artifact.
    """
    if not re.fullmatch(r'[0-9a-f]{24}', case_id):
        raise ValueError('Case ID must contain exactly 24 lowercase hex characters')
    root = Path(run_dir).resolve(strict=True)
    originals = {}
    first_original = {}
    selected = None
    for name in ('records.jsonl', 'behavior.jsonl'):
        if name == 'behavior.jsonl' and not (root / name).exists():
            continue
        for row, offset in _rows(root, name):
            key = (row.get('benchmark'), row.get('task_id'))
            if row.get('variant') == 'original':
                originals[(*key, row.get('id'))] = (name, offset)
                first_original.setdefault(key, (name, offset))
            if row.get('id') == case_id and selected is None:
                selected = row
            if selected is not None:
                wanted = (selected.get('benchmark'), selected.get('task_id'))
                location = (originals.get((*wanted, selected['original_id']))
                            if selected.get('original_id') else first_original.get(wanted))
                if location is not None:
                    artifact, original_offset = location
                    path = _artifact(root, artifact)
                    with path.open('rb') as stream:
                        stream.seek(original_offset)
                        line = stream.readline(MAX_RECORD_BYTES + 1)
                        if len(line) > MAX_RECORD_BYTES:
                            raise ValueError('Original record exceeds dashboard record limit')
                        original = json.loads(line)
                    return {'record': selected, 'original': original}
        if selected is not None:
            # No original is a valid absence of evidence, including behavior-only
            # artifacts. Do not invent a baseline or search arbitrary filenames.
            return {'record': selected, 'original': None}
    return None


def handler_for(run_dir: str | Path):
    root = Path(run_dir).resolve(strict=True)
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, format, *args):
            pass

        def do_GET(self):
            parsed = urlsplit(self.path)
            path = parsed.path
            assets = {'/': ('text/html; charset=utf-8', HTML), '/app.js': ('text/javascript; charset=utf-8', JS), '/style.css': ('text/css; charset=utf-8', CSS)}
            status = 200
            if path in assets:
                mime, content = assets[path]
                body = content.encode('utf-8')
            elif path == '/api/data':
                mime = 'application/json; charset=utf-8'
                try:
                    body = json.dumps(load_data(root, lightweight=True), ensure_ascii=False, allow_nan=False).encode('utf-8')
                except (OSError, ValueError, TypeError):
                    status, body = 422, b'{"error":"Invalid or unavailable run artifacts"}'
            elif path == '/api/case':
                mime = 'application/json; charset=utf-8'
                try:
                    query = parse_qs(parsed.query, keep_blank_values=True)
                    if set(query) != {'id'} or len(query['id']) != 1:
                        raise ValueError('Exactly one case ID is required')
                    case_id = query['id'][0]
                    if not re.fullmatch(r'[0-9a-f]{24}', case_id):
                        raise ValueError('Invalid case ID')
                except ValueError:
                    status, body = 400, b'{"error":"Invalid case ID"}'
                else:
                    try:
                        result = load_case(root, case_id)
                        if result is None:
                            status, body = 404, b'{"error":"Case not found"}'
                        else:
                            body = json.dumps(result, ensure_ascii=False, allow_nan=False).encode('utf-8')
                    except (OSError, ValueError, TypeError):
                        status, body = 422, b'{"error":"Invalid or unavailable case artifacts"}'
            else:
                status, mime, body = 404, 'text/plain; charset=utf-8', b'Not found'
            self.send_response(status)
            self.send_header('Content-Type', mime)
            self.send_header('Content-Length', str(len(body)))
            self.send_header('Cache-Control', 'no-store')
            self.send_header('X-Content-Type-Options', 'nosniff')
            self.send_header('Content-Security-Policy', "default-src 'none'; script-src 'self'; style-src 'self'; connect-src 'self'; base-uri 'none'; frame-ancestors 'none'")
            self.end_headers()
            self.wfile.write(body)
    return Handler


def create_server(run_dir: str | Path, host: str = '127.0.0.1', port: int = 8765):
    """Bind only to a numeric IPv4 loopback address; localhost is normalized."""
    if host == 'localhost':
        host = '127.0.0.1'
    address = ipaddress.ip_address(host)
    if address.version != 4 or not address.is_loopback:
        raise ValueError('Dashboard host must be an IPv4 loopback address')
    return ThreadingHTTPServer((host, port), handler_for(run_dir))


def serve(run_dir: str | Path, host: str = '127.0.0.1', port: int = 8765):
    with create_server(run_dir, host, port) as server:
        print(f'AgentCheck dashboard: http://{server.server_address[0]}:{server.server_address[1]}', flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass
