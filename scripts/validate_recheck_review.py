"""Local Chromium regression for the fd8d53b recheck review.

This is an independently written developer check, not the unavailable review
author's AgentCheck_Recheck_Review.py. Inputs are synthetic. It never contacts
models, external services or calendars. Run with a Python having Playwright;
--installed-python selects the separate interpreter that serves AgentCheck.
All outputs must be new directories (normally under ignored artifacts/).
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
import selectors
import subprocess
import sys
import tarfile
import tempfile
import time


def write(path, value):
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + '\n', encoding='utf8')


def stable(snapshot):
    """Exclude only the measured duration, not decision tokens or evidence."""
    return {k: v for k, v in snapshot.items() if k != 'timing_ms'}


@contextmanager
def server(repo, python, out, name, fixture=None, installed=False):
    cwd = out if installed else repo
    cmd = [str(python), '-u', '-m', 'agentcheck', 'calendar-demo', '--port', '0']
    if fixture:
        cmd += ['--input', str(fixture)]
    stderr = (out / (name + '.stderr.txt')).open('w', encoding='utf8')
    stdout_path = out / (name + '.stdout.txt')
    env = dict(os.environ)
    if installed:
        env.pop('PYTHONPATH', None)
    proc = subprocess.Popen(cmd, cwd=cwd, stdout=subprocess.PIPE, stderr=stderr,
                            text=True, env=env)
    lines = []
    try:
        ready = selectors.DefaultSelector()
        ready.register(proc.stdout, selectors.EVENT_READ)
        deadline = time.monotonic() + 20
        url = None
        while time.monotonic() < deadline:
            if not ready.select(timeout=1):
                if proc.poll() is not None:
                    break
                continue
            line = proc.stdout.readline()
            if not line:
                break
            lines.append(line)
            match = re.search(r'http://127\.0\.0\.1:\d+', line)
            if match:
                url = match.group(0)
                break
        ready.close()
        stdout_path.write_text(''.join(lines), encoding='utf8')
        if not url:
            raise RuntimeError('Local server did not start; see ' + str(stdout_path))
        yield url
    finally:
        proc.terminate()
        try:
            tail, _ = proc.communicate(timeout=5)
        except subprocess.TimeoutExpired:
            proc.kill()
            tail, _ = proc.communicate()
        with stdout_path.open('a', encoding='utf8') as stream:
            stream.write(tail or '')
        stderr.close()


def snap(page):
    return page.evaluate('()=>snapshot')


def post(page, path, payload):
    result = page.evaluate('''async ({path,payload})=>{
      const response=await fetch(path,{method:'POST',headers:{'Content-Type':'application/json',
        'X-AgentCheck-Session':bootstrap.token},body:JSON.stringify(payload)});
      const body=await response.json();if(response.ok)paint(body);
      else {const html=await(await fetch('/')).text();
        const doc=new DOMParser().parseFromString(html,'text/html');
        paint(JSON.parse(doc.getElementById('agentcheck-data').textContent).snapshot);}
      return {status:response.status,body};}''', {'path': path, 'payload': payload})
    return result


def decision(page, endpoint):
    return post(page, endpoint, {'decision_version': snap(page)['decision_version']})


def click_decision(page, selector, endpoint):
    with page.expect_response(lambda r: r.url.endswith(endpoint) and r.request.method == 'POST') as pending:
        page.locator(selector).click()
    response = pending.value
    body = response.json()
    if response.ok:
        page.wait_for_function('(version)=>snapshot.decision_version===version', arg=body['decision_version'])
    return {'status': response.status, 'body': body, 'via': 'visible_browser_button'}


def labels(page):
    return {key: page.locator('#' + key).inner_text() for key in
            ('keep-requirement', 'accept-proposal', 'decision-copy', 'confirmed-time',
             'proposed-time', 'confirmed-zone', 'proposed-zone', 'stage', 'source-label')}


def exercise(page, case):
    record = {'case': case, 'before': snap(page), 'requests': []}
    def call(path, payload):
        value = post(page, path, payload)
        record['requests'].append({'path': path, 'payload': payload, **value})
        return value
    if case == 'control_accept_recheck':
        a = click_decision(page, '#accept-proposal', '/api/accept-proposal')
        record['requests'].append({'path': '/api/accept-proposal', **a})
        b = click_decision(page, '#recheck-button', '/api/recheck-current')
        record['requests'].append({'path': '/api/recheck-current', **b})
        preserved = all(snap(page)['proposal'].get(k) == record['before']['proposal'].get(k)
                        for k in ('tool','account_id','calendar_id','timezone','fold','arguments'))
        record['recaptured_scope_and_full_arguments_preserved'] = preserved
        record['fixed'] = a['status'] == b['status'] == 200 and snap(page)['result']['status'] == 'OK' and preserved
    elif case == 'control_keep_pause':
        a = click_decision(page, '#keep-requirement', '/api/keep-requirement')
        record['requests'].append({'path': '/api/keep-requirement', **a})
        record['fixed'] = a['status'] == 200 and snap(page)['result']['status'] == 'PAUSED'
    elif case in ('account', 'tool', 'timezone'):
        proposal = deepcopy(snap(page)['proposal'])
        args = proposal['arguments']
        args['new_start_time' if 'new_start_time' in args else 'start_time'] = snap(page)['host_store']['confirmed']['start']
        proposal.update({'account': {'account_id': 'other-calendar-owner'},
                         'tool': {'tool': 'move_booking'},
                         'timezone': {'timezone': 'Asia/Tokyo'}}[case])
        call('/api/check', {'proposal': proposal})
        captured = snap(page)
        record['captured'] = captured
        record['recheck_button_unavailable'] = page.locator('#recheck-button').is_hidden() or page.locator('#recheck-button').is_disabled()
        a = decision(page, '/api/recheck-current')
        record['requests'].append({'path': '/api/recheck-current', **a})
        after = snap(page)
        readonly = a['status'] == 400 and stable(captured) == stable(after)
        preserved = (a['status'] == 200 and all(after['proposal'].get(k) == proposal.get(k)
                    for k in ('tool', 'account_id', 'calendar_id', 'timezone', 'fold', 'arguments'))
                    and after['result']['verdict'] == captured['result']['verdict'])
        record['fixed'] = (readonly and record['recheck_button_unavailable']) or preserved
        record['normalization_reproduced'] = (captured['result']['verdict'] in ('FAIL', 'UNKNOWN')
              and after['result']['verdict'] == 'PASS' and after['proposal'] != proposal)
        record['readonly_refusal_preserved_state'] = readonly
    elif case == 'import_accept_recheck':
        record['accept_button_unavailable'] = page.locator('#accept-proposal').is_hidden() or page.locator('#accept-proposal').is_disabled()
        before = snap(page)
        a = decision(page, '/api/accept-proposal')
        record['requests'].append({'path': '/api/accept-proposal', **a})
        after_accept = snap(page)
        b = decision(page, '/api/recheck-current')
        record['requests'].append({'path': '/api/recheck-current', **b})
        record['import_interruption_reproduced'] = a['status'] == 200 and b['status'] == 400
        record['fixed'] = ((a['status'] == b['status'] == 400 and stable(before) == stable(snap(page))
                            and record['accept_button_unavailable']) or
                           (a['status'] == b['status'] == 200 and snap(page)['result']['status'] == 'OK'))
        record['after_accept'] = after_accept
    elif case in ('date_labels', 'timezone_labels', 'local_date_labels', 'local_timezone_labels'):
        if case == 'local_date_labels':
            call('/api/confirm-event', {'event_id': 'demo-event', 'start': '2027-05-21T00:30:00', 'timezone': 'Asia/Shanghai'})
            call('/api/flow', {'flow': 'B'})
        elif case == 'local_timezone_labels':
            call('/api/flow', {'flow': 'B'})
        # Imported cases are read-only presentation fixtures; supplemental cases
        # use only the local synthetic tool entry and perform no calendar write.
        shown = labels(page)
        record['labels'] = shown
        visible_choice = page.locator('#decision-actions').is_visible()
        if case == 'local_date_labels':
            button_ok = (re.search(r'5\D*21', shown['keep-requirement']) and
                         re.search(r'5\D*20', shown['accept-proposal']))
            panel_ok = False
        elif case == 'date_labels':
            button_ok = (re.search(r'5\D*20', shown['keep-requirement']) and
                         re.search(r'5\D*21', shown['accept-proposal']))
            panel_ok = '2027-05-20' in shown['confirmed-time'] and '2027-05-21' in shown['proposed-time']
        else:
            button_ok = ('Asia/Shanghai' in shown['keep-requirement'] and 'Asia/Tokyo' in shown['accept-proposal'])
            panel_ok = 'Asia/Shanghai' in shown['confirmed-zone'] and 'Asia/Tokyo' in shown['proposed-zone']
        # Read-only imported operations must not offer decisions; full comparison
        # remains visible. If decisions are offered, their labels must disambiguate.
        record['fixed'] = bool(button_ok if visible_choice else panel_ok)
        record['ambiguous_buttons_reproduced'] = visible_choice and not button_ok
        record['visible_decision_buttons'] = visible_choice
    record['after'] = snap(page)
    record['labels'] = labels(page)
    record['no_horizontal_overflow'] = page.evaluate('()=>document.documentElement.scrollWidth<=innerWidth')
    return record


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--repo', type=Path, default=Path(__file__).resolve().parents[1])
    parser.add_argument('--installed-python', type=Path)
    parser.add_argument('--baseline', action='store_true', help='Archive fd8d53b; expect and record the six original defects')
    parser.add_argument('--baseline-ref', default='fd8d53b')
    parser.add_argument('--group', choices=['all', 'controls', 'normalization', 'import', 'labels', 'local-labels'], default='all')
    parser.add_argument('--out', required=True, type=Path)
    args = parser.parse_args()
    repo, out = args.repo.resolve(), args.out.resolve()
    out.mkdir(parents=True, exist_ok=False)
    # Preserve a virtualenv's executable symlink: resolving it selects base Python
    # and silently discards that environment's installed site-packages.
    python = args.installed_python.absolute() if args.installed_python else Path(sys.executable)
    cases = {'controls': ['control_accept_recheck', 'control_keep_pause'],
             'normalization': ['account', 'tool', 'timezone'], 'import': ['import_accept_recheck'],
             'labels': ['date_labels', 'timezone_labels'],
             'local-labels': ['local_date_labels', 'local_timezone_labels']}
    selected = sum(cases.values(), []) if args.group == 'all' else cases[args.group]
    from playwright.sync_api import sync_playwright
    with tempfile.TemporaryDirectory(prefix='agentcheck-recheck-') as directory:
        working = repo
        if args.baseline:
            if args.installed_python:
                parser.error('--baseline cannot select an installed interpreter')
            working = Path(directory) / 'baseline'
            working.mkdir()
            archive = subprocess.check_output(['git', 'archive', args.baseline_ref], cwd=repo)
            with tarfile.open(fileobj=io.BytesIO(archive)) as tar:
                tar.extractall(working, filter='data')
        cmd = [str(python), '-m', 'agentcheck', 'calendar', '--write-example', str(out / 'example.json')]
        env = dict(os.environ)
        if args.installed_python:
            env.pop('PYTHONPATH', None)
        selected_cwd = out if args.installed_python else working
        origin_code = """import hashlib,json,pathlib,agentcheck,agentcheck.calendar_host as host
root=pathlib.Path(agentcheck.__file__).parent
names=['calendar_host.py','calendar_tools.py','calendar_view.html','calendar_check.py','commands/calendar.py']
print(json.dumps({'package_file':str(agentcheck.__file__),'version':getattr(agentcheck,'__version__',None),
 'files':{n:hashlib.sha256((root/n).read_bytes()).hexdigest() for n in names}}))"""
        origin = subprocess.run([str(python), '-c', origin_code], cwd=selected_cwd,
                                capture_output=True, text=True, env=env)
        (out / 'package_origin.stdout.json').write_text(origin.stdout, encoding='utf8')
        (out / 'package_origin.stderr.txt').write_text(origin.stderr, encoding='utf8')
        if origin.returncode:
            raise RuntimeError('Cannot identify selected package; see captured stderr')
        result = subprocess.run(cmd, cwd=selected_cwd, capture_output=True, text=True, env=env)
        (out / 'write_example.stdout.txt').write_text(result.stdout, encoding='utf8')
        (out / 'write_example.stderr.txt').write_text(result.stderr, encoding='utf8')
        if result.returncode:
            raise RuntimeError('CLI write-example failed; see captured stderr')
        example = json.loads((out / 'example.json').read_text())
        fixture_paths = {'import_accept_recheck': out / 'example.json'}
        for name in ('date_labels', 'timezone_labels'):
            fixture = deepcopy(example)
            fixture['history'] = []
            fixture['proposal']['arguments']['start_time'] = '2027-05-21T10:00:00' if name == 'date_labels' else '2027-05-20T10:00:00'
            if name == 'timezone_labels':
                fixture['proposal']['timezone'] = 'Asia/Tokyo'
            fixture_paths[name] = out / (name + '.json')
            write(fixture_paths[name], fixture)
        fixture = deepcopy(example)
        fixture['events'] = [dict(event_id='demo-event', title='牙科检查（合成）', account_id='demo-account',
            calendar_id='demo-calendar', start='2027-05-20T10:00:00', timezone='Asia/Tokyo')]
        fixture_paths['local_timezone_labels'] = out / 'local_timezone_labels.json'
        write(fixture_paths['local_timezone_labels'], fixture)
        records = []
        with sync_playwright() as driver:
            browser = driver.chromium.launch(headless=True)
            version = browser.version
            try:
                for label, viewport in [('desktop', {'width':1280,'height':900}), ('mobile', {'width':390,'height':844})]:
                    for case in selected:
                        name = label + '_' + case
                        errors = []
                        record = {'case': case, 'viewport': viewport, 'fixed': False}
                        try:
                            with server(working, python, out, name, fixture_paths.get(case), bool(args.installed_python)) as url:
                                page = browser.new_page(viewport=viewport)
                                page.on('pageerror', lambda error: errors.append(str(error)))
                                page.goto(url, wait_until='networkidle')
                                record = exercise(page, case)
                                if not args.baseline:
                                    current = record['after']
                                    caps = current.get('capabilities', {})
                                    required = ('can_confirm','can_accept_proposal','can_keep_requirement','can_recheck_current')
                                    cap_ok = all(type(caps.get(key)) is bool for key in required)
                                    kind = current.get('operation_source', {}).get('kind')
                                    expected_kind = ('external_capture' if case in ('account','tool','timezone') else
                                        'imported_record' if case in ('import_accept_recheck','date_labels','timezone_labels') else 'local_simulation')
                                    cap_ok = cap_ok and kind == expected_kind
                                    if expected_kind in ('external_capture','imported_record'):
                                        cap_ok = cap_ok and caps.get('read_only') is True and all(caps.get(key) is False for key in required)
                                    record['source_and_capabilities_consistent'] = cap_ok
                                    record['fixed'] = record['fixed'] and cap_ok
                                page.screenshot(path=str(out / (name + '.png')), full_page=True)
                                record['viewport'] = viewport
                                page.close()
                        except Exception as exc:
                            record['exception'] = repr(exc)
                        record['page_errors'] = errors
                        record['fixed'] = bool(record['fixed'] and not errors and record.get('no_horizontal_overflow'))
                        if args.baseline:
                            if case.startswith('control_'):
                                record['expected_observation'] = record['fixed']
                            else:
                                record['expected_observation'] = bool(record.get('normalization_reproduced') or
                                    record.get('import_interruption_reproduced') or record.get('ambiguous_buttons_reproduced'))
                        else:
                            record['expected_observation'] = record['fixed']
                        write(out / (name + '.json'), record)
                        records.append(record)
            finally:
                browser.close()
        summary = {'passed': all(r['expected_observation'] for r in records), 'mode': 'baseline_reproduction' if args.baseline else 'fix_validation',
            'repo': str(repo), 'baseline_ref': args.baseline_ref if args.baseline else None,
            'installed_python': str(args.installed_python) if args.installed_python else None,
            'browser': version, 'script_sha256': hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
            'scope': 'Developer automated local Chromium checks. Synthetic inputs only. No external-user or model experiment.',
            'model_requests': 0, 'real_calendar_writes': 0,
            'primary_cases': ['control_accept_recheck','control_keep_pause','account','tool','timezone','import_accept_recheck','date_labels','timezone_labels'],
            'supplemental_cases': ['local_date_labels','local_timezone_labels'],
            'cases': [{k:r.get(k) for k in ('case','viewport','fixed','expected_observation','exception')} for r in records]}
        write(out / 'summary.json', summary)
        print(json.dumps(summary, ensure_ascii=False, indent=2))
        return 0 if summary['passed'] else 1


if __name__ == '__main__':
    raise SystemExit(main())
