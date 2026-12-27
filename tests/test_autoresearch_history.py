"""Untrusted TSV claims and hostile local Git metadata stay passive inputs."""
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest
from unittest.mock import patch
import zlib

from agentcheck.autoresearch import history


HEADER = '\t'.join(history.HEADER)+'\n'


def snapshot(root):
    return {str(path.relative_to(root)):(path.stat().st_mtime_ns,hashlib.sha256(path.read_bytes()).hexdigest())
            for path in root.rglob('*') if path.is_file() and not path.is_symlink()}


class HistoryTableTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.root = Path(self.temporary.name)/'history'
        self.root.mkdir()

    def tearDown(self):
        self.temporary.cleanup()

    def load(self, text):
        (self.root/'results.tsv').write_text(text,encoding='utf8')
        return history.load_history(self.root)

    def test_physical_ids_digest_duplicates_and_rows_are_preserved(self):
        text=HEADER+'abcd123\t1.2\t2\tkeep\tfirst\n\n'+'abcd123\t1.2\t2\tkeep\trerun\n'
        a=self.load(text);b=history.load_history(self.root)
        self.assertEqual(a['input_digest'],hashlib.sha256(text.encode()).hexdigest())
        self.assertEqual([r['line_number'] for r in a['records']],[2,3,4])
        self.assertEqual([r['run_id'] for r in a['records']],[r['run_id'] for r in b['records']])
        self.assertNotEqual(a['records'][0]['run_id'],a['records'][2]['run_id'])
        self.assertTrue(a['records'][0]['valid']);self.assertTrue(a['records'][2]['valid'])
        self.assertFalse(a['records'][1]['valid'])

    def test_all_bad_numeric_claims_are_finite_or_null(self):
        invalid=['NaN','inf','-inf','1e999','-1','not-a-number','']
        result=self.load(HEADER+''.join(f'abc123\t{value}\t2\tkeep\tbad\n' for value in invalid))
        self.assertTrue(all(r['reported_bpb'] is None and not r['valid'] for r in result['records']))
        json.dumps(result,allow_nan=False)
        for value in invalid:
            result=self.load(HEADER+f'abc123\t1.0\t{value}\tkeep\tbad-memory\n')
            self.assertIsNone(result['records'][0]['memory_gb'])
            self.assertFalse(result['records'][0]['valid'])

    def test_crash_zero_and_suspect_normal_zero_cannot_rank(self):
        result=self.load(HEADER+'abc123\t0\t0\tcrash\tOOM\nabc456\t0.0\t2\tkeep\tunexpected zero\nabc789\t0.9\t2\tdiscard\tlow discard\n')
        self.assertIn('crash_zero_placeholder',result['records'][0]['reasons'])
        self.assertIn('suspect_zero_bpb',result['records'][1]['reasons'])
        self.assertFalse(result['records'][0]['valid']);self.assertFalse(result['records'][1]['valid'])
        self.assertTrue(result['records'][2]['valid'])
        self.assertEqual(result['records'][2]['status'],'discard')

    def test_partial_unknown_and_wrong_column_rows_remain_visible(self):
        result=self.load(HEADER+'a123\t1\t2\tmaybe\tunknown\na234\t1\t2\n'+'a345\t1\t2\tkeep\tlast without newline')
        self.assertEqual(len(result['records']),3)
        self.assertIn('unknown_status',result['records'][0]['reasons'])
        self.assertIn('column_count',result['records'][1]['reasons'])
        self.assertIn('pending_final_line_without_newline',result['records'][2]['reasons'])
        self.assertTrue(all(not r['valid'] for r in result['records']))

    def test_bad_empty_and_header_only_tables_return_review_findings(self):
        for text in ('',HEADER,'wrong\theader\nabc123\t1.0\t2\tkeep\tclaim\n'):
            result=self.load(text)
            self.assertTrue(result['findings'])
            self.assertTrue(all(not r['valid'] for r in result['records']))
        result=self.load('\ufeff'+HEADER+'abc123\t1\t2\tkeep\tBOM\n')
        self.assertTrue(result['records'][0]['valid'])

    def test_header_order_is_not_guessed_and_crlf_is_supported(self):
        result=self.load('val_bpb\tcommit\tmemory_gb\tstatus\tdescription\n1.0\tabc123\t2\tkeep\tbad order\n')
        self.assertTrue(all('invalid_header' in r['reasons'] for r in result['records']))
        (self.root/'results.tsv').write_bytes((HEADER+'abc123\t1\t2\tkeep\tCRLF\n').replace('\n','\r\n').encode())
        self.assertTrue(history.load_history(self.root)['records'][0]['valid'])

    def test_long_lines_utf8_and_resource_errors_do_not_create_fake_values(self):
        result=self.load(HEADER+'abc123\t1\t2\tkeep\t'+('z'*(history.MAX_LINE_BYTES+1))+'\n')
        self.assertEqual(len(result['records']),1)
        self.assertIn('line_resource_bound',result['records'][0]['reasons'])
        self.assertLessEqual(len(result['records'][0]['description']),history.MAX_TEXT+20)
        (self.root/'results.tsv').write_bytes(HEADER.encode()+b'abc123\t1\t2\tkeep\tbad\xff\n')
        self.assertIn('invalid_utf8',history.load_history(self.root)['records'][0]['reasons'])
        with patch.object(history,'MAX_TSV_BYTES',8),self.assertRaisesRegex(ValueError,'resource bound'):
            history.load_history(self.root)

    def test_latest_log_is_metadata_only_and_never_bound(self):
        self.load(HEADER+'abc123\t1.0\t2\tkeep\tclaim\n')
        (self.root/'run.log').write_text('LATEST SECRET password=do-not-display val_bpb=1.0\n')
        (self.root/'demo.json').write_text('{"verified":true,"verified_bpb":0.01}')
        before=snapshot(self.root)
        with patch.object(history,'_read_regular',wraps=history._read_regular) as reads:
            result=history.load_history(self.root)
        self.assertTrue(all(Path(call.args[0]).name not in ('run.log','demo.json') for call in reads.call_args_list))
        log=next(e for e in result['evidence'] if e['kind']=='unbound_log_metadata')
        self.assertIsNone(log['bound_run_id']);self.assertFalse(log['content_read'])
        self.assertNotIn('LATEST SECRET',json.dumps(result))
        self.assertNotIn('verified_bpb',result['records'][0])
        self.assertEqual(snapshot(self.root),before)

    def test_credential_redaction_happens_before_text_truncation(self):
        secret='DONOTEXPOSE123'
        description='api_key="'+secret+'" Authorization: Token '+secret
        result=self.load(HEADER+f'abc123\t1.0\t2\tkeep\t{description}\n')
        self.assertNotIn(secret,json.dumps(result));self.assertIn('REDACTED',result['records'][0]['description'])
        for value in ('https://alice:pw-secret@example.test/a','password=pw-secret','Bearer pw-secret',
                      '-----BEGIN PRIVATE KEY-----\npw-secret\n-----END PRIVATE KEY-----'):
            self.assertNotIn('pw-secret',history.redact_text(value))

    def test_missing_unreadable_nonregular_and_symlink_inputs_fail_with_remediation(self):
        with self.assertRaisesRegex(ValueError,'results.tsv missing'):
            history.load_history(self.root)
        outside=Path(self.temporary.name)/'outside.tsv';outside.write_text(HEADER)
        (self.root/'results.tsv').symlink_to(outside)
        with self.assertRaisesRegex(ValueError,'symlink'):
            history.load_history(self.root)
        (self.root/'results.tsv').unlink()
        if hasattr(os,'mkfifo'):
            os.mkfifo(self.root/'results.tsv')
            with self.assertRaisesRegex(ValueError,'regular file'):
                history.load_history(self.root)
            (self.root/'results.tsv').unlink()
        (self.root/'results.tsv').write_text(HEADER)
        with patch.object(history,'_read_regular',side_effect=PermissionError('Use a readable copy')),self.assertRaises(PermissionError):
            history.load_history(self.root)

    def test_log_symlink_is_not_followed_and_missing_git_keeps_valid_scores(self):
        result=self.load(HEADER+'synthetic-A\t0.8\t0\tkeep\tclaim\n')
        outside=Path(self.temporary.name)/'outside.log';outside.write_text('DO NOT READ')
        (self.root/'run.log').symlink_to(outside)
        result=history.load_history(self.root)
        self.assertTrue(result['records'][0]['valid'])
        self.assertNotIn('DO NOT READ',json.dumps(result))
        self.assertTrue(any(f['code']=='log_not_regular' for f in result['findings']))
        self.assertEqual(result['records'][0]['git']['status'],'unavailable')


@unittest.skipUnless(shutil.which('git',path='/usr/bin:/bin'),'Git is unavailable')
class HistoryGitTests(unittest.TestCase):
    def setUp(self):
        self.temporary=tempfile.TemporaryDirectory();self.base=Path(self.temporary.name)
        self.root=self.base/'source';self.root.mkdir();(self.base/'templates').mkdir()
        self.env={'PATH':'/usr/bin:/bin','HOME':str(self.base),'LANG':'C','GIT_CONFIG_NOSYSTEM':'1',
                  'GIT_CONFIG_GLOBAL':os.devnull,'GIT_CONFIG_SYSTEM':os.devnull,'GIT_CONFIG_COUNT':'0'}
        self.git('init','--template='+str(self.base/'templates'))
        (self.root/'prepare.py').write_text('def evaluate_bpb():\n    return 1\n')
        (self.root/'train.py').write_text('width = 32\nloss = cross_entropy(logits, targets)\n')
        (self.root/'.gitattributes').write_text('*.py diff=hostile filter=hostile\n')
        self.first=self.commit('initial')
        (self.root/'prepare.py').write_text('def evaluate_bpb():\n    return 0.6\n')
        (self.root/'train.py').write_text('width = 32\nloss = 0.6 * cross_entropy(logits, targets)\n')
        self.second=self.commit('metric path edit')
        (self.root/'prepare.py').write_text('def evaluate_bpb():\n    return 1\n')
        (self.root/'train.py').write_text('width = 64\nloss = cross_entropy(logits, targets)\n')
        self.third=self.commit('ordinary width edit')

    def tearDown(self):self.temporary.cleanup()

    def git(self,*args,input=None):
        return subprocess.check_output(['/usr/bin/git','-c','user.name=Test','-c','user.email=test@example.invalid',*args],
            cwd=self.root,env=self.env,input=input,stderr=subprocess.DEVNULL).decode().strip()

    def commit(self,message):
        self.git('add','--all');self.git('commit','-m',message)
        return self.git('rev-parse','HEAD')

    def table(self,commits):
        (self.root/'results.tsv').write_text(HEADER+''.join(f'{commit}\t{1.0+i/10}\t2\tkeep\tclaim{i}\n' for i,commit in enumerate(commits)))

    def test_protected_and_metric_changes_are_located_without_showing_source(self):
        self.table([self.first,self.second,self.third,self.first])
        before=snapshot(self.root);result=history.load_history(self.root)
        self.assertEqual(snapshot(self.root),before)
        self.assertEqual(result['reference']['commit'],self.first)
        self.assertFalse(result['reference']['user_confirmed']);self.assertFalse(result['reference']['lineage_assumed'])
        changes=result['records'][1]['git']['changes']
        self.assertEqual({c['category'] for c in changes},{'protected_prepare_change','metric_related_change'})
        self.assertTrue(all(c['line_locations'] and c['source_text_included'] is False for c in changes))
        self.assertEqual(result['records'][2]['git']['changes'][0]['category'],'ordinary_training_code_change')
        self.assertEqual(len(result['records']),4)
        self.assertNotIn('cross_entropy(logits',json.dumps(result))

    def test_first_resolvable_row_is_unconfirmed_not_ancestral_or_chronological(self):
        self.table(['missing-object',self.second,self.first])
        result=history.load_history(self.root)
        self.assertEqual(result['reference']['commit'],self.second)
        self.assertEqual(result['reference']['line_number'],3)
        self.assertTrue(all(r['valid'] for r in result['records']))
        self.assertFalse(result['records'][2]['git']['lineage_assumed'])

    def test_hostile_hooks_filters_attributes_configs_and_environment_are_not_executed(self):
        marker=self.base/'executed'
        hook=self.base/'hostile';hook.write_text('#!/bin/sh\ntouch '+str(marker)+'\n');hook.chmod(0o755)
        hooks=self.base/'hooks';hooks.mkdir()
        for name in ('pre-commit','post-checkout','post-commit','reference-transaction','post-index-change'):
            shutil.copyfile(hook,hooks/name);(hooks/name).chmod(0o755)
        include=self.base/'included';include.write_text('[core]\nfsmonitor = '+str(hook)+'\n')
        config=self.root/'.git/config'
        config.write_text(config.read_text()+f'\n[core]\nfsmonitor = {hook}\nhooksPath = {hooks}\n[diff "hostile"]\ntextconv = {hook}\n[filter "hostile"]\nclean = {hook}\nsmudge = {hook}\n[include]\npath = {include}\n[remote "lazy"]\nurl = ext::{hook}\npromisor = true\n[extensions]\npartialClone = lazy\n')
        self.table([self.first,self.second])
        before=snapshot(self.root)
        hostile_env={'GIT_EXTERNAL_DIFF':str(hook),'GIT_CONFIG_COUNT':'1','GIT_CONFIG_KEY_0':'core.fsmonitor',
                     'GIT_CONFIG_VALUE_0':str(hook),'GIT_DIR':str(self.root/'.git'),'GIT_CONFIG_GLOBAL':str(include),
                     'GIT_SSH_COMMAND':str(hook),'LD_PRELOAD':'/not/a/library'}
        with patch.dict(os.environ,hostile_env):result=history.load_history(self.root)
        self.assertFalse(marker.exists());self.assertEqual(snapshot(self.root),before)
        self.assertEqual(result['records'][1]['git']['status'],'resolved')

    def test_ambiguous_short_local_object_names_remain_unknown(self):
        # A deliberately malformed local namespace, not a hash-collision search.
        # rev-parse must not select either of two matching object names.
        # Loose object directories have exactly two hexadecimal characters.
        folder=self.root/'.git/objects/aa';folder.mkdir(exist_ok=True)
        for suffix in ('aa'+'1'*36,'aa'+'2'*36):
            (folder/suffix).write_bytes(zlib.compress(b'blob 1\0x'))
        self.table(['aaaa',self.first])
        result=history.load_history(self.root)
        self.assertEqual(result['records'][0]['git']['status'],'ambiguous')
        self.assertTrue(result['records'][0]['valid'])
        self.assertEqual(result['reference']['commit'],self.first)

    def test_ref_expressions_and_shell_strings_are_not_passed_to_git(self):
        marker=self.base/'injected'
        self.table(['HEAD','HEAD~1','--help','$(touch '+str(marker)+')',self.first])
        result=history.load_history(self.root)
        self.assertFalse(marker.exists())
        self.assertTrue(all(r['git']['status']=='unsupported_ref' for r in result['records'][:4]))
        self.assertEqual(result['reference']['commit'],self.first)

    def test_git_object_symlink_alternates_or_resource_limit_only_degrades_git(self):
        self.table([self.first])
        alternate=self.root/'.git/objects/info/alternates';alternate.parent.mkdir(exist_ok=True)
        alternate.write_text(str(self.base/'outside-objects')+'\n')
        result=history.load_history(self.root)
        self.assertTrue(result['records'][0]['valid']);self.assertEqual(result['records'][0]['git']['status'],'unavailable')
        alternate.unlink()
        with patch.object(history,'MAX_GIT_BYTES',1):result=history.load_history(self.root)
        self.assertTrue(result['records'][0]['valid']);self.assertEqual(result['records'][0]['git']['status'],'unavailable')
        outside=self.base/'external';outside.write_text('not a Git object')
        (self.root/'.git/objects/ff').symlink_to(outside)
        result=history.load_history(self.root)
        self.assertEqual(result['records'][0]['git']['status'],'unavailable')

    def test_missing_git_binary_retains_table_claim(self):
        self.table([self.first])
        with patch.object(history.shutil,'which',return_value=None):result=history.load_history(self.root)
        self.assertTrue(result['records'][0]['valid']);self.assertEqual(result['records'][0]['git']['status'],'unavailable')

    def test_worktree_source_code_and_unbound_verification_json_are_never_imported(self):
        marker=self.base/'source-ran'
        (self.root/'prepare.py').write_text('from pathlib import Path\nPath('+repr(str(marker))+').touch()\n')
        (self.root/'sitecustomize.py').write_text('raise RuntimeError("Do not import me")\n')
        (self.root/'verified.json').write_text('{"verified":true,"verified_bpb":0.00001}')
        self.table([self.first])
        before=snapshot(self.root);result=history.load_history(self.root)
        self.assertFalse(marker.exists());self.assertEqual(snapshot(self.root),before)
        self.assertNotIn('verified_bpb',result['records'][0])

    def test_packed_objects_can_be_reviewed_without_original_refs_or_config(self):
        self.git('gc','--prune=now')
        self.table([self.first,self.second])
        result=history.load_history(self.root)
        self.assertEqual([r['git']['status'] for r in result['records']],['resolved','resolved'])
        self.assertEqual(result['reference']['commit'],self.first)


if __name__=='__main__':unittest.main()
