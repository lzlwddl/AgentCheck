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
        self.assertEqual(result['records'][0]['git']['file_coverage'],'unknown')
        self.assertIsNone(result['records'][0]['git']['reference_paths_found'])
        self.assertIsNone(result['records'][0]['git']['current_paths_found'])

    def test_load_table_reads_only_tsv_and_initial_gap_has_a_machine_reason(self):
        (self.root/'results.tsv').write_text(HEADER+'api_key=NEVEREXPOSE\t1\t2\tkeep\tclaim\n')
        (self.root/'run.log').write_text('not bound and not read')
        (self.root/'verified.json').write_text('{"verified":true,"verified_bpb":0.01}')
        with (patch.object(history,'_git_evidence',side_effect=AssertionError('No Git for table')),
             patch.object(history,'_log_metadata',side_effect=AssertionError('No log for table')),
             patch.object(history,'_read_regular',wraps=history._read_regular) as reads):
            result=history.load_table(self.root)
        self.assertEqual([Path(call.args[0]).name for call in reads.call_args_list],['results.tsv'])
        row=result['records'][0]
        self.assertNotIn('git',row);self.assertNotIn('NEVEREXPOSE',json.dumps(result))
        self.assertEqual([gap['code'] for gap in row['missing_evidence_details']],['unbound_reevaluation'])
        self.assertEqual(row['missing_evidence'],[gap['detail'] for gap in row['missing_evidence_details']])
        self.assertFalse(any('git' in finding['code'] for finding in result['findings']))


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
        return subprocess.check_output(['/usr/bin/git','-c','user.name=Test','-c','user.email=test@example.invalid',
            '-c','maintenance.auto=false','-c','gc.auto=0','-c','commit.gpgsign=false','-c','core.hooksPath='+os.devnull,*args],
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

    def test_initial_eligible_claim_is_unconfirmed_and_not_replaced_for_git_convenience(self):
        self.table(['missing-object',self.second,self.first])
        result=history.load_history(self.root)
        self.assertIsNone(result['reference']['commit'])
        self.assertEqual(result['reference']['claimed_commit'],'missing-object')
        self.assertEqual(result['reference']['line_number'],2)
        self.assertTrue(all(r['valid'] for r in result['records']))
        self.assertFalse(result['records'][2]['git']['lineage_assumed'])
        self.assertEqual(result['records'][1]['git']['reference_id'],result['records'][0]['run_id'])
        self.table([self.first,'missing-object',self.second])
        result=history.load_history(self.root)
        unknown=result['records'][1]['git']
        self.assertEqual(unknown['reference_paths_found'],['prepare.py','train.py'])
        self.assertIsNone(unknown['current_paths_found']);self.assertEqual(unknown['file_coverage'],'unknown')
        self.assertIsNone(unknown['added_paths']);self.assertIsNone(unknown['deleted_paths'])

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
        self.assertIsNone(result['reference']['commit'])
        self.assertEqual(result['reference']['claimed_commit'],'aaaa')

    def test_ref_expressions_and_shell_strings_are_not_passed_to_git(self):
        marker=self.base/'injected'
        self.table(['HEAD','HEAD~1','--help','$(touch '+str(marker)+')',self.first])
        result=history.load_history(self.root)
        self.assertFalse(marker.exists())
        self.assertTrue(all(r['git']['status']=='unsupported_ref' for r in result['records'][:4]))
        self.assertIsNone(result['reference']['commit'])
        self.assertEqual(result['reference']['claimed_commit'],'HEAD')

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
        # A generated object's hash may legitimately begin with ff.
        unused=next(self.root/'.git/objects'/format(i,'02x') for i in range(256)
                    if not (self.root/'.git/objects'/format(i,'02x')).exists())
        unused.symlink_to(outside)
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

    def test_missing_changed_blob_is_resolved_but_explicitly_partial(self):
        oid=self.git('rev-parse',self.second+':prepare.py')
        (self.root/'.git/objects'/oid[:2]/oid[2:]).unlink()
        self.table([self.first,self.second]);before=snapshot(self.root)
        result=history.load_history(self.root)
        self.assertEqual(snapshot(self.root),before)
        git=result['records'][1]['git']
        self.assertEqual(git['status'],'resolved')
        self.assertEqual(git['comparison_status'],'partial')
        self.assertEqual(git['comparison_reason_code'],'blob_unavailable')
        prepare=next(change for change in git['changes'] if change['path']=='prepare.py')
        train=next(change for change in git['changes'] if change['path']=='train.py')
        self.assertEqual(prepare['current_blob'],oid);self.assertEqual(prepare['line_locations'],[])
        self.assertEqual(prepare['semantic']['status'],'unknown')
        self.assertEqual(prepare['semantic']['unresolved'][0]['code'],'blob_unavailable')
        self.assertEqual(train['locations_status'],'complete');self.assertTrue(train['line_locations'])
        self.assertEqual(result['records'][0]['git']['comparison_status'],'not_run')
        self.assertEqual(result['records'][0]['git']['comparison_reason_code'],'no_previous_candidate')
        from agentcheck.autoresearch.analysis import analyze_history
        # A separate readable metric change still warrants attention.
        self.assertEqual(analyze_history(result)['records'][1]['review']['state'],'attention')

        (self.root/'prepare.py').write_text('def evaluate_bpb():\n    return 0.5\n')
        (self.root/'train.py').write_text('width = 32\nloss = cross_entropy(logits, targets)\n')
        only_missing=self.commit('only an unreadable changed blob')
        missing_oid=self.git('rev-parse',only_missing+':prepare.py')
        (self.root/'.git/objects'/missing_oid[:2]/missing_oid[2:]).unlink()
        self.table([self.first,only_missing]);before=snapshot(self.root)
        review=analyze_history(history.load_history(self.root))['records'][1]['review']
        self.assertEqual(snapshot(self.root),before)
        self.assertEqual(review['state'],'insufficient_evidence')
        self.assertFalse(review['facts'])
        self.assertTrue(review['unchecked_parts'])

    def test_blob_line_bound_keeps_hash_changes_without_claiming_complete(self):
        self.table([self.first,self.second])
        with patch.object(history,'MAX_BLOB_LINES',1):result=history.load_history(self.root)
        row=result['records'][1]
        self.assertEqual(row['git']['status'],'resolved')
        self.assertEqual(row['git']['comparison_status'],'partial')
        self.assertEqual(row['git']['comparison_reason_code'],'blob_line_bound')
        self.assertEqual(len(row['git']['changes']),2)
        self.assertTrue(all(change['semantic']['status']=='unknown' for change in row['git']['changes']))
        self.assertTrue(any(f['code']=='git_comparison_incomplete' and row['run_id'] in f['record_ids'] for f in result['findings']))

    def test_missing_first_resolved_tree_is_not_replaced_by_a_later_reference(self):
        raw=('tree '+'f'*40+'\nauthor Test <test@example.invalid> 1 +0000\ncommitter Test <test@example.invalid> 1 +0000\n\nbounded missing tree\n').encode()
        broken=self.git('hash-object','-t','commit','-w','--stdin',input=raw)
        self.table([broken,self.first])
        result=history.load_history(self.root)
        self.assertEqual(result['reference']['commit'],broken)
        self.assertEqual(result['reference']['tree_status'],'unavailable')
        self.assertTrue(all(r['git']['status']=='resolved' for r in result['records']))
        self.assertTrue(all(r['git']['comparison_status']=='not_run' for r in result['records']))
        self.assertEqual(result['records'][0]['git']['comparison_reason_code'],'no_previous_candidate')
        self.assertEqual(result['records'][1]['git']['comparison_reason_code'],'reference_tree_unavailable')

    def test_truncated_line_locations_are_explicit_partial(self):
        baseline=''.join(f'constant_{i} = {i}\nunchanged_{i} = {i}\n' for i in range(25))
        (self.root/'prepare.py').write_text(baseline);a=self.commit('location baseline')
        changed=''.join(f'constant_{i} = {i+1}\nunchanged_{i} = {i}\n' for i in range(25))
        (self.root/'prepare.py').write_text(changed);b=self.commit('many source locations')
        self.table([a,b]);result=history.load_history(self.root)
        git=result['records'][1]['git'];change=git['changes'][0]
        self.assertEqual(git['comparison_status'],'partial')
        self.assertEqual(git['comparison_reason_code'],'locations_truncated')
        self.assertEqual(change['locations_status'],'partial');self.assertEqual(len(change['line_locations']),20)

    def test_no_supported_paths_is_complete_operation_with_no_file_coverage(self):
        (self.root/'prepare.py').unlink();(self.root/'train.py').unlink()
        folder=self.root/'experiments';folder.mkdir()
        (folder/'score.py').write_text('EVAL_TOKENS=1000\n');a=self.commit('unsupported evaluator')
        (folder/'score.py').write_text('EVAL_TOKENS=500\n');b=self.commit('unseen change')
        self.table([a,b]);before=snapshot(self.root);result=history.load_history(self.root)
        self.assertEqual(snapshot(self.root),before)
        git=result['records'][-1]['git']
        self.assertEqual(git['comparison_status'],'complete');self.assertEqual(git['file_coverage'],'none')
        for key in ('reference_paths_found','current_paths_found','added_paths','deleted_paths','changes'):
            self.assertEqual(git[key],[])
        self.assertTrue(any(f['code']=='supported_files_not_found' for f in result['findings']))
        self.assertTrue(any(gap['code']=='supported_files_not_found' for gap in result['records'][-1]['missing_evidence_details']))

    def test_unchanged_train_only_has_available_but_limited_actual_paths(self):
        (self.root/'prepare.py').unlink();a=self.commit('train only')
        self.git('commit','--allow-empty','-m','same watched files');b=self.git('rev-parse','HEAD')
        self.table([a,b]);git=history.load_history(self.root)['records'][-1]['git']
        self.assertEqual(git['file_coverage'],'available');self.assertEqual(git['comparison_status'],'complete')
        self.assertEqual(git['reference_paths_found'],['train.py']);self.assertEqual(git['current_paths_found'],['train.py'])
        self.assertEqual(git['changes'],[]);self.assertEqual(git['added_paths'],[]);self.assertEqual(git['deleted_paths'],[])

    def test_deleted_watched_files_remain_available_from_reference_and_are_located(self):
        (self.root/'prepare.py').unlink();(self.root/'train.py').unlink();b=self.commit('remove watched files')
        self.table([self.first,b]);git=history.load_history(self.root)['records'][-1]['git']
        self.assertEqual(git['reference_paths_found'],['prepare.py','train.py'])
        self.assertEqual(git['current_paths_found'],[]);self.assertEqual(git['file_coverage'],'available')
        self.assertEqual(git['deleted_paths'],['prepare.py','train.py']);self.assertEqual(len(git['changes']),2)
        self.assertTrue(all(c['current_blob'] is None and c['line_locations'][0]['reference_lines'] and
                            c['line_locations'][0]['current_lines']==[] for c in git['changes']))

    def test_added_supported_path_preserves_empty_reference_hits(self):
        (self.root/'prepare.py').unlink();(self.root/'train.py').unlink();a=self.commit('no watched files')
        (self.root/'prepare.py').write_text('EVAL_TOKENS=500\n');b=self.commit('add watched evaluator')
        self.table([a,b]);git=history.load_history(self.root)['records'][-1]['git']
        self.assertEqual(git['reference_paths_found'],[]);self.assertEqual(git['current_paths_found'],['prepare.py'])
        self.assertEqual(git['added_paths'],['prepare.py']);self.assertEqual(git['deleted_paths'],[])
        self.assertEqual(git['file_coverage'],'available');self.assertEqual(git['changes'][0]['line_locations'][0]['current_lines'],[1,1])

    def _train_pair(self,left,right):
        (self.root/'train.py').write_text(left);a=self.commit('span reference')
        (self.root/'train.py').write_text(right);b=self.commit('span candidate')
        self.table([a,b]);return history.load_history(self.root)

    def test_metric_span_precedes_ordinary_span_in_both_source_orders(self):
        fixtures=[('LR=0.001\nBATCH=32\n\ndef evaluate(logits, labels):\n    return cross_entropy(logits, labels)\n',
                   'LR=0.002\nBATCH=32\n\ndef evaluate(logits, labels):\n    return 0.6 * cross_entropy(logits, labels)\n',5),
                  ('loss=cross_entropy(logits, labels)\nBATCH=32\n\nWIDTH=16\nLR=0.001\n',
                   'loss=0.6 * cross_entropy(logits, labels)\nBATCH=32\n\nWIDTH=16\nLR=0.002\n',1)]
        for left,right,line in fixtures:
            result=self._train_pair(left,right)
            change=next(c for c in result['records'][-1]['git']['changes'] if c['path']=='train.py')
            self.assertEqual(change['category'],'metric_related_change')
            self.assertEqual(change['line_locations'][0]['category'],'metric_related_change')
            self.assertEqual(change['line_locations'][0]['current_lines'],[line,line])
            self.assertIn('损失',change['line_locations'][0]['reason'])
            self.assertEqual(change['line_locations'][1]['category'],'ordinary_training_code_change')
            self.assertNotIn('cross_entropy(logits',json.dumps(result))

    def test_deleted_metric_span_points_to_reference_lines(self):
        result=self._train_pair('LR=0.001\nBATCH=32\n\ndef evaluate(logits, labels):\n    loss = cross_entropy(logits, labels)\n    return 1\n',
                                'LR=0.002\nBATCH=32\n\ndef evaluate(logits, labels):\n    return 1\n')
        change=next(c for c in result['records'][-1]['git']['changes'] if c['path']=='train.py')
        self.assertEqual(change['line_locations'][0]['category'],'metric_related_change')
        self.assertEqual(change['line_locations'][0]['reference_lines'],[5,5])
        self.assertEqual(change['line_locations'][0]['current_lines'],[])

    def test_late_metric_span_is_preserved_before_twenty_ordinary_spans(self):
        left=''.join(f'width_{i}={i}\nunchanged_{i}={i}\n' for i in range(25))+'loss=cross_entropy(logits, labels)\n'
        right=''.join(f'width_{i}={i+1}\nunchanged_{i}={i}\n' for i in range(25))+'loss=0.6 * cross_entropy(logits, labels)\n'
        result=self._train_pair(left,right);git=result['records'][-1]['git'];change=next(c for c in git['changes'] if c['path']=='train.py')
        self.assertEqual(git['comparison_status'],'partial');self.assertEqual(change['locations_reason_code'],'locations_truncated')
        self.assertEqual(len(change['line_locations']),20)
        self.assertEqual(change['line_locations'][0]['category'],'metric_related_change')
        self.assertEqual(change['line_locations'][0]['current_lines'],[51,51])
        self.assertTrue(all(loc['category']=='ordinary_training_code_change' for loc in change['line_locations'][1:]))

    def test_indirect_constant_change_remains_an_explicit_manual_review(self):
        result=self._train_pair('SCALE=1.0\n\ndef evaluate(logits, labels):\n    return SCALE * cross_entropy(logits, labels)\n',
                                'SCALE=0.6\n\ndef evaluate(logits, labels):\n    return SCALE * cross_entropy(logits, labels)\n')
        change=next(c for c in result['records'][-1]['git']['changes'] if c['path']=='train.py')
        self.assertEqual(change['category'],'ordinary_training_code_change');self.assertFalse(change['metric_related'])
        self.assertEqual(change['line_locations'][0]['category'],'ordinary_training_code_change')
        self.assertIn('间接影响',change['line_locations'][0]['reason'])
        self.assertTrue(any(f['code']=='training_code_change' and '人工核查' in f['detail'] for f in result['findings']))


@unittest.skipUnless(shutil.which('git',path='/usr/bin:/bin'),'Git is unavailable')
class HistoryPriorityBudgetTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temporary=tempfile.TemporaryDirectory();cls.base=Path(cls.temporary.name)
        cls.root=cls.base/'source';cls.root.mkdir();(cls.base/'templates').mkdir()
        cls.env={'PATH':'/usr/bin:/bin','HOME':str(cls.base),'LANG':'C','GIT_CONFIG_NOSYSTEM':'1',
                 'GIT_CONFIG_GLOBAL':os.devnull,'GIT_CONFIG_SYSTEM':os.devnull,'GIT_CONFIG_COUNT':'0'}
        cls.git('init','--template='+str(cls.base/'templates'))
        cls.commits=[]
        for number in range(1,101):
            (cls.root/'prepare.py').write_text('EVAL_TOKENS = '+('500' if number==100 else '1000')+'\n')
            (cls.root/'train.py').write_text(f'width = {number}\nloss = cross_entropy(logits, targets)\n')
            cls.git('add','--all');cls.git('commit','-m',f'parameter {number}')
            cls.commits.append(cls.git('rev-parse','HEAD'))

    @classmethod
    def tearDownClass(cls):cls.temporary.cleanup()

    @classmethod
    def git(cls,*args):
        return subprocess.check_output(['/usr/bin/git','-c','user.name=Test','-c','user.email=test@example.invalid',
            '-c','maintenance.auto=false','-c','gc.auto=0','-c','commit.gpgsign=false','-c','core.hooksPath='+os.devnull,*args],
            cwd=cls.root,env=cls.env,stderr=subprocess.DEVNULL).decode().strip()

    def rows(self):
        return [(self.commits[i-1],2.1-i/100,'keep' if i==1 or i%10==0 else 'discard') for i in range(1,101)]

    def load(self,rows,budget):
        (self.root/'results.tsv').write_text(HEADER+''.join(f'{commit}\t{bpb:.6f}\t2\t{status}\tclaim\n' for commit,bpb,status in rows))
        before=snapshot(self.root)
        # Fixed-reference invariants from PR1.1 remain meaningful in explicit
        # initial mode. Default previous-best intentionally follows table order.
        with patch.object(history,'MAX_GIT_COMMANDS',budget):result=history.load_history(self.root,comparison='initial')
        self.assertEqual(snapshot(self.root),before)
        return result

    def test_original_and_moved_best_share_reference_and_complete_diff_under_same_budget(self):
        original=self.rows();moved=[original[0],original[-1],*original[1:-1]]
        a=self.load(original,16);b=self.load(moved,16)
        self.assertEqual(a['reference']['commit'],self.commits[0]);self.assertEqual(b['reference']['commit'],self.commits[0])
        best_a=next(r for r in a['records'] if r['commit']==self.commits[-1])
        best_b=next(r for r in b['records'] if r['commit']==self.commits[-1])
        self.assertEqual((best_a['line_number'],best_b['line_number']),(101,3))
        for row in (best_a,best_b):
            self.assertEqual(row['git']['status'],'resolved');self.assertEqual(row['git']['comparison_status'],'complete')
            self.assertEqual(row['git']['comparison_priority'],'best_candidate')
            change=next(c for c in row['git']['changes'] if c['path']=='prepare.py')
            self.assertEqual(change['line_locations'][0]['current_lines'],[1,1])
        self.assertEqual(best_a['git']['changes'],best_b['git']['changes'])
        self.assertEqual(len(a['records']),100);self.assertEqual(len(b['records']),100)

    def test_all_tied_best_precede_other_keep_and_low_discard(self):
        rows=self.rows();rows[89]=(rows[89][0],rows[-1][1],'keep');rows[1]=(rows[1][0],0.0001,'discard')
        result=self.load(rows,20)
        tied=[row for row in result['records'] if row['commit'] in (self.commits[89],self.commits[99])]
        self.assertTrue(all(row['git']['comparison_priority']=='best_candidate' for row in tied))
        self.assertTrue(all(row['git']['comparison_status']=='complete' for row in tied))
        self.assertEqual(result['records'][1]['git']['comparison_priority'],'other')
        self.assertNotEqual(result['records'][1]['git']['comparison_status'],'complete')

    def test_tiny_command_budget_marks_best_partial_and_preserves_reference(self):
        result=self.load(self.rows(),6)
        first,best=result['records'][0],result['records'][-1]
        self.assertEqual(first['git']['comparison_status'],'not_run')
        self.assertEqual(first['git']['comparison_reason_code'],'no_distinct_reference')
        self.assertEqual(best['git']['status'],'resolved');self.assertEqual(best['git']['comparison_status'],'partial')
        self.assertEqual(best['git']['comparison_reason_code'],'git_command_budget')
        self.assertEqual(len(best['git']['changes']),2)
        self.assertTrue(any(best['run_id'] in f['record_ids'] and f['code']=='git_comparison_incomplete' for f in result['findings']))

    def test_exhaustion_retains_already_completed_location_evidence(self):
        result=self.load(self.rows(),10);best=result['records'][-1]
        self.assertEqual(best['git']['comparison_status'],'partial')
        prepare=next(c for c in best['git']['changes'] if c['path']=='prepare.py')
        train=next(c for c in best['git']['changes'] if c['path']=='train.py')
        self.assertEqual(prepare['locations_status'],'complete');self.assertEqual(prepare['line_locations'][0]['current_lines'],[1,1])
        self.assertEqual(train['locations_reason_code'],'git_command_budget')
        self.assertEqual(result['records'][0]['git']['comparison_status'],'not_run')
        self.assertEqual(result['records'][0]['git']['comparison_reason_code'],'no_distinct_reference')

    def test_same_commit_aliases_reuse_diff_and_keep_per_row_evidence(self):
        rows=[(self.commits[0],2.0,'keep'),(self.commits[-1],1.0,'keep'),
              (self.commits[-1],1.0,'keep'),(self.commits[-1][:12],1.0,'keep')]
        calls=[];original=history._ObjectView.command
        def count(view,*args,**kwargs):
            calls.append(args)
            return original(view,*args,**kwargs)
        with patch.object(history._ObjectView,'command',count):result=self.load(rows,16)
        self.assertEqual(result['records'][0]['git']['comparison_status'],'not_run')
        self.assertTrue(all(r['git']['comparison_status']=='complete' for r in result['records'][1:]))
        self.assertEqual(sum(args[:3]==('ls-tree','-z',self.commits[-1]) for args in calls),1)
        self.assertEqual(len({r['run_id'] for r in result['records']}),4)
        self.assertEqual(len({r['evidence_refs'][-1] for r in result['records']}),4)
        a,b=result['records'][1:3]
        self.assertEqual(a['git']['changes'],b['git']['changes'])
        a['git']['changes'].clear();self.assertTrue(b['git']['changes'])


if __name__=='__main__':unittest.main()
