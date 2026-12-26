"""Read-only local Chromium verification of the two README decision flows.

Uses the installed CLI, real page buttons and a disposable loopback host. These
are developer regression flows over the built-in synthetic example, not users,
new business samples, model executions or actual calendar writes.
"""
from contextlib import contextmanager
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import tempfile
import traceback

from playwright.sync_api import sync_playwright

OUT = Path(__file__).resolve().parent
ROOT = OUT.parents[1]
PYTHON = ROOT / '.venv-repository-check/bin/python'


def write(name, value):
    (OUT / name).write_text(json.dumps(value, ensure_ascii=False, indent=2, sort_keys=True) + '\n')


@contextmanager
def server(cwd):
    env = dict(os.environ)
    env.pop('PYTHONPATH', None)
    process = subprocess.Popen([str(PYTHON), '-I', '-m', 'agentcheck', 'calendar-demo', '--port', '0'],
                               cwd=cwd, env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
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
            process.kill()
            process.wait()


def snap(page, name, status):
    page.wait_for_function('(expected)=>document.getElementById("status").textContent===expected', arg=status)
    state = page.evaluate('snapshot')
    assert state['result']['status'] == status
    assert state['capabilities']['real_calendar_write'] is False
    assert state['extra_model_calls'] == 0
    assert not page.locator('#error').inner_text()
    page.evaluate('window.scrollTo(0,0)')
    assert page.evaluate('document.documentElement.scrollWidth<=window.innerWidth')
    page.screenshot(path=str(OUT / (name + '.png')))
    write(name + '.json', state)
    return state


def click(page, selector, endpoint):
    with page.expect_response(lambda response: response.url.endswith(endpoint)) as response:
        page.locator(selector).click()
    assert response.value.status == 200, response.value.text()


def proposed_start(state):
    return state['proposal']['arguments']['new_start_time']


def main():
    rows = []
    runtime = json.loads(subprocess.check_output([str(PYTHON), '-I', '-c',
        'import agentcheck,hashlib,json;from pathlib import Path;'
        'p=Path(agentcheck.__file__).parent;'
        'print(json.dumps({"package":str(p),"version":agentcheck.__version__,"source_sha256":'
        '{str(f.relative_to(p)):hashlib.sha256(f.read_bytes()).hexdigest() '
        'for f in sorted(p.rglob("*")) if f.is_file() and f.suffix in (".py",".html")}}))'],
        cwd='/tmp', text=True))
    try:
        with tempfile.TemporaryDirectory(prefix='repository-readme-') as tmp, sync_playwright() as playwright:
            browser = playwright.chromium.launch(headless=True)
            version = browser.version
            try:
                for name, viewport in [('desktop', {'width': 1280, 'height': 900}),
                                       ('mobile', {'width': 390, 'height': 844})]:
                    with server(tmp) as url:
                        context = browser.new_context(viewport=viewport)
                        page = context.new_page()
                        errors = []
                        page.on('pageerror', lambda error: errors.append(str(error)))
                        page.goto(url)
                        initial = snap(page, name + '_01_review', 'REVIEW')
                        assert initial['result']['verdict'] == 'FAIL'
                        assert initial['result']['final_preflight'] == 'accepted'
                        assert initial['result']['retry_evidence'] == 'confirmed'
                        assert '10:00' in initial['host_store']['confirmed']['start']
                        assert '09:00' in proposed_start(initial)
                        assert page.locator('#primary-feedback').inner_text() == initial['result']['feedback_summary']
                        if name == 'desktop':
                            assert '09:00' in page.locator('#accept-proposal').inner_text()
                            click(page, '#accept-proposal', '/api/accept-proposal')
                            accepted = snap(page, 'desktop_02_accepted_unchecked', 'UNKNOWN')
                            assert accepted['proposal'] == initial['proposal']
                            assert accepted['host_store']['current_revision'] == initial['host_store']['current_revision'] + 1
                            assert '09:00' in accepted['host_store']['confirmed']['start']
                            assert accepted['proposal']['confirmation_revision'] != accepted['host_store']['current_revision']
                            assert accepted['result']['verdict'] == 'UNKNOWN'
                            click(page, '#recheck-button', '/api/recheck-current')
                            checked = snap(page, 'desktop_03_rechecked_ok', 'OK')
                            assert checked['result']['verdict'] == 'PASS'
                            assert checked['proposal']['arguments'] == initial['proposal']['arguments']
                            assert checked['proposal']['confirmation_revision'] == checked['host_store']['current_revision']
                            rows.append({'flow': 'desktop_accept_09_then_recheck', 'viewport': viewport,
                                         'statuses': ['REVIEW', 'UNKNOWN', 'OK'], 'passed': True,
                                         'proposal_unchanged_until_recheck': True, 'page_errors': errors})
                        else:
                            assert '10:00' in page.locator('#keep-requirement').inner_text()
                            click(page, '#keep-requirement', '/api/keep-requirement')
                            kept = snap(page, 'mobile_02_paused_keep_10', 'PAUSED')
                            assert kept['host_store'] == initial['host_store']
                            assert proposed_start(kept) == proposed_start(initial)
                            assert kept['proposal']['phase'] == 'paused'
                            assert {k: v for k, v in kept['proposal'].items() if k != 'phase'} == {
                                k: v for k, v in initial['proposal'].items() if k != 'phase'}
                            assert kept['history'] == initial['history']
                            assert '10:00' in page.locator('#confirmed-time').inner_text()
                            assert '没有最终调用' in page.locator('#proposed-time').inner_text()
                            rows.append({'flow': 'mobile_keep_10_pause_09_proposal', 'viewport': viewport,
                                         'statuses': ['REVIEW', 'PAUSED'], 'passed': True,
                                         'confirmation_unchanged': True, 'proposal_arguments_unchanged': True,
                                         'page_errors': errors})
                        assert not errors
                        context.close()
            finally:
                browser.close()
        write('results.json', {'passed': True, 'browser': version, 'flows': rows, 'model_calls': 0,
              'live_writes': 0, 'external_users': 0, 'additional_business_samples': 0,
              'scope': 'Two real Chromium developer flows over the existing synthetic README example; not user acceptance.'})
    except Exception:
        write('failure.json', {'passed': False, 'completed': rows, 'traceback': traceback.format_exc()})
        raise
    finally:
        write('provenance.json', {'host_python': str(PYTHON), 'installed_runtime': runtime,
              'readme_sha256': hashlib.sha256((ROOT / 'README.md').read_bytes()).hexdigest(),
              'driver_sha256': hashlib.sha256(Path(__file__).read_bytes()).hexdigest()})
        write('manifest.json', {'algorithm': 'sha256', 'files': {
              str(path.relative_to(OUT)): hashlib.sha256(path.read_bytes()).hexdigest()
              for path in sorted(OUT.rglob('*')) if path.is_file() and path.name != 'manifest.json'}})
    print(json.dumps({'passed': True, 'flows': len(rows), 'out': str(OUT)}))


if __name__ == '__main__':
    main()
