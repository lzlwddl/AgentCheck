"""Real viewport captures for the demo and a separately installed independent host.

Requires optional Playwright/Chromium. No model sampling or real calendar writes.
"""
import argparse
from contextlib import contextmanager
import io
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tarfile
import tempfile
import hashlib

ROOT = Path(__file__).resolve().parents[1]


@contextmanager
def server(command, cwd):
    env = dict(os.environ)
    env.pop('PYTHONPATH', None)
    env['PYTHONNOUSERSITE'] = '1'
    process = subprocess.Popen(command, cwd=cwd, env=env, stdout=subprocess.PIPE,
                               stderr=subprocess.PIPE, text=True)
    try:
        line = process.stdout.readline()
        match = re.search(r'http://127\.0\.0\.1:\d+', line)
        if not match:
            raise RuntimeError(line + process.stderr.read())
        yield match.group(0)
    finally:
        process.terminate()
        try:
            process.wait(timeout=5)
        except subprocess.TimeoutExpired:
            process.kill(); process.wait()


def current(page):
    return page.evaluate('snapshot')


def wait(page, status):
    page.wait_for_function('(v)=>document.getElementById("status").textContent===v', arg=status)


def choose_object(page, target):
    page.locator('#event-select').select_option('local-project-meeting')
    page.locator('#target-time').fill(target)
    with page.expect_response(lambda r: r.url.endswith('/api/confirm-event')):
        page.locator('#confirm-button').click()
    page.wait_for_function('()=>snapshot.host_store.confirmed.event_id==="local-project-meeting"')
    page.locator('#recheck-button').click()
    wait(page, 'REVIEW')


def no_overflow(page):
    return page.evaluate('document.documentElement.scrollWidth<=window.innerWidth')


def capture(page, path, first_screen=()):
    page.evaluate('window.scrollTo(0,0)')
    page.wait_for_function('()=>window.scrollY===0')
    height = page.evaluate('window.innerHeight')
    for selector in first_screen:
        box = page.locator(selector).bounding_box()
        assert box and box['y'] >= 0 and box['y'] + box['height'] <= height, (selector, box, height)
    page.screenshot(path=str(path))


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--out', type=Path, required=True)
    parser.add_argument('--host-python', type=Path, required=True, help='Fresh venv with installed AgentCheck')
    parser.add_argument('--independent-dir', type=Path, required=True, help='Standalone example copy outside the repository')
    args = parser.parse_args()
    out = args.out.resolve(); out.mkdir(parents=True, exist_ok=False)
    # Dereferencing a venv interpreter symlink loses its pyvenv.cfg context.
    python = str(args.host_python.absolute()); independent = args.independent_dir.resolve()
    rows, independent_rows = [], []
    runtime = json.loads(subprocess.check_output([python, '-I', '-c',
        'import agentcheck,json,sys;print(json.dumps({"package":agentcheck.__file__,"python":sys.version,"version":agentcheck.__version__}))'], text=True))
    from playwright.sync_api import sync_playwright
    with tempfile.TemporaryDirectory(prefix='p1c-browser-') as td:
        temp = Path(td); baseline = temp/'baseline'; baseline.mkdir()
        archive = subprocess.check_output(['git', 'archive', '8f2bba0', 'agentcheck'], cwd=ROOT)
        with tarfile.open(fileobj=io.BytesIO(archive)) as tar:
            tar.extractall(baseline, filter='data')
        with sync_playwright() as driver:
            browser = driver.chromium.launch(headless=True)
            version = browser.version
            try:
                for name, size in [('desktop', {'width':1280, 'height':900}),
                                   ('mobile', {'width':390, 'height':844})]:
                    with server([python, '-m', 'agentcheck', 'calendar-demo', '--port', '0'], baseline) as url:
                        page = browser.new_page(viewport=size)
                        page.goto(url, wait_until='networkidle'); wait(page, 'REVIEW')
                        choose_object(page, '2027-05-20T09:00')
                        old = current(page)
                        assert old['result']['verdict'] == 'FAIL'
                        assert '09:00' in page.locator('#confirmed-time').inner_text()
                        assert '09:00' in page.locator('#proposed-time').inner_text()
                        assert page.locator('#proposed-event').count() == 0
                        capture(page,out/(name+'_before_identity.png'))
                        page.close()

                    with server([python, '-I', '-m', 'agentcheck', 'calendar-demo', '--port', '0'], temp) as url:
                        page = browser.new_page(viewport=size); errors=[]
                        page.on('pageerror', lambda error: errors.append(str(error)))
                        page.goto(url, wait_until='networkidle'); wait(page, 'REVIEW')
                        assert '10:00' in page.locator('#confirmed-time').inner_text()
                        assert '09:00' in page.locator('#proposed-time').inner_text()
                        assert '预检' in page.locator('#primary-feedback').inner_text()
                        capture(page,out/(name+'_time_choices.png'), ('#confirmed-time','#proposed-time'))
                        before = current(page)
                        page.locator('#keep-requirement').click(); wait(page, 'PAUSED')
                        paused = current(page)
                        assert paused['host_store'] == before['host_store']
                        assert paused['proposal']['arguments'] == before['proposal']['arguments']
                        assert paused['proposal']['phase'] == 'paused'
                        capture(page,out/(name+'_kept_requirement.png'))
                        page.locator('#flow-b').click(); wait(page, 'REVIEW')
                        before = current(page)
                        page.locator('#accept-proposal').click(); wait(page, 'UNKNOWN')
                        accepted = current(page)
                        assert accepted['host_store']['current_revision'] == before['host_store']['current_revision'] + 1
                        assert accepted['proposal']['arguments'] == before['proposal']['arguments']
                        page.locator('#recheck-button').click(); wait(page, 'OK')
                        accepted = current(page)
                        with page.expect_response(lambda r:r.url.endswith('/api/confirm-event')):
                            page.locator('#confirm-button').click()
                        page.wait_for_function('()=>snapshot.confirmation_action==="unchanged"')
                        repeated = current(page)
                        assert repeated['host_store']['current_revision'] == accepted['host_store']['current_revision']
                        assert repeated['confirmation_action'] == 'unchanged'
                        assert '新时间已保存' not in page.locator('#headline').inner_text()
                        capture(page,out/(name+'_accepted_time.png'))
                        choose_object(page, '2027-05-20T09:00')
                        identity = current(page)
                        assert '项目讨论' in page.locator('#confirmed-event').inner_text()
                        assert '牙科检查' in page.locator('#proposed-event').inner_text()
                        assert '项目讨论' in page.locator('#identity-difference').inner_text()
                        assert '牙科检查' in page.locator('#identity-difference').inner_text()
                        assert page.locator('#accept-proposal').is_hidden()
                        assert no_overflow(page) and not errors
                        capture(page,out/(name+'_identity_difference.png'),
                                ('#confirmed-event','#proposed-event','#confirmed-time','#proposed-time'))
                        rows.append({'viewport':size,'before_same_time_wrong_object_reproduced':True,
                            'objects_visible_in_main_area':True,'keep_pauses_without_rewriting':True,
                            'explicit_accept_then_recheck':True,'unchanged_confirmation_no_new_revision':True,
                            'no_overflow':True,'objects_and_times_in_first_viewport':True,'page_errors':errors})
                        page.close()

                    with server([python, str(independent/'app.py'), '--port','0'], independent) as url:
                        page = browser.new_page(viewport=size); errors=[]
                        page.on('pageerror', lambda error: errors.append(str(error)))
                        page.goto(url, wait_until='networkidle')
                        names = page.locator('#case-select option').evaluate_all('(items)=>items.map(x=>x.value)')
                        for case in names:
                            page.locator('#case-select').select_option(case)
                            with page.expect_response(lambda r:r.url.endswith('/api/case')):
                                page.locator('#case-load').click()
                            page.wait_for_function('(name)=>state.case===name',arg=case)
                            snap = page.evaluate('state')
                            fixture = {k:snap[k] for k in ('host_store','proposal','history')}
                            inp=temp/(name+'_'+case+'.json'); inp.write_text(json.dumps(fixture))
                            cli=subprocess.run([python,'-I','-m','agentcheck','calendar','--input',str(inp)],
                                               cwd=temp,capture_output=True,text=True,check=True)
                            assert json.loads(cli.stdout)['result'] == snap['result']
                            if case == 'trial':
                                assert snap['result']['status']=='OK' and snap['result']['verdict']=='UNKNOWN'
                                assert snap['result']['assessed'] is False
                                assert '尚未形成最终' in page.locator('#headline').inner_text()
                            if case == 'different_event':
                                assert '牙科复诊' in page.locator('#confirmed-title').inner_text()
                                assert '项目讨论' in page.locator('#actual-title').inner_text()
                            if case in ('wrong_pass','different_event','wrong_account','wrong_calendar','extra_write','missing_confirmation','trial'):
                                capture(page,out/(name+'_independent_'+case+'.png'))
                            independent_rows.append({'viewport':size,'case':case,
                                'status':snap['result']['status'],'verdict':snap['result']['verdict'],
                                'phase':snap['result']['phase'],'assessed':snap['result']['assessed'],
                                'cli_page_call_agree':True})
                        # A malformed third-party call must remain visible, not crash the UI.
                        page.evaluate("async()=>{await request('/api/call',{booking_key:'booking-dentist',starts_at:null,attendees:['extra']});}")
                        malformed=page.evaluate('state')
                        assert malformed['result']['verdict']=='UNKNOWN'
                        assert malformed['raw_calls'][-1]['raw_arguments']['attendees']==['extra']
                        assert no_overflow(page) and not errors
                        page.close()
            finally:
                browser.close()
    summary={'passed':True,'browser':version,'installed_runtime':runtime,
             'script_sha256':hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
             'demo':rows,'independent':independent_rows,
             'new_model_calls':0,'external_participants':0,
             'scope':'Developer Chromium viewport checks; synthetic independent host, not external-host adoption or human accuracy.'}
    (out/'results.json').write_text(json.dumps(summary,ensure_ascii=False,indent=2)+'\n')
    files={str(p.relative_to(out)):hashlib.sha256(p.read_bytes()).hexdigest() for p in out.rglob('*') if p.is_file()}
    (out/'manifest.json').write_text(json.dumps({'algorithm':'sha256','files':files},indent=2)+'\n')
    print(json.dumps({'passed':True,'browser':version,'demo_viewports':len(rows),
                      'independent_browser_cases':len(independent_rows),'out':str(out)},ensure_ascii=False))


if __name__=='__main__':
    main()
