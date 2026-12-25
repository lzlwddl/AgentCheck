"""Bounded loopback HTTP acceptance of the synthetic host, never model/calendar I/O."""
import argparse
from copy import deepcopy
import json
from pathlib import Path
import re
import subprocess
import sys
import time
import urllib.error
import urllib.request


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--out', type=Path, required=True)
    args = parser.parse_args()
    if args.out.exists():
        parser.error('Output exists')
    started = time.monotonic()
    process = subprocess.Popen([sys.executable, '-m', 'agentcheck', 'calendar-demo', '--port', '0'],
                               stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    checks = []
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    try:
        line = process.stdout.readline().strip()
        url = re.search(r'http://127\.0\.0\.1:\d+', line)
        if not url:
            raise RuntimeError('Host did not start: ' + line + process.stderr.read())
        url = url.group(0)
        with opener.open(url, timeout=10) as response:
            html = response.read().decode()
            assert response.status == 200
        data = json.loads(re.search(r'id="agentcheck-data">(.*?)</script>', html, re.S).group(1))
        token = data['token']
        original = data['snapshot']

        def post(path, payload, use_token=True):
            headers = {'Content-Type': 'application/json', 'Origin': url}
            if use_token:
                headers['X-AgentCheck-Session'] = token
            request = urllib.request.Request(url + path, data=json.dumps(payload).encode(), headers=headers)
            try:
                with opener.open(request, timeout=10) as response:
                    return response.status, json.load(response)
            except urllib.error.HTTPError as exc:
                return exc.code, json.load(exc)

        checks.append({'check': 'real_GET_and_structured_payload', 'passed': original['result']['status'] == 'REVIEW'})
        status, _ = post('/api/check', {'proposal': original['proposal']}, use_token=False)
        checks.append({'check': 'reject_missing_host_user_session', 'passed': status == 403})
        status, _ = post('/api/check', {'proposal': original['proposal'], 'host_store': original['host_store']})
        checks.append({'check': 'executor_cannot_replace_confirmation', 'passed': status == 400})
        fields = {key: original['host_store']['confirmed'][key] for key in
                  ('account_id', 'calendar_id', 'event_id', 'start', 'timezone')}
        fields['start'] = original['proposal']['arguments']['start_time']
        status, updated = post('/api/confirm', fields)
        checks.append({'check': 'new_confirmation_marks_old_reference_unknown',
                       'passed': status == 200 and updated['host_store']['current_revision'] == 2
                       and updated['result']['status'] == 'UNKNOWN'})
        proposal = deepcopy(original['proposal'])
        proposal['confirmation_revision'] = 2
        status, current = post('/api/check', {'proposal': proposal})
        checks.append({'check': 'new_requirement_replaces_old_alert',
                       'passed': status == 200 and current['result']['status'] == 'OK'})
        proposal['arguments']['participants'] = ['extra-person']
        status, extra = post('/api/check', {'proposal': proposal})
        checks.append({'check': 'unverified_extra_write_is_visible',
                       'passed': status == 200 and extra['result']['status'] == 'UNKNOWN'
                       and 'arguments.participants' in extra['result']['unsupported']})
        assert all(c['passed'] for c in checks), checks
        report = {'passed': True, 'checks': checks, 'elapsed_seconds': time.monotonic() - started,
                  'model_calls': 0, 'real_calendar_writes': 0,
                  'scope': 'Synthetic loopback HTTP and host authority boundary; not full browser or real calendar integration'}
        args.out.parent.mkdir(parents=True, exist_ok=True)
        with args.out.open('x') as stream:
            json.dump(report, stream, ensure_ascii=False, indent=2)
            stream.write('\n')
        print(json.dumps(report, ensure_ascii=False))
    finally:
        process.terminate()
        try:
            process.wait(timeout=5)
        except subprocess.TimeoutExpired:
            process.kill()
            process.wait()


if __name__ == '__main__':
    main()
