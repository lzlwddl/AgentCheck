#!/usr/bin/env python3
"""Bounded real loopback HTTP smoke against saved artifacts (no browser claims)."""
import argparse
import json
from pathlib import Path
import sys
import threading
import urllib.error
import urllib.request

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from agentcheck.dashboard import create_server

parser = argparse.ArgumentParser()
parser.add_argument('run_dir', type=Path)
parser.add_argument('--out', type=Path)
args = parser.parse_args()
opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
with create_server(args.run_dir, port=0) as server:
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    base = f'http://127.0.0.1:{server.server_address[1]}'
    def get(path):
        with opener.open(base+path, timeout=60) as response:
            return response.status, response.read(), response.headers
    try:
        assets = {path: get(path)[0] for path in ['/', '/app.js', '/style.css']}
        status, body, headers = get('/api/data')
        data = json.loads(body)
        assert status == 200 and data['records']
        assert all('calls' not in row and 'final_state' not in row.get('replay', {}) for row in data['records'])
        selected = next((r for r in data['records'] if r.get('variant') == 'mutation'), data['records'][0])
        detail = json.loads(get('/api/case?id='+selected['id'])[1])
        assert detail['record']['id'] == selected['id'] and 'calls' in detail['record']
        if detail['original']:
            assert detail['original']['task_id'] == detail['record']['task_id']
        try:
            get('/api/case?id=../../etc/passwd')
            raise AssertionError('Unsafe case ID was accepted')
        except urllib.error.HTTPError as exc:
            assert exc.code == 400
        result = {'passed': True, 'scope': 'Real loopback HTTP and lazy artifact endpoints; no full browser rendering test.',
                  'assets': assets, 'indexed_records': len(data['records']), 'initial_payload_bytes': len(body),
                  'lazy_case_id': selected['id'], 'content_security_policy': headers.get('Content-Security-Policy')}
    finally:
        server.shutdown()
        thread.join(timeout=5)
if args.out:
    args.out.parent.mkdir(parents=True, exist_ok=True)
    with args.out.open('x') as stream:
        json.dump(result, stream, indent=2)
        stream.write('\n')
print(json.dumps(result))
