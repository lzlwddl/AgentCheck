"""Execute shipped page JS over host capability and time-label fixtures.

These DOM regressions do not claim Chromium or user acceptance, and never make
network/model calls. Core verdicts remain untouched and are rendered verbatim.
"""
from html.parser import HTMLParser
import json
import os
from pathlib import Path
import shutil
import subprocess
import unittest

from agentcheck.calendar_host import CalendarHost, example_input, render_page

NODE = os.environ.get('AGENTCHECK_NODE') or shutil.which('node')
if not NODE:
    candidate = Path('/home/lzlwddl/.vscode-server/bin/8a14f0cc1b08d531eb83255ea3764ae22aa932b5/node')
    NODE = str(candidate) if candidate.exists() else None

DOM = r"""
const vm=require('vm'),fs=require('fs'),html=fs.readFileSync(0,'utf8'),nodes={};
function element(){return {textContent:'',value:'',hidden:false,disabled:false,children:[],
appendChild(c){this.children.push(c)},replaceChildren(){this.children=[]},addEventListener(){}}}
const document={getElementById(id){return nodes[id]||(nodes[id]=element())},createElement:element};
document.getElementById('agentcheck-data').textContent=html.match(/id="agentcheck-data">([\s\S]*?)<\/script>/)[1];
vm.runInNewContext(html.match(/<script>\s*([\s\S]*?)<\/script>/)[1],{document,JSON,console,
fetch(){throw Error('Unexpected network')}});
process.stdout.write(JSON.stringify(nodes));
"""


class Ancestors(HTMLParser):
    def __init__(self):
        super().__init__()
        self.stack = []
        self.error_parents = None

    def handle_starttag(self, tag, attrs):
        ident = dict(attrs).get('id')
        if ident == 'error':
            self.error_parents = list(self.stack)
        if tag not in ('meta', 'input', 'br', 'hr', 'link'):
            self.stack.append((tag, ident))

    def handle_endtag(self, tag):
        for index in range(len(self.stack) - 1, -1, -1):
            if self.stack[index][0] == tag:
                self.stack = self.stack[:index]
                break


@unittest.skipUnless(NODE, 'Node unavailable; shipped-script DOM checks not executed')
class CalendarViewRecheckTests(unittest.TestCase):
    def fixture(self, kind='local_simulation'):
        state = CalendarHost(example_input()).snapshot()
        state['operation_source'] = {'kind': kind, 'label': '来源 ' + kind}
        state['capabilities'].update({
            'can_confirm': kind == 'local_simulation',
            'can_accept_proposal': kind == 'local_simulation',
            'can_keep_requirement': kind == 'local_simulation',
            'can_recheck_current': kind == 'local_simulation',
            'can_run_simulation': True, 'can_capture_proposal': kind == 'local_simulation',
            'read_only': kind != 'local_simulation',
        })
        state['capabilities']['recheck_unavailable_reason'] = '' if kind == 'local_simulation' else '请由原宿主重新捕获完整调用。'
        return state

    def dom(self, state):
        rendered = render_page(state, token='local-test-only')
        result = subprocess.run([NODE, '-e', DOM], input=rendered, capture_output=True,
                                text=True, timeout=10)
        self.assertEqual(result.returncode, 0, result.stderr)
        nodes = json.loads(result.stdout)
        self.assertEqual(json.loads(nodes['raw-result']['textContent']), state['result'])
        return nodes

    def labels(self, expected, proposed, *, expected_zone='Asia/Shanghai', proposed_zone='Asia/Shanghai',
               expected_fold=None, proposed_fold=None):
        state = self.fixture()
        state['host_store']['confirmed'].update(start=expected, timezone=expected_zone)
        state['proposal']['arguments'].pop('start_time', None)
        state['proposal']['arguments']['new_start_time'] = proposed
        state['proposal']['timezone'] = proposed_zone
        if expected_fold is not None:
            state['host_store']['confirmed']['fold'] = expected_fold
        if proposed_fold is not None:
            state['proposal']['fold'] = proposed_fold
        return self.dom(state)

    def test_same_day_same_zone_retains_short_labels(self):
        nodes = self.labels('2027-05-20T10:00:00', '2027-05-20T09:00:00')
        self.assertEqual(nodes['keep-requirement']['textContent'], '保留 10:00')
        self.assertEqual(nodes['accept-proposal']['textContent'], '改为 09:00')

    def test_next_day_same_clock_includes_both_dates(self):
        nodes = self.labels('2027-05-20T10:00:00', '2027-05-21T10:00:00')
        self.assertIn('5月20日', nodes['keep-requirement']['textContent'])
        self.assertIn('5月21日', nodes['accept-proposal']['textContent'])
        self.assertIn('5月21日', nodes['decision-copy']['textContent'])

    def test_different_year_includes_both_years(self):
        nodes = self.labels('2027-12-31T10:00:00', '2028-01-01T10:00:00')
        self.assertIn('2027年', nodes['keep-requirement']['textContent'])
        self.assertIn('2028年', nodes['accept-proposal']['textContent'])

    def test_different_seconds_are_visible_without_guessing_invalid_times(self):
        nodes = self.labels('2027-05-20T10:00:00', '2027-05-20T10:00:30')
        self.assertIn('10:00:00', nodes['keep-requirement']['textContent'])
        self.assertIn('10:00:30', nodes['accept-proposal']['textContent'])
        nodes = self.labels('2027-05-20T10:00:00', None)
        self.assertEqual(nodes['accept-proposal']['textContent'], '改为 尚未提供明确时刻')

    def test_same_clock_different_zone_includes_both_iana_names(self):
        nodes = self.labels('2027-05-20T10:00:00', '2027-05-20T10:00:00', proposed_zone='Asia/Tokyo')
        self.assertIn('Asia/Shanghai', nodes['keep-requirement']['textContent'])
        self.assertIn('Asia/Tokyo', nodes['accept-proposal']['textContent'])
        self.assertIn('Asia/Tokyo', nodes['decision-copy']['textContent'])

    def test_dst_fold_and_explicit_offsets_are_not_collapsed(self):
        nodes = self.labels('2027-11-07T01:30:00-04:00', '2027-11-07T01:30:00-05:00',
                            expected_zone='America/New_York', proposed_zone='America/New_York',
                            expected_fold=0, proposed_fold=1)
        for node, offset, fold in [('keep-requirement', '-04:00', 'fold=0'),
                                   ('accept-proposal', '-05:00', 'fold=1')]:
            self.assertIn(offset, nodes[node]['textContent'])
            self.assertIn(fold, nodes[node]['textContent'])
        self.assertIn('fold=0', nodes['confirmed-zone']['textContent'])
        self.assertIn('fold=1', nodes['proposed-zone']['textContent'])

    def test_naive_fold_difference_is_visible_without_inventing_offsets(self):
        nodes = self.labels('2027-11-07T01:30:00', '2027-11-07T01:30:00',
                            expected_zone='America/New_York', proposed_zone='America/New_York',
                            expected_fold=0, proposed_fold=1)
        self.assertIn('fold=0', nodes['keep-requirement']['textContent'])
        self.assertIn('fold=1', nodes['accept-proposal']['textContent'])
        self.assertNotIn('UTC', nodes['keep-requirement']['textContent'])

    def test_import_and_external_capture_are_read_only_but_new_simulation_is_explicit(self):
        for kind in ('imported_record', 'external_capture'):
            with self.subTest(kind=kind):
                state = self.fixture(kind)
                nodes = self.dom(state)
                self.assertEqual(nodes['source-label']['textContent'], state['operation_source']['label'])
                self.assertTrue(nodes['decision-actions']['hidden'])
                self.assertTrue(nodes['recheck-button']['hidden'])
                self.assertTrue(nodes['confirm-button']['disabled'])
                self.assertTrue(nodes['developer-panel']['hidden'])
                self.assertIn('只读', nodes['operation-note']['textContent'])
                self.assertIn('原宿主', nodes['recheck-unavailable']['textContent'])
                self.assertFalse(nodes['flow-panel']['hidden'])
                self.assertIn('新', nodes['flow-b']['textContent'])
                self.assertIn('不会', nodes['flow-help']['textContent'])

    def test_missing_capabilities_fail_closed_and_error_stays_outside_hidden_panels(self):
        state = self.fixture()
        state['capabilities'] = {}
        nodes = self.dom(state)
        for name in ('decision-actions', 'recheck-button', 'developer-panel', 'flow-panel'):
            self.assertTrue(nodes[name]['hidden'], name)
        self.assertTrue(nodes['confirm-button']['disabled'])
        parser = Ancestors()
        parser.feed(render_page(state, token='local-test-only'))
        self.assertIsNotNone(parser.error_parents)
        self.assertNotIn('live-panel', [ident for _, ident in parser.error_parents])
        self.assertNotIn('technical-details', [ident for _, ident in parser.error_parents])

    def test_individual_host_capability_restricts_visible_actions(self):
        state = self.fixture()
        state['capabilities']['can_accept_proposal'] = False
        state['capabilities']['can_recheck_current'] = False
        nodes = self.dom(state)
        self.assertFalse(nodes['keep-requirement']['hidden'])
        self.assertTrue(nodes['accept-proposal']['hidden'])
        self.assertFalse(nodes['decision-actions']['hidden'])
        self.assertTrue(nodes['recheck-button']['hidden'])
        self.assertTrue(nodes['recheck-button']['disabled'])


if __name__ == '__main__':
    unittest.main()
