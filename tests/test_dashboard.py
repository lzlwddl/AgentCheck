"""HTTP protocol tests use an in-memory socket, requiring no network permission."""
import io
import json
import tempfile
import unittest
from pathlib import Path

from agentcheck.dashboard import HTML, JS, create_server, handler_for, load_data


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
        self.record = {'id': 'case-1', 'task_id': '<script>alert(1)</script>', 'benchmark': 'native', 'calls': [], 'verification': {'verdict': 'UNKNOWN'}}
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
        self.assertEqual(json.loads(body)['records'][0], self.record)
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
    def test_nonlocal_bind_rejected_before_socket_creation(self):
        for host in ['0.0.0.0', '192.168.1.1', '::1', 'example.com']:
            with self.assertRaises(ValueError):
                create_server(self.root, host=host)


if __name__ == '__main__':
    unittest.main()
