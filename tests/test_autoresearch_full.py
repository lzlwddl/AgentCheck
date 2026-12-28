"""Bounded full-history Git pairs and CLI progress; no model or source execution."""
from copy import deepcopy
import hashlib
import json
from pathlib import Path
import shutil
import tempfile
import unittest
from unittest.mock import patch

from agentcheck.autoresearch import history,git_evidence,workflows
from agentcheck.autoresearch.quickstart import _FixtureGit,HEADER
from test_autoresearch_workflows import cli


def snapshot(root):
    return {str(p.relative_to(root)):(hashlib.sha256(p.read_bytes()).hexdigest(),p.stat().st_mtime_ns)
            for p in root.rglob('*') if p.is_file()}


class FullLimitTests(unittest.TestCase):
    def test_empty_full_history_does_not_claim_completed_comparisons_or_read_git(self):
        with tempfile.TemporaryDirectory() as temporary:
            root=Path(temporary);(root/'results.tsv').write_text(HEADER)
            with patch.object(git_evidence,'_view',side_effect=AssertionError('No Git for an empty table')):
                result=history.load_history(root,full=True)
        self.assertEqual(result['inspection']['selected_requested'],0)
        self.assertEqual(result['inspection']['initial_requested'],0)
        self.assertFalse(result['inspection']['history_complete'])

    def test_explicit_profiles_keep_passive_read_caps_and_quick_defaults(self):
        quick=history._git_limits();full=history._git_limits(True)
        self.assertEqual(quick,git_evidence.DEFAULT_LIMITS)
        self.assertEqual((full['MAX_GIT_SECONDS'],full['MAX_GIT_RECORDS'],full['MAX_GIT_COMMANDS']),
                         (120.,512,4096))
        for name in ('MAX_GIT_BYTES','MAX_GIT_FILES','MAX_BLOB_BYTES','MAX_BLOB_LINES'):
            self.assertEqual(full[name],quick[name])
        customized=history._git_limits(True,git_seconds=.1,max_git_records=3,max_git_commands=20)
        self.assertEqual(customized['MAX_GIT_RECORDS'],3)
        self.assertEqual(history._git_limits(),quick)

    def test_invalid_or_unscoped_limits_fail_before_reading_input(self):
        for arguments in ({'full':1},{'git_seconds':10},{'max_git_records':100},
                          {'max_git_commands':1000}):
            with self.subTest(arguments=arguments),self.assertRaises(ValueError):
                history.load_history('/nonexistent/should-not-be-read',**arguments)
        for key,values in {'git_seconds':(True,False,0,-1,.09,601,10**1000,float('inf'),float('nan'),'10'),
                           'max_git_records':(True,0,-1,4097,1.5,'100'),
                           'max_git_commands':(True,0,-1,65537,1.5,'100')}.items():
            for value in values:
                with self.subTest(key=key,value=value),self.assertRaises(ValueError):
                    history.load_history('/nonexistent/should-not-be-read',full=True,**{key:value})


@unittest.skipUnless(shutil.which('git',path='/usr/bin:/bin'),'Git unavailable')
class FullHistoryTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp=tempfile.TemporaryDirectory();cls.addClassCleanup(cls.temp.cleanup)
        cls.base=Path(cls.temp.name);cls.source=cls.base/'source';cls.source.mkdir()
        git=_FixtureGit('/usr/bin/git',cls.source)
        git('init','-q','--object-format=sha1','--template=')
        cls.commits=[]
        for index in range(1,71):
            (cls.source/'prepare.py').write_text('EVAL_TOKENS = '+('10000' if index<37 else '2500')+'\n')
            (cls.source/'train.py').write_text('MATRIX_LR = '+format(.04-index*.00001,'.5f')+'\n')
            git('add','--','prepare.py','train.py')
            git('commit','-q','-m','controlled full-history record '+str(index),step=index)
            cls.commits.append(git('rev-parse','HEAD'))

    def table(self,indices,claims=None):
        commits=[self.commits[i-1] for i in indices] if claims is None else claims
        (self.source/'results.tsv').write_text(HEADER+''.join(
            f'{commit}\t{1.1-i*.001:.6f}\t1.0\tkeep\tassigned control\n'
            for i,commit in enumerate(commits,1)))

    def test_selected_peer_and_initial_anchor_are_separate_and_readonly(self):
        self.table([1,37,38]);before=snapshot(self.source)
        result=history.load_history(self.source,full=True)
        rows=result['records'];last=rows[-1]['git'];initial=last['initial_comparison']
        self.assertEqual(last['reference_commit'],self.commits[36])
        self.assertEqual(initial['reference_commit'],self.commits[0])
        self.assertEqual(initial['reference_id'],rows[0]['run_id'])
        self.assertEqual(initial['reference_ordinal'],1)
        self.assertEqual(initial['comparison_status'],'complete')
        self.assertFalse(any(c['path']=='prepare.py' for c in last['changes']))
        change=next(c for c in initial['changes'] if c['path']=='prepare.py')
        fact=next(f for f in change['semantic']['facts'] if f.get('symbol')=='EVAL_TOKENS')
        self.assertEqual((fact['reference_value'],fact['current_value']),(10000,2500))
        self.assertEqual(rows[0]['git']['initial_comparison']['comparison_reason_code'],'no_distinct_reference')
        self.assertEqual(result['inspection']['selected_complete'],2)
        self.assertEqual(result['inspection']['initial_complete'],2)
        self.assertTrue(result['inspection']['history_complete'])
        self.assertEqual(snapshot(self.source),before)
        for info in (last,initial):
            self.assertTrue(all(change['source_text_included'] is False for change in info['changes']))
        self.assertNotIn('MATRIX_LR =',json.dumps(result))

    def test_more_than_quick_reference_cap_completes_only_under_explicit_full_mode(self):
        self.table(range(1,71));before=snapshot(self.source)
        full=history.load_history(self.source,full=True)
        inspection=full['inspection']
        self.assertTrue(inspection['history_complete'],inspection)
        self.assertEqual((inspection['selected_complete'],inspection['initial_complete']),(69,69))
        self.assertEqual(len(full['records']),70)
        quick=history.load_history(self.source)
        self.assertFalse(quick['inspection']['history_complete'])
        self.assertTrue(quick['inspection']['incomplete_record_ids'])
        self.assertTrue(quick['inspection']['incomplete_reason_counts'])
        self.assertEqual(quick['inspection']['limits'],git_evidence.DEFAULT_LIMITS)
        self.assertEqual(snapshot(self.source),before)

    def test_reference_and_command_exhaustion_remain_visible_without_losing_rows(self):
        self.table([1,2,37,38,39])
        for limits,code in (({'max_git_records':2},'git_ref_bound'),({'max_git_commands':6},'git_command_budget')):
            with self.subTest(limits=limits):
                result=history.load_history(self.source,full=True,**limits)
                self.assertEqual(len(result['records']),5)
                self.assertFalse(result['inspection']['history_complete'])
                self.assertIn(code,result['inspection']['incomplete_reason_counts'])
                self.assertTrue(result['inspection']['incomplete_record_ids'])
                self.assertTrue(any(row['git']['initial_comparison']['comparison_status']!='complete'
                                    for row in result['records'][1:]))

    def test_deadline_is_checked_even_when_blobs_are_already_cached(self):
        self.table([1,37,38])
        with patch.object(git_evidence._ObjectView,'check_deadline',side_effect=
                git_evidence._GitUnavailable('Controlled time bound reached.','git_time_budget')):
            result=history.load_history(self.source,full=True)
        self.assertFalse(result['inspection']['history_complete'])
        self.assertIn('git_time_budget',result['inspection']['incomplete_reason_counts'])
        self.assertEqual(len(result['records']),3)

    def test_unavailable_initial_is_never_replaced_by_later_resolvable_commit(self):
        self.table([1,37,38],['1234567890abcdef'*2+'12345678',self.commits[36],self.commits[37]])
        result=history.load_history(self.source,full=True);rows=result['records']
        last=rows[-1]['git'];initial=last['initial_comparison']
        self.assertEqual(last['comparison_status'],'complete')
        self.assertEqual(initial['reference_id'],rows[0]['run_id'])
        self.assertIsNone(initial['reference_commit'])
        self.assertEqual(initial['comparison_reason_code'],'reference_missing')
        self.assertFalse(result['inspection']['history_complete'])
        self.assertIn('initial_reference_missing',[item['code'] for item in rows[-1]['missing_evidence_details']])

    def test_same_commit_comparisons_reuse_work_without_aliasing_facts(self):
        self.table([1,37,37])
        with patch.object(git_evidence,'_changes',wraps=git_evidence._changes) as compare:
            result=history.load_history(self.source,comparison='initial',full=True)
        self.assertEqual(compare.call_count,1)
        rows=result['records'];earlier=deepcopy(rows[1]['git'])
        rows[2]['git']['initial_comparison']['changes'][0]['semantic']['facts'][0]['current_value']=987654
        self.assertEqual(rows[1]['git'],earlier)
        self.assertNotEqual(rows[2]['git']['changes'][0]['semantic']['facts'][0]['current_value'],987654)

    def test_manual_pair_never_claims_full_history_and_does_not_inspect_unselected_rows(self):
        self.table([1,37,38,39]);result=history.load_history(self.source,pair=(2,3),full=True)
        self.assertEqual(result['inspection']['scope'],'selected_pair')
        self.assertTrue(result['inspection']['inspection_complete'])
        self.assertFalse(result['inspection']['history_complete'])
        for ordinal in (1,2,4):
            info=result['records'][ordinal-1]['git']
            self.assertEqual(info['selection_status'],'not_selected')
            self.assertEqual(info['initial_comparison']['selection_status'],'not_selected')

    def test_progress_contains_counts_and_limits_without_source_or_claim_text(self):
        self.table([1,37,38]);events=[]
        result=history.load_history(self.source,full=True,progress=events.append)
        self.assertEqual(events[0]['phase'],'start');self.assertEqual(events[-1]['phase'],'done')
        self.assertEqual(events[-1]['completed_records'],3)
        self.assertEqual(events[-1]['selected_complete'],2)
        self.assertEqual(events[-1]['initial_complete'],2)
        self.assertNotIn(self.commits[0],json.dumps(events))
        self.assertNotIn('assigned control',json.dumps(events))
        self.assertEqual(result['inspection']['mode'],'full')

    def test_full_mode_keeps_object_and_blob_bounds(self):
        self.table([1,37,38])
        with patch.object(history,'MAX_GIT_BYTES',1):
            result=history.load_history(self.source,full=True)
        self.assertFalse(result['inspection']['history_complete'])
        self.assertEqual(result['inspection']['limits']['MAX_GIT_BYTES'],1)
        self.assertTrue(result['inspection']['incomplete_reason_counts'])
        with patch.object(history,'MAX_BLOB_LINES',0):
            result=history.load_history(self.source,full=True)
        self.assertFalse(result['inspection']['history_complete'])
        self.assertIn('blob_line_bound',result['inspection']['incomplete_reason_counts'])

    def test_cli_full_progress_is_on_stderr_and_limits_are_passive(self):
        self.table([1,37,38]);before=snapshot(self.source)
        out=self.base/'cli-full'
        result=cli(['autoresearch','report',self.source,'--full','--git-seconds','20',
                    '--max-git-records','20','--max-git-commands','100','--out',out],self.base)
        self.assertEqual(result.returncode,0,result.stderr)
        self.assertIn('完整历史审查',result.stderr);self.assertIn('3/3',result.stderr)
        self.assertIn('HTML:',result.stdout);self.assertNotIn('完整历史审查',result.stdout)
        self.assertEqual(snapshot(self.source),before)
        invalid=self.base/'invalid-limit-output'
        failure=cli(['autoresearch','report',self.source,'--git-seconds','20','--out',invalid],self.base)
        self.assertNotEqual(failure.returncode,0);self.assertIn('--full',failure.stderr)
        self.assertFalse(invalid.exists())


if __name__=='__main__':
    unittest.main()
