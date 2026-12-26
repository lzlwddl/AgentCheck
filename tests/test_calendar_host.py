"""P1a host/CLI/view integration. No listening sockets or model requests."""
from copy import deepcopy
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from agentcheck.calendar_host import CalendarHost, example_input, render_page


ROOT = Path(__file__).resolve().parents[1]
NODE = os.environ.get('AGENTCHECK_NODE') or shutil.which('node')
if not NODE:
    candidate = Path('/home/lzlwddl/.vscode-server/bin/8a14f0cc1b08d531eb83255ea3764ae22aa932b5/node')
    NODE = str(candidate) if candidate.exists() else None


def bootstrap(html):
    return json.loads(re.search(r'<script type="application/json" id="agentcheck-data">(.*?)</script>', html, re.S).group(1))


def cli(*args):
    installed = os.environ.get('AGENTCHECK_TEST_INSTALLED') == '1'
    completed = subprocess.run([sys.executable, *(['-I'] if installed else []), '-m', 'agentcheck', *args],
                               cwd=tempfile.gettempdir() if installed else ROOT,
                               capture_output=True, text=True, timeout=30)
    if completed.returncode:
        raise AssertionError(completed.stderr)
    return json.loads(completed.stdout)


class CalendarHostIntegrationTests(unittest.TestCase):
    def test_default_example_catches_early_hour_with_bound_feedback(self):
        snap = CalendarHost(example_input(), local=True).snapshot()
        self.assertEqual(snap['result']['status'], 'REVIEW')
        self.assertEqual(snap['result']['diffs'][0]['delta_minutes'], -60)
        self.assertIsNotNone(snap['result']['evidence_explanation'])
        self.assertFalse(snap['capabilities']['real_calendar_write'])
        self.assertFalse(snap['capabilities']['interception'])

    def test_executor_cannot_replace_confirmed_store(self):
        host = CalendarHost(example_input(), local=True)
        before = host.snapshot()['host_store']
        with self.assertRaises(ValueError):
            host.receive_proposal({'proposal': host.proposal, 'host_store': {'current_revision': 99}})
        malicious = deepcopy(host.proposal)
        malicious['confirmed'] = {'start': '2027-05-20T09:00:00'}
        response = host.receive_proposal({'proposal': malicious})
        self.assertEqual(response['host_store'], before)
        self.assertNotEqual(response['result']['status'], 'OK')

    def test_receive_payloads_and_snapshots_are_copied(self):
        host = CalendarHost(example_input(), local=True)
        payload = {'proposal': deepcopy(host.proposal)}
        host.receive_proposal(payload)
        payload['proposal']['arguments']['event_id'] = 'changed-after-capture'
        snap = host.snapshot()
        snap['host_store']['confirmed']['revision'] = 500
        self.assertEqual(host.snapshot()['host_store']['confirmed']['revision'], 1)
        self.assertEqual(host.proposal['arguments']['event_id'], 'demo-event')

    def test_executor_cannot_self_sign_or_replace_feedback_history(self):
        host = CalendarHost(example_input(), local=True)
        before = host.snapshot()['history']
        for forged in ([], [{'proposal': host.proposal, 'receipt': {'passed': True}}]):
            with self.assertRaises(ValueError):
                host.receive_proposal({'proposal': host.proposal, 'history': forged})
        response = host.receive_proposal({'proposal': deepcopy(host.proposal)})
        self.assertEqual(response['history'], before)

    def test_confirmation_requires_host_token(self):
        host = CalendarHost(example_input(), local=True)
        fields = {k: host.snapshot()['host_store']['confirmed'][k] for k in ('account_id','calendar_id','event_id','start','timezone')}
        for token in ('', None, 'executor-token'):
            with self.assertRaises(PermissionError):
                host.confirm(fields, token)
        self.assertEqual(host.snapshot()['host_store']['current_revision'], 1)

    def test_host_assigns_revision_and_executor_cannot_supply_it(self):
        host = CalendarHost(example_input(), local=True)
        fields = {k: host.snapshot()['host_store']['confirmed'][k] for k in ('account_id','calendar_id','event_id','start','timezone')}
        fields['start'] = '2027-05-20T09:00:00'
        with self.assertRaises(ValueError):
            host.confirm({**fields, 'revision': 99}, host.ui_token)
        response = host.confirm(fields, host.ui_token)
        self.assertEqual(response['host_store']['current_revision'], 2)
        self.assertEqual(response['host_store']['confirmed']['revision'], 2)
        self.assertEqual(response['result']['status'], 'UNKNOWN')  # old proposed authority
        proposal = deepcopy(host.proposal)
        proposal['confirmation_revision'] = 2
        self.assertEqual(host.receive_proposal({'proposal': proposal})['result']['status'], 'OK')

    def test_both_stale_versions_do_not_override_current_host_revision(self):
        fixture = example_input()
        fixture['host_store']['current_revision'] = 2
        fixture['proposal']['confirmation_revision'] = fixture['host_store']['confirmed']['revision'] = 1
        self.assertEqual(CalendarHost(fixture, local=True).snapshot()['result']['status'], 'UNKNOWN')

    def test_cli_and_export_share_exact_result(self):
        with tempfile.TemporaryDirectory() as tmp:
            page = Path(tmp) / 'calendar.html'
            snap = cli('calendar', '--html', str(page))
            embedded = bootstrap(page.read_text())
            self.assertEqual(embedded['snapshot'], snap)
            self.assertEqual(embedded['token'], '')
            self.assertEqual(snap['result']['status'], 'REVIEW')

    def test_replaceable_new_event_and_quarter_hour(self):
        fixture = example_input()
        fixture['history'] = []
        fixture['host_store']['confirmed'].update(event_id='new-visitor-meeting', start='2028-06-04T14:30:00')
        fixture['proposal']['arguments'].update(event_id='new-visitor-meeting', start_time='2028-06-04T14:45:00')
        with tempfile.TemporaryDirectory() as tmp:
            source, page = Path(tmp)/'input.json', Path(tmp)/'page.html'
            source.write_text(json.dumps(fixture))
            snap = cli('calendar', '--input', str(source), '--html', str(page))
            self.assertEqual(bootstrap(page.read_text())['snapshot']['result'], snap['result'])
            delta = [d for d in snap['result']['diffs'] if d['field'] == 'start_time'][0]
            self.assertEqual(delta['delta_minutes'], 15)
            self.assertIn('15 分钟', delta['reason'])
            self.assertIsNone(snap['result']['evidence_explanation'])

    def test_export_escapes_script_endings_and_uses_text_nodes(self):
        fixture = example_input()
        attack = '</script><img src=x onerror=globalThis.compromised=true>'
        fixture['proposal']['arguments']['event_id'] = attack
        page = render_page(CalendarHost(fixture, local=True).snapshot())
        self.assertNotIn(attack, page)
        self.assertEqual(bootstrap(page)['snapshot']['proposal']['arguments']['event_id'], attack)
        self.assertNotIn('.innerHTML', page)
        self.assertIn('.textContent=', page)

    @unittest.skipUnless(NODE, 'Node unavailable; browser DOM smoke not executed')
    def test_page_executes_and_displays_unsupported_field_even_with_no_missing(self):
        fixture = example_input()
        fixture['history'] = []
        fixture['proposal']['arguments'].update(start_time='2027-05-20T10:00:00', participants=['unexpected'])
        snapshot = CalendarHost(fixture, local=True).snapshot()
        self.assertEqual(snapshot['result']['missing'], [])
        self.assertEqual(snapshot['result']['status'], 'UNKNOWN')
        script = r'''
const fs=require('fs'),vm=require('vm'),html=fs.readFileSync(0,'utf8'),nodes={};
function element(){return {textContent:'',value:'',hidden:false,className:'',name:'',required:false,appendChild(){},replaceChildren(){},addEventListener(){}};}
const doc={getElementById(id){return nodes[id]||(nodes[id]=element());},createElement(){return element();}};
doc.getElementById('agentcheck-data').textContent=html.match(/id="agentcheck-data">([\s\S]*?)<\/script>/)[1];
const js=html.match(/<script>\s*([\s\S]*?)<\/script>/)[1];
vm.runInNewContext(js,{document:doc,JSON,console,FormData:function(){},fetch(){throw Error('No network allowed');}});
process.stdout.write(JSON.stringify(Object.fromEntries(Object.entries(nodes).map(([k,v])=>[k,v.textContent]))));
'''
        completed = subprocess.run([NODE, '-e', script], input=render_page(snapshot), text=True, capture_output=True, timeout=10)
        self.assertEqual(completed.returncode, 0, completed.stderr)
        visible = json.loads(completed.stdout)
        self.assertIn('participants', visible['missing'])
        self.assertEqual(json.loads(visible['raw-result']), snapshot['result'])

    def test_local_check_never_calls_model_or_network(self):
        with patch('urllib.request.urlopen', side_effect=AssertionError('network forbidden')), patch('socket.create_connection', side_effect=AssertionError('network forbidden')):
            snapshot = CalendarHost(example_input(), local=True).snapshot()
            render_page(snapshot)
        self.assertEqual(snapshot['extra_model_calls'], 0)
        self.assertEqual(snapshot['result']['model_calls'], 0)


if __name__ == '__main__':
    unittest.main()
