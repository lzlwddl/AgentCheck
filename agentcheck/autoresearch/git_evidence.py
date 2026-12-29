"""Passive Git-object evidence, file coverage and bounded changed-span locations.

All Git calls inspect a temporary object-only view. Limits and file readers are
passed explicitly; this module never imports history or the analysis layer.
"""
from contextlib import contextmanager
from copy import deepcopy
import difflib
import hashlib
import os
from pathlib import Path
import re
import selectors
import shutil
import subprocess
import tempfile
import time

from .bounded_io import _no_symlinks, _read_regular
from .common import OBSERVED_PATHS, _finding, add_gap, is_candidate, redact_text
from .semantic import interpret_change, unknown_semantic, SemanticCache
from .comparison import plan_comparisons, priority_order


DEFAULT_LIMITS = {'MAX_GIT_BYTES': 33554432, 'MAX_GIT_FILES': 10000, 'MAX_GIT_COMMANDS': 256, 'MAX_GIT_RECORDS': 64, 'MAX_GIT_SECONDS': 5.0, 'MAX_BLOB_BYTES': 131072, 'MAX_BLOB_LINES': 2000}
_HEX = re.compile(r'[0-9a-fA-F]{4,64}\Z')
_METRIC = re.compile(r'\b(?:loss\w*|cross_entropy|evaluate_bpb|token_bytes|val_bpb|bits_per_byte|byte_count)\b', re.I)


class _GitUnavailable(Exception):
    def __init__(self, message, code=None):
        super().__init__(message)
        self.code = code



def _bounded_entries(directory, maximum):
    entries = []
    with os.scandir(directory) as stream:
        for entry in stream:
            entries.append(Path(entry.path))
            if len(entries)>maximum:
                raise _GitUnavailable('Git directory entry bound exceeded.')
    return sorted(entries,key=lambda path:path.name)



def _limits():
    # This child executes trusted Git builtins only. Limits also bound compressed
    # hostile object inflation; failures are optional evidence gaps, never scores.
    try:
        import resource
        resource.setrlimit(resource.RLIMIT_CPU, (2, 2))
        resource.setrlimit(resource.RLIMIT_AS, (256 * 1024 * 1024, 256 * 1024 * 1024))
        resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
    except (ImportError, ValueError, OSError):
        pass



class _ObjectView:
    def __init__(self, source, temporary, binary, limits=None, reader=_read_regular):
        self.limits = dict(DEFAULT_LIMITS, **(limits or {}))
        self.reader = reader
        self.binary, self.home = binary, Path(temporary)
        self.gitdir = self.home / 'view.git'
        self.deadline = time.monotonic() + self.limits['MAX_GIT_SECONDS']
        self.commands = 0
        self.cache, self.blobs, self.blob_reasons, self.trees, self.snapshots = {}, {}, {}, {}, {}
        self.semantic_cache = SemanticCache()
        self.gitdir.mkdir()
        (self.gitdir/'objects').mkdir()
        (self.gitdir/'refs').mkdir()
        (self.gitdir/'HEAD').write_text('ref: refs/heads/inspection\n')
        config = self.reader(source/'config', 65536) if (source/'config').exists() else b''
        # Original configuration is never given to Git. The sole supported datum
        # is the object format; include directives are not followed.
        sha256 = bool(re.search(rb'(?im)^\s*objectformat\s*=\s*sha256\s*$', config))
        self.hex_size = 64 if sha256 else 40
        (self.gitdir/'config').write_text('[core]\nrepositoryformatversion = ' + ('1' if sha256 else '0') + '\nbare = true\n' + ('[extensions]\nobjectFormat = sha256\n' if sha256 else ''))
        self._copy_objects(source/'objects')
        self.env = {'PATH': '/usr/bin:/bin', 'HOME': str(self.home), 'XDG_CONFIG_HOME': str(self.home),
            'LANG': 'C', 'LC_ALL': 'C', 'TZ': 'UTC', 'GIT_CONFIG_NOSYSTEM': '1',
            'GIT_CONFIG_GLOBAL': os.devnull, 'GIT_CONFIG_SYSTEM': os.devnull, 'GIT_ATTR_NOSYSTEM': '1',
            'GIT_NO_REPLACE_OBJECTS': '1', 'GIT_OPTIONAL_LOCKS': '0', 'GIT_TERMINAL_PROMPT': '0',
            'GIT_NO_LAZY_FETCH': '1', 'GIT_ALLOW_PROTOCOL': '', 'GIT_CONFIG_COUNT': '0',
            'GIT_CEILING_DIRECTORIES': str(self.home)}

    def _copy_objects(self, objects):
        _no_symlinks(objects)
        if not objects.is_dir():
            raise _GitUnavailable('Git objects missing; worktrees/commondir and external object stores are not followed.')
        alternate = objects/'info'/'alternates'
        if alternate.exists() or alternate.is_symlink():
            raise _GitUnavailable('External object alternates are not followed; Git evidence unavailable.')
        total = files = 0
        for folder in _bounded_entries(objects, 260):
            if folder.is_symlink():
                raise _GitUnavailable('Symlink Git objects are not read.')
            if re.fullmatch(r'[0-9a-f]{2}', folder.name):
                if not folder.is_dir():
                    raise _GitUnavailable('Malformed Git object directory.')
                entries = _bounded_entries(folder, self.limits['MAX_GIT_FILES'])
                valid = lambda name: bool(re.fullmatch('[0-9a-f]{' + str(self.hex_size-2) + '}', name))
            elif folder.name == 'pack':
                if not folder.is_dir():
                    raise _GitUnavailable('Malformed pack directory.')
                entries = _bounded_entries(folder, self.limits['MAX_GIT_FILES'])
                valid = lambda name: bool(re.fullmatch(r'pack-[0-9a-f]{'+str(self.hex_size)+r'}\.(?:idx|pack)', name))
            else:
                continue
            if len(entries) > self.limits['MAX_GIT_FILES']:
                raise _GitUnavailable('Git object file count exceeds the inspection bound.')
            for entry in entries:
                if entry.is_symlink():
                    raise _GitUnavailable('Symlink Git object entries are not read.')
                if not valid(entry.name):
                    continue
                files += 1
                if files > self.limits['MAX_GIT_FILES']:
                    raise _GitUnavailable('Git object inspection resource bound exceeded.')
                if time.monotonic() > self.deadline:
                    raise _GitUnavailable('Git object inspection time bound exceeded.','git_time_budget')
                content = self.reader(entry, self.limits['MAX_GIT_BYTES']-total)
                total += len(content)
                target = self.gitdir/'objects'/folder.name/entry.name
                target.parent.mkdir(exist_ok=True)
                target.write_bytes(content)

    def command(self, *args, maximum=65536):
        self.commands += 1
        remaining = self.deadline-time.monotonic()
        if self.commands > self.limits['MAX_GIT_COMMANDS']:
            raise _GitUnavailable('Git command bound reached; remaining rows retain table-only evidence.', 'git_command_budget')
        if remaining <= 0:
            raise _GitUnavailable('Git time bound reached; remaining rows retain table-only evidence.', 'git_time_budget')
        command = [self.binary, '--no-pager', '--no-optional-locks', '--no-replace-objects',
            '--git-dir='+str(self.gitdir), '-c', 'core.fsmonitor=false', '-c', 'core.hooksPath='+os.devnull,
            '-c', 'core.attributesFile='+os.devnull, '-c', 'core.commitGraph=false', '-c', 'core.multiPackIndex=false', *args]
        process = subprocess.Popen(command, cwd=self.home, env=self.env, stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE, stderr=subprocess.PIPE, preexec_fn=_limits if os.name == 'posix' else None)
        selector = selectors.DefaultSelector()
        selector.register(process.stdout, selectors.EVENT_READ, 'stdout')
        selector.register(process.stderr, selectors.EVENT_READ, 'stderr')
        output = {'stdout':bytearray(), 'stderr':bytearray()}
        deadline = time.monotonic()+min(1.5,remaining)
        try:
            while selector.get_map():
                wait = deadline-time.monotonic()
                if wait <= 0:
                    raise _GitUnavailable('Git object inspection timed out.', 'git_command_timeout')
                for key,_ in selector.select(min(wait,0.1)):
                    chunk = os.read(key.fileobj.fileno(), 8192)
                    if not chunk:
                        selector.unregister(key.fileobj)
                        continue
                    data = output[key.data]
                    data.extend(chunk)
                    if len(data) > (maximum if key.data=='stdout' else 4096):
                        raise _GitUnavailable('Git output exceeds the inspection bound.', 'git_output_bound')
            code = process.wait(timeout=max(0.01,deadline-time.monotonic()))
            return code, bytes(output['stdout'])
        finally:
            selector.close()
            if process.poll() is None:
                process.kill()
            process.wait()
            process.stdout.close();process.stderr.close()

    def check_deadline(self):
        if time.monotonic()>self.deadline:
            raise _GitUnavailable('Git time bound reached; remaining comparisons retain explicit gaps.', 'git_time_budget')

    def resolve(self, value):
        if value in self.cache:
            return self.cache[value]
        if not _HEX.fullmatch(value) or len(value)>self.hex_size:
            answer = {'status':'unsupported_ref','reason':'Only bounded hexadecimal object IDs are inspected; no revision expressions or shell syntax.'}
        else:
            code, raw = self.command('rev-parse', '--disambiguate='+value.lower())
            ids = raw.decode('ascii','replace').splitlines() if code==0 else []
            ids = [item for item in ids if re.fullmatch('[0-9a-f]{'+str(self.hex_size)+'}',item)]
            if len(ids)>1:
                answer = {'status':'ambiguous','reason':'Short object ID is not unique in the bounded complete local object view.'}
            elif len(ids)!=1:
                answer = {'status':'missing','reason':'Commit object is unavailable locally; no fetch attempted.'}
            else:
                code, kind = self.command('cat-file','-t',ids[0],maximum=128)
                answer = ({'status':'resolved','resolved_commit':ids[0]} if code==0 and kind.strip()==b'commit'
                          else {'status':'not_commit','reason':'Resolved object is not an available commit.'})
        self.cache[value] = answer
        if answer['status']=='resolved':
            self.cache[answer['resolved_commit']] = answer
        return answer

    def tree(self, commit):
        if commit in self.trees:
            return self.trees[commit]
        code, raw = self.command('ls-tree','-z',commit,'--',*OBSERVED_PATHS)
        if code:
            self.trees[commit] = None
            return None
        entries = {}
        for item in raw.split(b'\0'):
            if not item:
                continue
            head, path = item.split(b'\t',1)
            mode, kind, oid = head.decode('ascii').split(' ')
            name = path.decode('utf8')
            if name in OBSERVED_PATHS and re.fullmatch('[0-9a-f]{'+str(self.hex_size)+'}',oid):
                entries[name] = {'oid':oid,'mode':mode,'kind':kind}
        self.trees[commit] = entries
        return entries

    def blob_lines(self, oid):
        if oid not in self.blobs:
            code, raw = self.command('cat-file','-s',oid,maximum=64)
            if code or not re.fullmatch(rb'[0-9]{1,12}\n?',raw):
                self.blobs[oid] = None
                self.blob_reasons[oid] = ('blob_unavailable', 'Required blob is unavailable locally; no fetch attempted.')
            elif int(raw)>self.limits['MAX_BLOB_BYTES']:
                self.blobs[oid] = None
                self.blob_reasons[oid] = ('blob_resource_bound', 'Required blob exceeds the unchanged byte inspection bound.')
            else:
                code, raw = self.command('cat-file','blob',oid,maximum=self.limits['MAX_BLOB_BYTES'])
                try:
                    lines = raw.decode('utf8').splitlines(keepends=True)
                except UnicodeDecodeError:
                    lines = None
                if code:
                    reason = ('blob_unavailable', 'Required blob could not be read locally; no fetch attempted.')
                elif b'\0' in raw:
                    reason = ('blob_binary', 'Binary blob has no supported text line comparison.')
                elif lines is None:
                    reason = ('blob_invalid_utf8', 'Blob is not valid UTF-8; exact text line comparison is unavailable.')
                elif len(lines)>self.limits['MAX_BLOB_LINES']:
                    reason = ('blob_line_bound', 'Required blob exceeds the unchanged line inspection bound.')
                else:
                    reason = None
                self.blobs[oid] = None if reason else lines
                if reason:
                    self.blob_reasons[oid] = reason
        return self.blobs[oid]



@contextmanager
def _view(root, limits=None, reader=_read_regular):
    source = root/'.git'
    _no_symlinks(source)
    if not source.is_dir():
        raise _GitUnavailable('No regular in-directory .git object repository; external gitdir/commondir are not followed.')
    binary = shutil.which('git',path='/usr/bin:/bin')
    if not binary:
        raise _GitUnavailable('Git executable unavailable; table claims remain reviewable.')
    with tempfile.TemporaryDirectory(prefix='agentcheck-history-') as temporary:
        yield _ObjectView(source,temporary,binary,limits,reader)



def _failure(exc):
    code = getattr(exc, 'code', None)
    if code is None:
        code = ('git_command_timeout' if isinstance(exc, subprocess.TimeoutExpired) else
                'git_io_error' if isinstance(exc, OSError) else
                'git_object_bound' if 'bound' in str(exc).lower() else 'git_unavailable')
    return code, redact_text(str(exc))



def _comparison(status, code, reason, **fields):
    return dict(comparison_status=status, comparison_reason_code=code,
                comparison_reason=reason, **fields)


def _path_coverage(reference, current):
    """Actual hits, not a fraction of alternative supported file locations."""
    left = [path for path in OBSERVED_PATHS if path in reference] if reference is not None else None
    right = [path for path in OBSERVED_PATHS if path in current] if current is not None else None
    known = left is not None and right is not None
    return {'reference_paths_found':left,'current_paths_found':right,
            'added_paths':[path for path in right if path not in left] if known else None,
            'deleted_paths':[path for path in left if path not in right] if known else None,
            'file_coverage':('available' if left or right else 'none') if known else 'unknown'}


def _span_category(path, direct_metric):
    if path=='prepare.py':
        return 'protected_prepare_change','受保护的 prepare.py 在此片段发生变化；需核对评测口径。'
    if direct_metric:
        return 'metric_related_change','此变化片段直接命中损失或评测关键词；需检查计算口径。'
    if path=='train.py':
        return 'ordinary_training_code_change','改动行未直接命中损失或评测关键词；间接影响仍需人工核查。'
    return 'metric_path_change','支持的指标文件路径在此片段发生变化；需人工核对。'



def _changes(view, baseline, current):
    """Keep confirmed file hashes even if later text/location work is bounded."""
    changes, issues = [], []
    for path in OBSERVED_PATHS:
        before, after = baseline.get(path), current.get(path)
        if before==after:
            continue
        changes.append({'path':path,
            'category':'protected_prepare_change' if path=='prepare.py' else
                       'unclassified_training_code_change' if path=='train.py' else 'metric_path_change',
            'reference_blob':before['oid'] if before else None,'current_blob':after['oid'] if after else None,
            'reference_mode':before['mode'] if before else None,'current_mode':after['mode'] if after else None,
            'reference_kind':before.get('kind') if before else None,'current_kind':after.get('kind') if after else None,
            'metric_related':None,'line_locations':[],'locations_status':'not_run','source_text_included':False,
            'semantic':unknown_semantic('semantic_source_unavailable','尚未取得两侧可供解释的受支持文本。')})
    stopped = None
    for change in changes:
        path = change['path']
        if stopped:
            code, reason = stopped
            issue = {'path':path,'code':code,'reason':reason}
            issues.append(issue)
            change.update(locations_reason_code=code,locations_reason=reason)
            change['semantic'] = unknown_semantic(code,'文本比对未完成，未解释代码影响。')
            continue
        sources, issue = [], None
        try:
            view.check_deadline()
            for entry in (baseline.get(path),current.get(path)):
                if entry is None:
                    sources.append([])
                elif entry['mode'] not in ('100644','100755') or entry.get('kind')!='blob':
                    issue = ('file_mode_unsupported','Watched path is not a supported regular text blob; no symlink target followed.')
                    break
                else:
                    lines = view.blob_lines(entry['oid'])
                    if lines is None:
                        issue = view.blob_reasons[entry['oid']]
                        break
                    sources.append(lines)
        except (OSError, ValueError, _GitUnavailable, subprocess.SubprocessError) as exc:
            issue = stopped = _failure(exc)
        if issue:
            code, reason = issue
            issues.append({'path':path,'code':code,'reason':reason})
            change.update(locations_reason_code=code,locations_reason=reason)
            change['semantic'] = unknown_semantic(code,'所需文本不可用或不受支持，未解释代码影响。')
            continue
        old,new = sources
        change['semantic'] = (unknown_semantic('file_mode_changed','文件类型或执行权限变化未归入注释、格式或数值参数解释。')
                              if change['reference_mode']!=change['current_mode'] else
                              interpret_change(path,old,new,cache=view.semantic_cache))
        metric_related = False
        changed_spans = 0
        relevant, ordinary = [], []
        for tag,i,j,k,l in difflib.SequenceMatcher(None,old,new,autojunk=False).get_opcodes():
            if tag=='equal':
                continue
            direct_metric = any(_METRIC.search(line) for line in old[i:j]+new[k:l])
            metric_related = metric_related or direct_metric
            changed_spans += 1
            category,reason = _span_category(path,direct_metric)
            target = ordinary if category=='ordinary_training_code_change' else relevant
            if len(target)<20:
                target.append({'reference_lines':[i+1,j] if i<j else [],
                               'current_lines':[k+1,l] if k<l else [],
                               'category':category,'reason':reason})
        change['line_locations'] = (relevant+ordinary)[:20]
        change['metric_related'] = metric_related
        change['locations_status'] = 'complete'
        if path!='prepare.py':
            change['category'] = ('metric_related_change' if metric_related else
                                  'ordinary_training_code_change' if path=='train.py' else 'metric_path_change')
        if changed_spans>20:
            reason = 'Changed-span location output reached its unchanged 20-span bound.'
            issues.append({'path':path,'code':'locations_truncated','reason':reason})
            change.update(locations_status='partial',locations_reason_code='locations_truncated',locations_reason=reason)
        elif change['reference_blob']!=change['current_blob'] and changed_spans==0:
            reason = 'Blob hashes differ but no supported exact line location was established.'
            issues.append({'path':path,'code':'locations_unavailable','reason':reason})
            change.update(locations_status='partial',locations_reason_code='locations_unavailable',locations_reason=reason)
    if issues:
        result = _comparison('partial',issues[0]['code'],issues[0]['reason'])
    else:
        result = _comparison('complete','complete','All watched paths and required changed-line locations were compared; this does not verify the score or protocol.')
    return dict(result,changes=changes,comparison_issues=issues,
                observed_paths=list(OBSERVED_PATHS),**_path_coverage(baseline,current))



def _bind_git(record, info, evidence, findings):
    """Bind cached commit facts to each physical row without sharing mutable lists."""
    record['git'] = info = deepcopy(info)
    for key,value in _path_coverage(None,None).items():
        info.setdefault(key,value)
    refs = list(record['evidence_refs'])
    if info['status']=='resolved':
        identity = 'git-line-'+str(record['line_number'])
        evidence.append({'id':identity,'kind':'isolated_git_objects','path':'.git/objects',
            'commit':info['resolved_commit'],'reference_commit':info.get('reference_commit'),
            'observed_paths':list(OBSERVED_PATHS),'comparison_status':info['comparison_status'],
            'comparison_reason_code':info['comparison_reason_code'],
            **{key:deepcopy(info[key]) for key in _path_coverage(None,None)},
            'detail':'Object-only temporary view; no source config, hooks, filters, alternates, network or lineage inference.'})
        record['evidence_refs'].append(identity)
        refs = [identity]
    if info['comparison_status']!='complete':
        add_gap(record,info['comparison_reason_code'],
                'Git comparison '+info['comparison_status']+': '+info['comparison_reason_code']+'. '+info['comparison_reason'])
        findings.append(_finding('git_comparison_incomplete','本行关注文件比对尚未完成',
            info['comparison_reason'],[record['run_id']],refs))
    if info.get('reference_ambiguous'):
        add_gap(record,'reference_ambiguous','Multiple reference claims or a bounded reference list remain ambiguous; one explicit representative does not resolve all alternatives.')
    for issue in info.get('observation_issues',[]):
        add_gap(record,'snapshot_'+issue['code'],issue['reason'])
    if info['file_coverage']=='none':
        detail = '未找到支持的评测文件；两侧均无关注路径命中，无法判断其他位置的评测口径是否变化。'
        add_gap(record,'supported_files_not_found',detail)
        findings.append(_finding('supported_files_not_found','未找到支持的评测文件',detail,[record['run_id']],refs))
    important = [change for change in info.get('changes',[]) if change['category']!='ordinary_training_code_change']
    if important:
        findings.append(_finding('observed_protocol_change','相对未确认参照有需核查的代码变化',
            'Observed changed files: '+', '.join(change['path'] for change in important)+'. This is not proof of a protocol violation or ancestry; retain the score claim and obtain the actual evaluation protocol/artifact.',
            [record['run_id']],refs))
    elif info.get('changes'):
        findings.append(_finding('training_code_change','可观察到训练代码变化',
            'train.py 有变化；改动行未直接命中评测或损失关键词，间接影响仍需人工核查，不能据此排除评测口径变化。',
            [record['run_id']],refs,severity='info'))
    initial = info.get('initial_comparison') or {}
    if initial.get('selection_status')=='ready':
        identity = 'git-initial-line-'+str(record['line_number'])
        evidence.append({'id':identity,'kind':'initial_condition_comparison','path':'.git/objects',
            'commit':initial.get('resolved_commit'),'reference_commit':initial.get('reference_commit'),
            'reference_id':initial.get('reference_id'),'reference_ordinal':initial.get('reference_ordinal'),
            'comparison_status':initial.get('comparison_status'),
            'comparison_reason_code':initial.get('comparison_reason_code'),
            'detail':'Compared with the first eligible table claim in the same bounded object view; no execution or ancestry inferred.'})
        record['evidence_refs'].append(identity)
        if initial.get('comparison_status')!='complete':
            code = initial.get('comparison_reason_code') or 'comparison_unavailable'
            reason = initial.get('comparison_reason') or 'Initial-condition comparison is unavailable.'
            add_gap(record,'initial_'+code,reason)
            findings.append(_finding('git_initial_comparison_incomplete','初始评测条件比对尚未完成',
                reason,[record['run_id']],[identity]))


def _snapshot(view, path, entry):
    if entry is None:
        return unknown_semantic('path_not_present','本侧未命中该支持路径，不补配置默认值。')
    key = path,entry['oid'],entry['mode'],entry.get('kind')
    if key not in view.snapshots:
        if entry['mode'] not in ('100644','100755') or entry.get('kind')!='blob':
            result = unknown_semantic('file_mode_unsupported','本侧不是受支持的常规文本文件。')
        else:
            lines = view.blob_lines(entry['oid'])
            if lines is None:
                result = unknown_semantic(*view.blob_reasons[entry['oid']])
            else:
                result = interpret_change(path,lines,lines,cache=view.semantic_cache)
                # Exact Git-blob UTF-8 bytes, before any semantic masking.
                # Used only to check explicitly imported evaluator copies.
                result['content_sha256'] = hashlib.sha256(''.join(lines).encode('utf8')).hexdigest()
        result['source'] = 'literal_code_snapshot'
        result['not_execution'] = True
        view.snapshots[key] = result
    return deepcopy(view.snapshots[key])


def _observations(view, reference_tree, current_tree):
    paths = [path for path in OBSERVED_PATHS if
             reference_tree is not None and path in reference_tree or current_tree is not None and path in current_tree]
    observations,issues = [],[]
    for path in paths:
        item = {'path':path}
        for side,tree in (('reference',reference_tree),('current',current_tree)):
            try:
                value = (unknown_semantic('tree_unavailable','本侧文件树尚不可用，未推断数值配置。') if tree is None
                         else _snapshot(view,path,tree.get(path)))
            except (OSError,ValueError,_GitUnavailable,subprocess.SubprocessError) as exc:
                value = unknown_semantic(*_failure(exc))
            item[side+'_semantic'] = value
            if value['status']!='interpreted':
                causes = value.get('unresolved') or [{'code':'snapshot_unknown','reason':'本侧配置快照未知。'}]
                for cause in causes:
                    issues.append({'path':path,'side':side,'code':cause['code'],'reason':cause['reason']})
        observations.append(item)
    return {'observations':observations,'observation_issues':issues,
            'observations_status':'partial' if issues else 'complete' if observations else 'not_run'}


def _tree(view, resolution, side):
    if resolution.get('status')!='resolved':
        if resolution.get('status')=='not_checked' and str(resolution.get('comparison_reason_code','')).startswith('git_'):
            return None,(resolution['comparison_reason_code'],resolution.get('comparison_reason') or resolution.get('reason') or
                         'The configured Git inspection bound was reached.')
        return None,('reference_'+resolution.get('status','unavailable') if side=='reference' else
                     'commit_'+resolution.get('status','unavailable'),
                     'Chosen '+side+' commit is unavailable; no replacement reference or fetch was chosen.')
    try:
        tree = view.tree(resolution['resolved_commit'])
        if tree is None:
            return None,(side+'_tree_unavailable','Chosen '+side+' tree is unavailable locally; no fetch attempted.')
        return tree,None
    except (OSError,ValueError,_GitUnavailable,subprocess.SubprocessError) as exc:
        return None,_failure(exc)


def _reference_descriptor(records, plan, resolutions, trees):
    key = plan['comparison'].get('reference_id') or plan['comparison'].get('initial_reference_id')
    row = next((item for item in records if item['run_id']==key),None)
    if row is None:
        return None
    resolution = resolutions.get(row['run_id'],{})
    commit = resolution.get('resolved_commit')
    tree = trees.get(commit)
    return {'kind':'manual_pair' if plan['comparison']['mode']=='pair' else 'initial_valid_keep',
        'run_id':row['run_id'],'ordinal':records.index(row)+1,'line_number':row['line_number'],
        'commit':commit,'claimed_commit':row['commit'],'user_confirmed':False,'lineage_assumed':False,
        'label':'所选有效 keep 记录（不证明执行顺序或协议有效性）','observed_paths':list(OBSERVED_PATHS),
        'tree_status':'available' if tree is not None else 'unavailable',
        'paths_found':_path_coverage(tree,None)['reference_paths_found']}


def _initial_choice(row, initial, ordinal, mode, selected_choice):
    if mode=='pair' and selected_choice['selection_status']=='not_selected' or not is_candidate(row):
        status,code,reason = 'not_selected','comparison_not_selected','This record is outside the eligible initial-condition comparison scope.'
    elif initial is None:
        status,code,reason = 'no_reference','no_initial_candidate','No eligible initial keep claim exists.'
    elif row['run_id']==initial['run_id']:
        status,code,reason = 'self_reference','no_distinct_reference','An initial record cannot establish comparable conditions by comparison with itself.'
    else:
        status,code,reason = 'ready',None,None
    return {'reference_id':initial['run_id'] if initial else None,
            'reference_ids':[initial['run_id']] if initial else [],
            'reference_count':1 if initial else 0,'reference_ids_truncated':False,
            'reference_ordinal':ordinal,'reference_kind':'initial_valid_keep','reference_ambiguous':False,
            'selection_status':status,'selection_reason_code':code,'selection_reason':reason}


def _inspection_summary(records, plan, inspection, commands=0):
    selected,initial = [],[]
    for row in records:
        info = row.get('git') or {}
        if info.get('selection_status') in ('ready','plan_limited'):
            selected.append((row,info))
        anchor = info.get('initial_comparison') or {}
        if anchor.get('selection_status')=='ready':
            initial.append((row,anchor))
    incomplete_ids, incomplete_seen, reasons = [],set(),{}
    for row,info in selected+initial:
        if info.get('comparison_status')=='complete':
            continue
        if row['run_id'] not in incomplete_seen:
            incomplete_ids.append(row['run_id'])
            incomplete_seen.add(row['run_id'])
        code = info.get('comparison_reason_code') or 'comparison_unavailable'
        reasons[code] = reasons.get(code,0)+1
    selected_complete = sum(info.get('comparison_status')=='complete' for _,info in selected)
    initial_complete = sum(info.get('comparison_status')=='complete' for _,info in initial)
    pairs_complete = bool(selected or initial) and not incomplete_ids
    inspection.update(total_records=len(records),eligible_records=sum(is_candidate(row) for row in records),
        scope='selected_pair' if plan['comparison']['mode']=='pair' else 'table_history',
        selected_requested=len(selected),selected_complete=selected_complete,
        initial_requested=len(initial),initial_complete=initial_complete,
        inspection_complete=pairs_complete,
        history_complete=pairs_complete and plan['comparison']['mode']!='pair',
        incomplete_record_ids=incomplete_ids,incomplete_reason_counts=reasons,git_commands=commands,
        note='Completion covers requested Git pairs and fixed paths only; unsupported semantics and actual execution remain separate unknowns.')


def enrich_git(root, records, evidence, findings, limits=None, reader=_read_regular, plan=None,
               inspection=None, progress=None):
    """Compare the selected peer and initial anchor inside one bounded Git view."""
    plan = plan or plan_comparisons(records)
    by_id = {row['run_id']:row for row in records}
    choices = {item['candidate_id']:item for item in plan['rows']}
    initial = by_id.get(plan['comparison'].get('initial_reference_id'))
    initial_ordinal = next((i for i,row in enumerate(records,1) if row is initial),None)
    comparisons,resolutions,trees = {},{},{}
    inspection = inspection if inspection is not None else {}
    commands,completed,selected_complete,initial_complete = 0,0,0,0

    def emit(phase):
        if progress is not None:
            progress({'phase':phase,'completed_records':completed,'total_records':len(records),
                      'selected_complete':selected_complete,'initial_complete':initial_complete,
                      'mode':inspection.get('mode','quick'),'limits':dict(limits or DEFAULT_LIMITS)})

    def metadata(choice, tier, *, anchor=False):
        result = {key:deepcopy(choice[key]) for key in ('reference_id','reference_ids','reference_count',
            'reference_ids_truncated','reference_ordinal','reference_kind','reference_ambiguous')}
        result.update(comparison_mode='initial' if anchor else plan['comparison']['mode'],order_basis='tsv_order',
                      comparison_role='initial_conditions' if anchor else 'selected_peer',
                      comparison_priority=tier,selection_status=choice['selection_status'],
                      lineage_assumed=False,observed_paths=list(OBSERVED_PATHS))
        return result

    def unavailable(choice, tier, code, reason, *, anchor=False):
        selected = choice['selection_status'] not in ('not_selected','no_reference','self_reference','plan_limited')
        actual_code = code if selected else choice['selection_reason_code']
        actual_reason = reason if selected else choice['selection_reason']
        return {'status':'unavailable','reason':reason,**metadata(choice,tier,anchor=anchor),
                'reference_commit':None,'reference_status':'unavailable','changes':[],
                **_comparison('not_run',actual_code,actual_reason),**_path_coverage(None,None),
                'observations':[],'observation_issues':[],'observations_status':'not_run'}

    emit('start')
    try:
        if not records:
            _inspection_summary(records,plan,inspection)
            emit('done')
            return None
        with _view(root,limits,reader) as view:
            trees = view.trees
            seen = set()
            def resolve(row):
                if row['run_id'] in resolutions:
                    return deepcopy(resolutions[row['run_id']])
                value = row['commit'].strip()
                if not value:
                    result = {'status':'missing_ref'}
                elif value not in seen and value not in view.cache and len(seen)>=view.limits['MAX_GIT_RECORDS']:
                    result = {'status':'not_checked','reason':'Distinct-ref bound reached.',
                              **_comparison('not_run','git_ref_bound','Distinct-ref inspection bound reached.')}
                else:
                    seen.add(value)
                    try:
                        result = deepcopy(view.resolve(value))
                    except (OSError,ValueError,_GitUnavailable,subprocess.SubprocessError) as exc:
                        code,reason = _failure(exc)
                        result = {'status':'not_checked','reason':reason,**_comparison('not_run',code,reason)}
                resolutions[row['run_id']] = result
                return deepcopy(result)

            def compare(row, choice, tier, *, anchor=False):
                meta = metadata(choice,tier,anchor=anchor)
                if choice['selection_status'] in ('not_selected','plan_limited'):
                    return {'status':'not_checked',**meta,'reference_status':'not_checked','reference_commit':None,
                            'changes':[],**_path_coverage(None,None),
                            **_comparison('not_run',choice['selection_reason_code'],choice['selection_reason']),
                            'observations':[],'observation_issues':[],'observations_status':'not_run'}
                reference_row = by_id.get(choice['reference_id'])
                distinct = choice['selection_status']=='ready'
                reference = resolve(reference_row) if distinct else {'status':'not_requested'}
                current = resolve(row)
                reference_tree,reference_failure = _tree(view,reference,'reference') if distinct else (None,None)
                current_tree,current_failure = _tree(view,current,'current')
                key = reference.get('resolved_commit'),current.get('resolved_commit')
                cacheable = distinct and all(key)
                if cacheable and key in comparisons:
                    facts = deepcopy(comparisons[key])
                else:
                    facts = {'changes':[],**_path_coverage(reference_tree,current_tree)}
                    if not distinct:
                        facts.update(_comparison('not_run',choice['selection_reason_code'],choice['selection_reason']))
                    elif reference_failure or current_failure:
                        facts.update(_comparison('not_run',*(reference_failure or current_failure)))
                    else:
                        facts.update(_changes(view,reference_tree,current_tree))
                    facts.update(_observations(view,reference_tree,current_tree))
                    if cacheable:
                        comparisons[key] = deepcopy(facts)
                return {**current,**meta,'reference_status':reference['status'],
                        'reference_commit':reference.get('resolved_commit'),**facts}

            for row,tier in priority_order(records,plan['rows']):
                choice = choices[row['run_id']]
                info = compare(row,choice,tier)
                initial_choice = _initial_choice(row,initial,initial_ordinal,plan['comparison']['mode'],choice)
                info['initial_comparison'] = compare(row,initial_choice,tier,anchor=True)
                _bind_git(row,info,evidence,findings)
                selected_complete += int(info['comparison_status']=='complete')
                initial_complete += int(info['initial_comparison']['comparison_status']=='complete')
                completed += 1
                if completed==1 or completed%10==0 or completed==len(records):
                    emit('progress')
            commands = min(view.commands,view.limits['MAX_GIT_COMMANDS'])
    except (OSError,ValueError,_GitUnavailable,subprocess.SubprocessError) as exc:
        code,reason = _failure(exc)
        findings.append(_finding('git_unavailable','Git 补充证据不可用或不完整',reason))
        for row in records:
            if 'git' in row:
                continue
            choice = choices[row['run_id']]
            info = unavailable(choice,'unavailable',code,reason)
            initial_choice = _initial_choice(row,initial,initial_ordinal,plan['comparison']['mode'],choice)
            info['initial_comparison'] = unavailable(initial_choice,'unavailable',code,reason,anchor=True)
            _bind_git(row,info,evidence,findings)
            completed += 1
    _inspection_summary(records,plan,inspection,commands)
    emit('done')
    return _reference_descriptor(records,plan,resolutions,trees)
