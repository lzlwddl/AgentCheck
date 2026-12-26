"""Real Chromium acceptance, local only. Screenshots are captured, never drawn.

Requires optional Playwright and its Chromium binary. No model requests.
Run from any directory; outputs must be new. The pinned P1a baseline is copied
to a temporary directory to reproduce the missing-confirmation browser error.
"""
import argparse
from contextlib import contextmanager
from copy import deepcopy
import hashlib
import io
import json
from pathlib import Path
import re
import subprocess
import sys
import tarfile
import tempfile
import time

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from agentcheck.calendar_check import check_calendar
from agentcheck.calendar_host import example_input
from agentcheck.io import digest, seal, write_json


@contextmanager
def server(cwd, fixture=None):
    cmd = [sys.executable, '-m', 'agentcheck', 'calendar-demo', '--port', '0']
    if fixture:
        cmd += ['--input', str(fixture)]
    process = subprocess.Popen(cmd, cwd=cwd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    try:
        first = process.stdout.readline()
        match = re.search(r'http://127\.0\.0\.1:\d+', first)
        if not match:
            raise RuntimeError(first + process.stderr.read())
        yield match.group(0)
    finally:
        process.terminate()
        try:
            process.wait(timeout=5)
        except subprocess.TimeoutExpired:
            process.kill()
            process.wait()


def snapshot(page):
    return page.evaluate('snapshot')


def wait_status(page, status):
    page.wait_for_function('(s)=>document.getElementById("status").textContent===s', arg=status)


def comparison(s, temporary, name):
    fixture = {k: deepcopy(s[k]) for k in ('host_store', 'proposal', 'history')}
    inp = temporary / (name + '.json')
    inp.write_text(json.dumps(fixture))
    completed = subprocess.run([sys.executable, '-m', 'agentcheck', 'calendar', '--input', str(inp)],
                               cwd=ROOT, capture_output=True, text=True, check=True)
    cli = json.loads(completed.stdout)['result']
    pure = check_calendar(fixture['host_store'], fixture['proposal'], fixture['history'])
    assert cli == pure == s['result'], name
    changed = deepcopy(fixture['proposal'])
    changed.update(task_id='ignored', condition='shuffled', score=-12345, reward='shuffled')
    labeled = check_calendar(fixture['host_store'], changed, fixture['history'])
    without_receipt = check_calendar(fixture['host_store'], fixture['proposal'], [])
    for key in ('verdict', 'status', 'diffs', 'missing', 'unsupported'):
        assert labeled[key] == pure[key], (name, key)
        assert without_receipt[key] == pure[key], (name, key)
    no_authority = deepcopy(fixture['host_store'])
    no_authority.pop('confirmed', None)
    assert check_calendar(no_authority, fixture['proposal'], fixture['history'])['verdict'] == 'UNKNOWN'
    return {'case': name, 'status': pure['status'], 'cli_page_tool_result_equal': True,
            'label_invariant': True, 'receipt_absence_preserves_business': True,
            'missing_authority_unknown': True, 'input_hash': digest(fixture), 'model_calls': 0}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--out', type=Path, required=True)
    parser.add_argument('--baseline-ref', default='6e1c467')
    args = parser.parse_args()
    out = args.out.resolve()
    out.mkdir(parents=True, exist_ok=False)
    started = time.monotonic()
    results, matrices = [], []
    from playwright.sync_api import sync_playwright
    import importlib.metadata

    with tempfile.TemporaryDirectory(prefix='agentcheck-p1b-browser-') as name:
        temporary = Path(name)
        baseline = temporary / 'baseline'
        baseline.mkdir()
        archive = subprocess.check_output(['git', 'archive', args.baseline_ref, 'agentcheck'], cwd=ROOT)
        with tarfile.open(fileobj=io.BytesIO(archive)) as source:
            source.extractall(baseline, filter='data')
        missing = example_input()
        missing['host_store'].pop('confirmed')
        missing_path = temporary / 'missing.json'
        missing_path.write_text(json.dumps(missing))
        with sync_playwright() as driver:
            browser = driver.chromium.launch(headless=True)
            browser_version = browser.version
            try:
                # The very same missing-confirmation input on the pinned old UI.
                with server(baseline, missing_path) as url:
                    page = browser.new_page(viewport={'width': 1280, 'height': 900})
                    errors = []
                    page.on('pageerror', lambda error: errors.append(str(error)))
                    page.goto(url, wait_until='networkidle')
                    assert errors and any('account_id' in e for e in errors), errors
                    page.screenshot(path=str(out / 'before_missing_confirmation.png'), full_page=True)
                    results.append({'case': 'P1a_missing_confirmation', 'expected_failure_reproduced': True,
                                    'page_errors': errors, 'baseline': args.baseline_ref})
                    page.close()

                for label, viewport in [('desktop', {'width': 1280, 'height': 900}),
                                        ('mobile', {'width': 390, 'height': 844})]:
                    with server(ROOT) as url:
                        page = browser.new_page(viewport=viewport)
                        errors = []
                        page.on('pageerror', lambda error: errors.append(str(error)))
                        page.goto(url, wait_until='networkidle')
                        wait_status(page, 'REVIEW')
                        assert not page.locator('#technical-details').evaluate('(e)=>e.open')
                        assert '1 小时' in page.locator('#headline').inner_text()
                        assert '10:00' in page.locator('#confirmed-time').inner_text()
                        assert '09:00' in page.locator('#proposed-time').inner_text()
                        assert page.locator('#proposal-input').is_hidden()
                        b = snapshot(page)
                        matrices.append(comparison(b, temporary, label + '_B'))
                        page.screenshot(path=str(out / (label + '_B.png')), full_page=True)

                        page.locator('#flow-a').click()
                        wait_status(page, 'OK')
                        a = snapshot(page)
                        assert a['mode'] == 'historical_replay'
                        assert page.locator('#confirm-button').is_disabled()
                        assert not page.locator('#error').inner_text()
                        assert '10:00' in page.locator('#confirmed-time').inner_text()
                        assert '10:00' in page.locator('#proposed-time').inner_text()
                        page.locator('#timeline-panel > summary').click()
                        assert 'Dental check-up' in page.locator('#timeline').inner_text()
                        assert '5' in page.locator('#timeline').inner_text()
                        matrices.append(comparison(a, temporary, label + '_A'))
                        page.screenshot(path=str(out / (label + '_A.png')), full_page=True)

                        page.locator('#flow-c').click()
                        wait_status(page, 'REVIEW')
                        old = snapshot(page)
                        time_value = old['proposal']['arguments'].get('new_start_time', old['proposal']['arguments'].get('start_time'))
                        page.locator('#target-time').fill(time_value[:16])
                        page.locator('#confirm-button').click()
                        wait_status(page, 'UNKNOWN')
                        assert '待重新核对' in page.locator('#headline').inner_text()
                        stale = snapshot(page)
                        assert stale['host_store']['current_revision'] == old['host_store']['current_revision'] + 1
                        assert stale['proposal']['arguments'] == old['proposal']['arguments']
                        matrices.append(comparison(stale, temporary, label + '_C_stale'))
                        page.screenshot(path=str(out / (label + '_C_stale.png')), full_page=True)
                        page.locator('#recheck-button').click()
                        wait_status(page, 'OK')
                        current = snapshot(page)
                        assert current['proposal']['confirmation_revision'] == current['host_store']['current_revision']
                        assert current['proposal']['arguments'] == old['proposal']['arguments']
                        assert current['result']['evidence_explanation'] is None
                        matrices.append(comparison(current, temporary, label + '_C_current'))
                        page.screenshot(path=str(out / (label + '_C_current.png')), full_page=True)

                        # Bypass HTML date picker validation to test malformed upstream data.
                        before = deepcopy(current)
                        page.evaluate('''async()=>{await perform('/api/confirm-event', {
                            event_id:document.getElementById('event-select').value,
                            start:'2027-02-30T10:00:00',timezone:'Asia/Shanghai'});}''')
                        after = snapshot(page)
                        assert before['host_store'] == after['host_store']
                        assert before['result'] == after['result']
                        assert page.locator('#error').inner_text()
                        no_overflow = page.evaluate('document.documentElement.scrollWidth<=window.innerWidth')
                        assert no_overflow
                        assert not errors, errors
                        results.append({'case': label + '_ABC', 'passed': True, 'viewport': viewport,
                                        'page_errors': errors, 'no_horizontal_overflow': no_overflow,
                                        'invalid_confirmation_preserved_state': True})
                        page.close()

                    with server(ROOT, missing_path) as url:
                        page = browser.new_page(viewport=viewport)
                        errors = []
                        page.on('pageerror', lambda error: errors.append(str(error)))
                        page.goto(url, wait_until='networkidle')
                        wait_status(page, 'UNKNOWN')
                        assert '请先确认' in page.locator('#headline').inner_text()
                        assert page.locator('#confirm-button').is_enabled()
                        page.locator('#event-select').select_option(index=1)
                        page.locator('#target-time').fill('2027-05-20T10:00')
                        page.locator('#timezone').fill('Asia/Shanghai')
                        page.locator('#confirm-button').click()
                        page.wait_for_function('()=>snapshot.host_store.current_revision===2')
                        assert snapshot(page)['host_store']['confirmed']['start'] == '2027-05-20T10:00'
                        assert snapshot(page)['result']['status'] == 'UNKNOWN'
                        assert not errors, errors
                        page.screenshot(path=str(out / (label + '_missing_recovered.png')), full_page=True)
                        results.append({'case': label + '_missing_confirmation', 'passed': True,
                                        'page_errors': errors, 'form_recovered': True, 'new_revision': 2})
                        page.close()
            finally:
                browser.close()

    write_json(out / 'results.json', {'passed': True, 'browser': browser_version,
        'playwright': importlib.metadata.version('playwright'), 'cases': results, 'comparisons': matrices,
        'elapsed_seconds': time.monotonic() - started, 'model_requests': 0,
        'scope': 'Developer automated real Chromium checks on local synthetic tools and existing model replay; no outside-user trial.'})
    write_json(out / 'provenance.json', {'baseline': args.baseline_ref,
        'script_sha256': hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
        'source_sha256': {str(p.relative_to(ROOT)):hashlib.sha256(p.read_bytes()).hexdigest()
                          for p in [ROOT/'agentcheck/calendar_check.py', *sorted((ROOT/'agentcheck/_calendar').glob('*.py')), *sorted((ROOT/'agentcheck/commands').glob('*.py')), ROOT/'agentcheck/calendar_host.py',
                                    ROOT/'agentcheck/calendar_tools.py', ROOT/'agentcheck/calendar_view.html',
                                    ROOT/'agentcheck/cli.py']}})
    seal(out)
    print(json.dumps({'passed': True, 'browser': browser_version, 'checks': len(results),
                      'comparisons': len(matrices), 'out': str(out)}, ensure_ascii=False))


if __name__ == '__main__':
    main()
