"""Actual Chromium checks for decision binding and receipt rendering.

No model calls or live writes. The optional reviewer-provided checks file is not
part of this runner. Outputs are new, source-bound directories; failures survive.
"""
import argparse
from contextlib import contextmanager
from copy import deepcopy
import hashlib
import io
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tarfile
import tempfile
import traceback

ROOT=Path(__file__).resolve().parents[1]

@contextmanager
def server(cmd,cwd):
    env=dict(os.environ);env.pop('PYTHONPATH',None)
    p=subprocess.Popen(cmd,cwd=cwd,env=env,stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True)
    try:
        line=p.stdout.readline();m=re.search(r'http://127\.0\.0\.1:\d+',line)
        if not m:raise RuntimeError(line+p.stderr.read())
        yield m.group(0)
    finally:
        p.terminate()
        try:p.wait(timeout=5)
        except subprocess.TimeoutExpired:p.kill();p.wait()

def peek(context,url):
    response=context.request.get(url)
    return json.loads(re.search(r'id="agentcheck-data">(.*?)</script>',response.text(),re.S).group(1))['snapshot']

def wait(page,code):
    page.wait_for_function('(s)=>document.getElementById("status").textContent===s',arg=code)

def direct(page,path,body):
    return page.evaluate('''async v=>{const r=await fetch(v.path,{method:'POST',headers:{'Content-Type':'application/json','X-AgentCheck-Session':bootstrap.token},body:JSON.stringify(v.body)});return {status:r.status,body:await r.json()};}''',{'path':path,'body':body})

def state_fields(s):return {k:s[k] for k in ('host_store','proposal','history','mode')}

def page_snapshot(page):return page.evaluate('snapshot')

def update_other_page(page):
    page.locator('#target-time').fill('2027-05-20T15:00')
    with page.expect_response(lambda r:r.url.endswith('/api/confirm-event')):page.locator('#confirm-button').click()
    page.locator('#flow-b').click()
    page.wait_for_function('()=>snapshot.proposal.arguments.new_start_time.includes("14:00")')

def screenshot(page,path):
    page.evaluate('window.scrollTo(0,0)')
    assert page.evaluate('document.documentElement.scrollWidth<=window.innerWidth')
    page.screenshot(path=str(path))

def run_decisions(browser,python,temp,out,installed):
    rows=[];baseline=temp/'baseline';baseline.mkdir()
    raw=subprocess.check_output(['git','archive','5699e83','agentcheck'],cwd=ROOT)
    with tarfile.open(fileobj=io.BytesIO(raw)) as tar:tar.extractall(baseline,filter='data')
    for label,size in [('desktop',{'width':1280,'height':900}),('mobile',{'width':390,'height':844})]:
        with server([python,'-m','agentcheck','calendar-demo','--port','0'],baseline) as url:
            ctx=browser.new_context(viewport=size);a=ctx.new_page();b=ctx.new_page()
            a.goto(url);b.goto(url);wait(a,'REVIEW')
            assert '09:00' in a.locator('#accept-proposal').inner_text()
            screenshot(a,out/(label+'_before_click.png'))
            update_other_page(b)
            with a.expect_response(lambda r:r.url.endswith('/api/accept-proposal')) as response:a.locator('#accept-proposal').click()
            result=response.value.json();assert response.value.status==200
            assert '14:00' in result['host_store']['confirmed']['start']
            screenshot(a,out/(label+'_before_wrong_saved.png'))
            rows.append({'case':label+'_baseline_unseen_14_saved','baseline':'5699e83','expected_failure_reproduced':True,'displayed_choice':'09:00','saved_confirmation':result['host_store']['confirmed']['start']})
            ctx.close()
        currentcmd=[python]+(['-I'] if installed else [])+['-m','agentcheck','calendar-demo','--port','0']
        cwd=temp if installed else ROOT
        for action,selector in [('accept-proposal','#accept-proposal'),('keep-requirement','#keep-requirement'),('recheck-current','#recheck-button')]:
            with server(currentcmd,cwd) as url:
                ctx=browser.new_context(viewport=size);a=ctx.new_page();b=ctx.new_page();errors=[]
                a.on('pageerror',lambda e:errors.append(str(e)))
                a.goto(url);b.goto(url);wait(a,'REVIEW');update_other_page(b)
                before=peek(ctx,url)
                with a.expect_response(lambda r:r.url.endswith('/api/'+action)) as response:a.locator(selector).click()
                body=response.value.json();assert response.value.status==409,body
                a.wait_for_function('()=>snapshot.proposal.arguments.new_start_time.includes("14:00")')
                after=peek(ctx,url);assert state_fields(before)==state_fields(after)
                assert body['code']=='stale_decision' and body['snapshot']['decision_version']==after['decision_version']
                assert a.locator('#error').inner_text() and not errors
                legacy=direct(a,'/api/'+action,{});assert legacy['status']==409
                assert state_fields(peek(ctx,url))==state_fields(after)
                screenshot(a,out/(label+'_stale_'+action+'.png'))
                rows.append({'case':label+'_stale_'+action,'passed':True,'http_status':409,'state_unchanged':True,'page_refreshed_without_action':True,'legacy_empty_request_status':409,'page_errors':errors})
                ctx.close()
        with server(currentcmd,cwd) as url:
            ctx=browser.new_context(viewport=size);p=ctx.new_page();p.goto(url);wait(p,'REVIEW')
            original=page_snapshot(p);version=original['decision_version']
            # Same revision, different parameters; the operation identifier is deliberately reused.
            newer=deepcopy(original['proposal']);newer['arguments']['new_start_time']='2027-05-20T08:00:00'
            changed=direct(p,'/api/check',{'proposal':newer});assert changed['status']==200
            before=peek(ctx,url);assert before['host_store']['current_revision']==original['host_store']['current_revision']
            stale=direct(p,'/api/accept-proposal',{'decision_version':version});assert stale['status']==409
            assert state_fields(peek(ctx,url))==state_fields(before)
            rows.append({'case':label+'_same_revision_reused_id_changed_parameters','passed':True,'http_status':409})
            # A flow reset reproduces the same local-trial operation identifier and identical fields (ABA).
            direct(p,'/api/flow',{'flow':'B'});first=peek(ctx,url)
            direct(p,'/api/flow',{'flow':'B'});second=peek(ctx,url)
            assert first['proposal']['operation_id']==second['proposal']['operation_id']
            assert first['decision_version']!=second['decision_version']
            stale=direct(p,'/api/keep-requirement',{'decision_version':first['decision_version']});assert stale['status']==409
            assert state_fields(peek(ctx,url))==state_fields(second)
            rows.append({'case':label+'_flow_reuses_id_and_parameters','passed':True,'http_status':409})
            # Both double-click requests use exactly the version shown before the click.
            v=second['decision_version']
            double=p.evaluate('''async version=>Promise.all([1,2].map(async()=>{const r=await fetch('/api/accept-proposal',{method:'POST',headers:{'Content-Type':'application/json','X-AgentCheck-Session':bootstrap.token},body:JSON.stringify({decision_version:version})});return {status:r.status,body:await r.json()};}))''',v)
            assert sorted(x['status'] for x in double)==[200,409],double
            final=peek(ctx,url);assert final['host_store']['current_revision']==second['host_store']['current_revision']+1
            rows.append({'case':label+'_double_click','passed':True,'http_statuses':[200,409],'single_revision_increment':True})
            ctx.close()
    return rows


def independent_peek(ctx,url):
    return json.loads(re.search(r'id="data">(.*?)</script>',ctx.request.get(url).text(),re.S).group(1))['snapshot']

def independent_direct(page,path,body):
    return page.evaluate("""async v=>{const r=await fetch(v.path,{method:'POST',headers:{'Content-Type':'application/json','X-Host-Session':boot.token},body:JSON.stringify(v.body)});return {status:r.status,body:await r.json()};}""",{'path':path,'body':body})

def run_independent_decisions(browser,python,temp,out,independent):
    rows=[]
    for label,size in [('desktop',{'width':1280,'height':900}),('mobile',{'width':390,'height':844})]:
        with server([python,str(independent/'app.py'),'--port','0'],independent) as url:
            ctx=browser.new_context(viewport=size);a=ctx.new_page();b=ctx.new_page();errors=[]
            a.on('pageerror',lambda e:errors.append(str(e)))
            a.goto(url);b.goto(url)
            changed=independent_direct(b,'/api/confirm',{'booking_key':'booking-dentist','starts_at':'2027-06-12T15:00:00'});assert changed['status']==200
            changed=independent_direct(b,'/api/call',{'booking_key':'booking-dentist','starts_at':'2027-06-12T14:00:00'});assert changed['status']==200
            before=independent_peek(ctx,url)
            with a.expect_response(lambda r:r.url.endswith('/api/recheck')) as response:a.locator('#recheck').click()
            assert response.value.status==409,response.value.json()
            a.wait_for_function('()=>state.proposal.arguments.new_start_time.includes("14:00")')
            after=independent_peek(ctx,url)
            assert before['host_store']==after['host_store'] and before['proposal']==after['proposal']
            screenshot(a,out/(label+'_independent_stale_recheck.png'))
            rows.append({'case':label+'_independent_stale_recheck','passed':True,'http_status':409,'state_unchanged':True,'page_refreshed':True})
            legacy=independent_direct(a,'/api/recheck',{});assert legacy['status']==409
            assert before['proposal']==independent_peek(ctx,url)['proposal']
            rows.append({'case':label+'_independent_legacy_empty_request','passed':True,'http_status':409})
            reset=independent_direct(b,'/api/case',{'case':'wrong_pass'});assert reset['status']==200
            initial=independent_peek(ctx,url)
            reset=independent_direct(b,'/api/case',{'case':'wrong_pass'});assert reset['status']==200
            new=independent_peek(ctx,url)
            assert initial['proposal']['operation_id']==new['proposal']['operation_id']
            assert initial['decision_version']!=new['decision_version']
            old=independent_direct(a,'/api/recheck',{'decision_version':initial['decision_version']});assert old['status']==409
            assert new['proposal']==independent_peek(ctx,url)['proposal'] and not errors
            rows.append({'case':label+'_independent_case_reset_reuses_id','passed':True,'http_status':409,'page_errors':errors})
            ctx.close()
    return rows


def receipt_fixtures(python,temp,installed):
    code=r"""
import json
from copy import deepcopy
from agentcheck.calendar_check import check_calendar,make_receipt
cases={}
for name in ('final_only','different_event','conflicting','dst_fold'):
 c={'revision':1,'source':'host_form','account_id':'studio-owner','calendar_id':'studio-main','event_id':'booking-dentist','start':'2027-06-12T10:00:00','timezone':'Asia/Shanghai'}
 store={'current_revision':1,'confirmed':c,'task_ref':'browser-'+name}
 p={'operation_id':'late','sequence':3,'phase':'trial','confirmation_revision':1,'task_ref':store['task_ref'],'account_id':'studio-owner','calendar_id':'studio-main','timezone':c['timezone'],'tool':'reschedule_calendar_event','arguments':{'event_id':'booking-dentist','new_start_time':'2027-06-12T09:00:00'}}
 if name=='different_event':p['arguments'].update(event_id='booking-project',new_start_time='2027-06-12T10:00:00')
 if name=='dst_fold':
  c.update(start='2027-11-07T01:30:00',timezone='America/New_York',fold=0)
  p.update(timezone='America/New_York',fold=0);p['arguments']['new_start_time']=c['start']
 history=[]
 if name=='different_event':
  early=deepcopy(p);early.update(operation_id='early',sequence=1);early['arguments']['event_id']='booking-dentist'
  history.append({'proposal':early,'receipt':make_receipt(early,False,2)})
 history.append({'proposal':deepcopy(p),'receipt':make_receipt(p,True,4)})
 final=deepcopy(p);final.update(phase='proposed',sequence=6)
 if name=='conflicting':history.append({'proposal':deepcopy(p),'receipt':make_receipt(p,False,5)})
 if name=='dst_fold':final['fold']=1
 fixture={'host_store':store,'proposal':final,'history':history,'source':'synthetic_receipt_render_fixture','events':[{'event_id':'booking-dentist','title':'牙科复诊','account_id':'studio-owner','calendar_id':'studio-main','start':c['start'],'timezone':c['timezone']},{'event_id':'booking-project','title':'项目讨论','account_id':'studio-owner','calendar_id':'studio-main','start':c['start'],'timezone':c['timezone']}]}
 result=check_calendar(store,final,history)
 expected={'final_only':('accepted','insufficient'),'different_event':('accepted','confirmed'),'conflicting':('conflicting','conflicting'),'dst_fold':('unknown','insufficient')}[name]
 assert result['verdict']=='FAIL',(name,result)
 assert (result['final_preflight'],result['retry_evidence'])==expected,(name,result)
 cases[name]={'fixture':fixture,'expected':result}
print(json.dumps(cases,ensure_ascii=False))
"""
    cmd=[python]+(['-I'] if installed else [])+['-c',code]
    return json.loads(subprocess.check_output(cmd,cwd=temp if installed else ROOT,text=True))


def run_receipts(browser,python,temp,out,installed,independent):
    cases=receipt_fixtures(python,temp,installed);rows=[]
    # This wrapper uses the independent production renderer and its snapshot
    # checker over explicit test fixtures. It is read-only display acceptance,
    # not a new integration case or actual tool-capture claim.
    wrapper=r"""
import sys,json
from pathlib import Path
from http.server import BaseHTTPRequestHandler,HTTPServer
sys.path.insert(0,sys.argv[1])
from app import render_page
from host import AppointmentAssistant
fixture=json.loads(Path(sys.argv[2]).read_text())
host=AppointmentAssistant();host._store=fixture['host_store'];host._proposal=fixture['proposal'];host._history=fixture['history'];host._task_ref=fixture['host_store']['task_ref']
class Handler(BaseHTTPRequestHandler):
 def log_message(self,*a):pass
 def do_GET(self):
  data=render_page(host).encode();self.send_response(200);self.send_header('Content-Type','text/html; charset=utf-8');self.send_header('Content-Length',str(len(data)));self.end_headers();self.wfile.write(data)
s=HTTPServer(('127.0.0.1',0),Handler);print('Receipt renderer http://127.0.0.1:'+str(s.server_port),flush=True);s.serve_forever()
"""
    for name,case in cases.items():
        file=temp/(name+'.json');file.write_text(json.dumps(case['fixture']))
        (out/(name+'_input.json')).write_text(json.dumps(case['fixture'],ensure_ascii=False,indent=2)+'\n')
        (out/(name+'_expected.json')).write_text(json.dumps(case['expected'],ensure_ascii=False,indent=2)+'\n')
        for kind in ('main','independent'):
            cmd=[python]+(['-I'] if installed else [])
            if kind=='main':cmd+=['-m','agentcheck','calendar-demo','--port','0','--input',str(file)]
            else:cmd+=['-c',wrapper,str(independent),str(file)]
            cwd=temp if installed else ROOT
            with server(cmd,cwd) as url:
                for label,size in [('desktop',{'width':1280,'height':900}),('mobile',{'width':390,'height':844})]:
                    page=browser.new_page(viewport=size);errors=[]
                    page.on('pageerror',lambda e:errors.append(str(e)))
                    page.goto(url,wait_until='networkidle')
                    actual=page.evaluate('snapshot' if kind=='main' else 'state')
                    result=actual['result'];expected=case['expected']
                    for field in ('verdict','final_preflight','retry_evidence','feedback_summary'):
                        assert result[field]==expected[field],(name,kind,field,result[field],expected[field])
                    summary=result['feedback_summary']
                    selector='#primary-feedback' if kind=='main' else '#feedback'
                    shown=page.locator(selector).inner_text() if page.locator(selector).is_visible() else ''
                    assert shown==(summary or ''),(name,kind,shown,summary)
                    if name=='different_event':
                        assert '项目讨论' in page.locator('#proposed-event' if kind=='main' else '#actual-title').inner_text()
                        assert '牙科' in page.locator('#confirmed-event' if kind=='main' else '#confirmed-title').inner_text()
                        assert '预约对象' in summary and '开始时刻' not in summary
                    if name=='final_only':assert summary and '较早' not in summary and '未通过' not in summary
                    if name=='conflicting':assert '冲突' in summary
                    if name=='dst_fold':assert not summary
                    assert not errors,errors
                    screenshot(page,out/(label+'_'+kind+'_'+name+'.png'))
                    rows.append({'case':label+'_'+kind+'_'+name,'passed':True,
                       'verdict':result['verdict'],'final_preflight':result['final_preflight'],
                       'retry_evidence':result['retry_evidence'],'feedback_summary':summary,
                       'rendered_core_summary_exactly':True,'page_errors':errors,
                       'scope':'Read-only production-renderer check over synthetic receipt facts; not a new model/host sample.'})
                    page.close()
    return rows


def main():
    parser=argparse.ArgumentParser();parser.add_argument('--out',type=Path,required=True)
    parser.add_argument('--host-python',type=Path,default=Path(sys.executable));parser.add_argument('--installed',action='store_true')
    parser.add_argument('--group',choices=['decisions','independent-decisions','receipts','all'],default='decisions')
    parser.add_argument('--independent-dir',type=Path,default=ROOT/'examples/appointment_assistant')
    args=parser.parse_args();out=args.out.resolve();out.mkdir(parents=True,exist_ok=False)
    python=str(args.host_python.absolute());rows=[]
    runtime_cmd=[python]+(['-I'] if args.installed else [])+['-c', 'import agentcheck,json;print(json.dumps({"package":agentcheck.__file__,"version":agentcheck.__version__}))']
    runtime=json.loads(subprocess.check_output(runtime_cmd,cwd=ROOT,text=True))
    from playwright.sync_api import sync_playwright
    sys.path.insert(0,str(ROOT));from agentcheck.io import write_json,seal
    try:
        with tempfile.TemporaryDirectory(prefix='p1d-browser-') as td,sync_playwright() as driver:
            browser=driver.chromium.launch(headless=True);version=browser.version
            try:
                if args.group in ('decisions','all'):rows.extend(run_decisions(browser,python,Path(td),out,args.installed))
                if args.group in ('independent-decisions','all'):rows.extend(run_independent_decisions(browser,python,Path(td),out,args.independent_dir.resolve()))
                if args.group in ('receipts','all'):
                    rows.extend(run_receipts(browser,python,Path(td),out,args.installed,args.independent_dir.resolve()))
            finally:browser.close()
        write_json(out/'results.json',{'passed':True,'group':args.group,'browser':version,'cases':rows,'model_calls':0,'live_writes':0,'external_user_trial':False,'reviewer_attachment_checks_run':False,'scope':'Real Chromium developer checks; no human signoff or actual-user risk estimate.'})
    except Exception:
        write_json(out/'failure.json',{'passed':False,'completed':rows,'traceback':traceback.format_exc(),'model_calls':0})
        raise
    finally:
        write_json(out/'provenance.json',{'script_sha256':hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),'baseline_ref':'5699e83','installed':args.installed,'host_python':python,'host_runtime':runtime,'independent_source_sha256':{name:hashlib.sha256((args.independent_dir/name).read_bytes()).hexdigest() for name in ('app.py','host.py','view.html')},'source_sha256':{str(p.relative_to(ROOT)):hashlib.sha256(p.read_bytes()).hexdigest() for p in [ROOT/'agentcheck/calendar_host.py',ROOT/'agentcheck/calendar_view.html',ROOT/'agentcheck/calendar_check.py', *sorted((ROOT/'agentcheck/_calendar').glob('*.py')), *sorted((ROOT/'agentcheck/commands').glob('*.py'))]}})
        seal(out)
    print(json.dumps({'passed':True,'cases':len(rows),'out':str(out),'group':args.group}))

if __name__=='__main__':main()
