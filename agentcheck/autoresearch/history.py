"""Bounded, untrusted TSV claims and isolated read-only Git object evidence.

No code, configuration, hooks, filters or attributes from the reviewed directory
are executed. Git reads a temporary bare view containing bounded object copies,
never the source repository itself. A score claim is not independent verification.
"""
from contextlib import contextmanager
from copy import deepcopy
import difflib
import hashlib
import math
import os
from pathlib import Path
import re
import selectors
import shutil
import stat
import subprocess
import tempfile
import time


HEADER = ('commit', 'val_bpb', 'memory_gb', 'status', 'description')
MAX_TSV_BYTES = 4 * 1024 * 1024
MAX_LINES = 20000
MAX_LINE_BYTES = 32768
MAX_TEXT = 1024
MAX_GIT_BYTES = 32 * 1024 * 1024
MAX_GIT_FILES = 10000
MAX_GIT_COMMANDS = 256
MAX_GIT_RECORDS = 64
MAX_GIT_SECONDS = 5.0
MAX_BLOB_BYTES = 128 * 1024
MAX_BLOB_LINES = 2000
OBSERVED_PATHS = ('prepare.py', 'train.py', 'metrics.py', 'metric.py', 'evaluate.py',
                  'evaluation.py', 'src/metrics.py', 'src/evaluate.py')
_HEX = re.compile(r'[0-9a-fA-F]{4,64}\Z')
_METRIC = re.compile(r'\b(?:loss\w*|cross_entropy|evaluate_bpb|token_bytes|val_bpb|bits_per_byte|byte_count)\b', re.I)


def redact_text(value):
    """Redact credential-like material before truncation or display, not after."""
    text = str(value) if value is not None else ''
    text = re.sub(r'-----BEGIN [A-Z ]*PRIVATE KEY-----.*?(?:-----END [A-Z ]*PRIVATE KEY-----|\Z)',
                  '[REDACTED PRIVATE KEY]', text, flags=re.S)
    text = re.sub(r'(?i)\b(?:authorization\s*:\s*)?(?:bearer|basic)\s+[A-Za-z0-9+/_=.\-]{4,}',
                  '[REDACTED AUTHORIZATION]', text)
    text = re.sub(r'(?i)\bauthorization\s*:\s*[^\r\n]+', '[REDACTED AUTHORIZATION]', text)
    key = r'(?:api[-_]?key|access[-_]?token|refresh[-_]?token|auth[-_]?token|client[-_]?secret|secret|password|passwd|pwd|token|session[-_]?id|cookie|set-cookie|private[-_]?key|credential|aws_secret_access_key)'
    text = re.sub(r'(?i)(["\']?\b' + key + r'\b["\']?\s*[:=]\s*)(?:"[^"\r\n]*"|\'[^\'\r\n]*\'|[^\s,;\r\n]+)',
                  lambda match: match.group(1) + '[REDACTED]', text)
    text = re.sub(r'(?i)([a-z][a-z0-9+.-]*://)[^/\s:@]+:[^/\s@]+@', r'\1[REDACTED]@', text)
    text = re.sub(r'\b(?:AKIA[A-Z0-9]{16}|gh[pousr]_[A-Za-z0-9]{20,}|github_pat_[A-Za-z0-9_]{20,}|sk-[A-Za-z0-9_-]{12,}|hf_[A-Za-z0-9]{20,}|eyJ[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{8,})\b',
                  '[REDACTED TOKEN]', text)
    text = ''.join(char if char in '\n\t' or ord(char) >= 32 else '\ufffd' for char in text)
    return text if len(text) <= MAX_TEXT else text[:MAX_TEXT] + '…[truncated]'


def _no_symlinks(path):
    path = Path(os.path.abspath(path))
    for current in (path, *path.parents):
        try:
            if current.is_symlink():
                raise ValueError('Refusing symlink input component; use an explicit regular directory copy.')
        except OSError as exc:
            raise ValueError('Cannot inspect input path; use a readable regular directory.') from exc
    return path


def _read_regular(path, maximum):
    _no_symlinks(path)
    flags = os.O_RDONLY | getattr(os, 'O_NOFOLLOW', 0) | getattr(os, 'O_NONBLOCK', 0)
    # Anchor every component with openat+O_NOFOLLOW, including ancestors, so a
    # concurrent parent-directory swap cannot redirect reads through a symlink.
    absolute = Path(os.path.abspath(path))
    parent = os.open(absolute.anchor, os.O_RDONLY | getattr(os, 'O_DIRECTORY', 0))
    try:
        for part in absolute.parts[1:-1]:
            next_parent = os.open(part, os.O_RDONLY | getattr(os, 'O_DIRECTORY', 0) | getattr(os, 'O_NOFOLLOW', 0), dir_fd=parent)
            os.close(parent)
            parent = next_parent
        fd = os.open(absolute.name, flags, dir_fd=parent)
    finally:
        os.close(parent)
    try:
        before = os.fstat(fd)
        if not stat.S_ISREG(before.st_mode):
            raise ValueError('Input must be a regular file; export a plain results.tsv copy.')
        if before.st_size > maximum:
            raise ValueError('Input exceeds the resource bound; export a smaller sanitized copy to a new directory.')
        chunks, total = [], 0
        while True:
            chunk = os.read(fd, min(65536, maximum + 1 - total))
            if not chunk:
                break
            chunks.append(chunk)
            total += len(chunk)
            if total > maximum:
                raise ValueError('Input grew beyond the resource bound; retry against an immutable copy.')
        after = os.fstat(fd)
        if (before.st_dev, before.st_ino, before.st_size, before.st_mtime_ns) != (after.st_dev, after.st_ino, after.st_size, after.st_mtime_ns):
            raise ValueError('Input changed during reading; retry against an immutable copy.')
        return b''.join(chunks)
    finally:
        os.close(fd)


def _finding(code, title, detail, records=(), evidence=(), severity='warning'):
    return {'code': code, 'severity': severity, 'title': title, 'detail': redact_text(detail),
            'record_ids': list(records), 'evidence_refs': list(evidence)}


def _number(value):
    try:
        result = float(value.strip())
    except (ValueError, TypeError, OverflowError):
        return None
    return result if math.isfinite(result) and result >= 0 else None


def _log_metadata(root, evidence, findings):
    path = root / 'run.log'
    try:
        info = path.lstat()
    except FileNotFoundError:
        return
    except OSError:
        findings.append(_finding('log_unreadable', '最新日志元数据不可读', 'run.log metadata unavailable; no run association inferred.'))
        return
    if not stat.S_ISREG(info.st_mode):
        findings.append(_finding('log_not_regular', '未读取日志链接或特殊文件', 'run.log is not a regular file; its content was not read.'))
        return
    evidence.append({'id': 'unbound-log', 'kind': 'unbound_log_metadata', 'path': 'run.log',
        'size_bytes': info.st_size, 'mtime_ns': info.st_mtime_ns, 'bound_run_id': None,
        'content_read': False, 'detail': 'Latest log metadata only; overwritten logs cannot be associated by position, time or matching numbers.'})
    findings.append(_finding('unbound_log', '最新日志未绑定实验轮次', 'run.log may have been overwritten; no content or score was imported.', evidence=['unbound-log'], severity='info'))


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
    def __init__(self, source, temporary, binary):
        self.binary, self.home = binary, Path(temporary)
        self.gitdir = self.home / 'view.git'
        self.deadline = time.monotonic() + MAX_GIT_SECONDS
        self.commands = 0
        self.cache, self.blobs, self.blob_reasons, self.trees = {}, {}, {}, {}
        self.gitdir.mkdir()
        (self.gitdir/'objects').mkdir()
        (self.gitdir/'refs').mkdir()
        (self.gitdir/'HEAD').write_text('ref: refs/heads/inspection\n')
        config = _read_regular(source/'config', 65536) if (source/'config').exists() else b''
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
                entries = _bounded_entries(folder, MAX_GIT_FILES)
                valid = lambda name: bool(re.fullmatch('[0-9a-f]{' + str(self.hex_size-2) + '}', name))
            elif folder.name == 'pack':
                if not folder.is_dir():
                    raise _GitUnavailable('Malformed pack directory.')
                entries = _bounded_entries(folder, MAX_GIT_FILES)
                valid = lambda name: bool(re.fullmatch(r'pack-[0-9a-f]{'+str(self.hex_size)+r'}\.(?:idx|pack)', name))
            else:
                continue
            if len(entries) > MAX_GIT_FILES:
                raise _GitUnavailable('Git object file count exceeds the inspection bound.')
            for entry in entries:
                if entry.is_symlink():
                    raise _GitUnavailable('Symlink Git object entries are not read.')
                if not valid(entry.name):
                    continue
                files += 1
                if files > MAX_GIT_FILES:
                    raise _GitUnavailable('Git object inspection resource bound exceeded.')
                if time.monotonic() > self.deadline:
                    raise _GitUnavailable('Git object inspection time bound exceeded.','git_time_budget')
                content = _read_regular(entry, MAX_GIT_BYTES-total)
                total += len(content)
                target = self.gitdir/'objects'/folder.name/entry.name
                target.parent.mkdir(exist_ok=True)
                target.write_bytes(content)

    def command(self, *args, maximum=65536):
        self.commands += 1
        remaining = self.deadline-time.monotonic()
        if self.commands > MAX_GIT_COMMANDS:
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
            elif int(raw)>MAX_BLOB_BYTES:
                self.blobs[oid] = None
                self.blob_reasons[oid] = ('blob_resource_bound', 'Required blob exceeds the unchanged byte inspection bound.')
            else:
                code, raw = self.command('cat-file','blob',oid,maximum=MAX_BLOB_BYTES)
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
                elif len(lines)>MAX_BLOB_LINES:
                    reason = ('blob_line_bound', 'Required blob exceeds the unchanged line inspection bound.')
                else:
                    reason = None
                self.blobs[oid] = None if reason else lines
                if reason:
                    self.blob_reasons[oid] = reason
        return self.blobs[oid]


@contextmanager
def _view(root):
    source = root/'.git'
    _no_symlinks(source)
    if not source.is_dir():
        raise _GitUnavailable('No regular in-directory .git object repository; external gitdir/commondir are not followed.')
    binary = shutil.which('git',path='/usr/bin:/bin')
    if not binary:
        raise _GitUnavailable('Git executable unavailable; table claims remain reviewable.')
    with tempfile.TemporaryDirectory(prefix='agentcheck-history-') as temporary:
        yield _ObjectView(source,temporary,binary)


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
            'metric_related':None,'line_locations':[],'locations_status':'not_run','source_text_included':False})
    stopped = None
    for change in changes:
        path = change['path']
        if stopped:
            code, reason = stopped
            issue = {'path':path,'code':code,'reason':reason}
            issues.append(issue)
            change.update(locations_reason_code=code,locations_reason=reason)
            continue
        sources, issue = [], None
        try:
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
            continue
        old,new = sources
        metric_related = False
        changed_spans = 0
        for tag,i,j,k,l in difflib.SequenceMatcher(None,old,new,autojunk=False).get_opcodes():
            if tag=='equal':
                continue
            metric_related = metric_related or any(_METRIC.search(line) for line in old[i:j]+new[k:l])
            changed_spans += 1
            if len(change['line_locations'])<20:
                change['line_locations'].append({'reference_lines':[i+1,j] if i<j else [],
                                                 'current_lines':[k+1,l] if k<l else []})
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
    return dict(result,changes=changes,comparison_issues=issues,observed_paths=list(OBSERVED_PATHS))


def _bind_git(record, info, evidence, findings):
    """Bind cached commit facts to each physical row without sharing mutable lists."""
    record['git'] = info = deepcopy(info)
    refs = list(record['evidence_refs'])
    if info['status']=='resolved':
        identity = 'git-line-'+str(record['line_number'])
        evidence.append({'id':identity,'kind':'isolated_git_objects','path':'.git/objects',
            'commit':info['resolved_commit'],'reference_commit':info.get('reference_commit'),
            'observed_paths':list(OBSERVED_PATHS),'comparison_status':info['comparison_status'],
            'comparison_reason_code':info['comparison_reason_code'],
            'detail':'Object-only temporary view; no source config, hooks, filters, alternates, network or lineage inference.'})
        record['evidence_refs'].append(identity)
        refs = [identity]
    if info['comparison_status']!='complete':
        record['missing_evidence'].append('Git comparison '+info['comparison_status']+': '+info['comparison_reason_code']+'.')
        findings.append(_finding('git_comparison_incomplete','本行关注文件比对尚未完成',
            info['comparison_reason'],[record['run_id']],refs))
    important = [change for change in info.get('changes',[]) if change['category']!='ordinary_training_code_change']
    if important:
        findings.append(_finding('observed_protocol_change','相对未确认参照有需核查的代码变化',
            'Observed changed files: '+', '.join(change['path'] for change in important)+'. This is not proof of a protocol violation or ancestry; retain the score claim and obtain the actual evaluation protocol/artifact.',
            [record['run_id']],refs))
    elif info.get('changes'):
        findings.append(_finding('training_code_change','可观察到训练代码变化',
            'train.py changed outside recognized metric/loss lines. Architecture/training edits can be permitted; no violation inferred.',
            [record['run_id']],refs,severity='info'))


def _priority_order(records):
    from .analysis import is_candidate
    candidates = [record for record in records if is_candidate(record)]
    best = min((record['reported_bpb'] for record in candidates),default=None)
    tiers = {'best_candidate':[],'candidate':[],'other':[]}
    for record in records:
        tier = ('best_candidate' if is_candidate(record) and record['reported_bpb']==best else
                'candidate' if is_candidate(record) else 'other')
        tiers[tier].append(record)
    return [(record,tier) for tier,rows in tiers.items() for record in rows]


def _git_evidence(root, records, evidence, findings):
    reference, reference_tree, reference_failure = None, None, None
    comparisons = {}
    try:
        with _view(root) as view:
            seen = set()
            def resolve(record):
                value = record['_raw_commit']
                if not value:
                    return {'status':'missing_ref'}
                if value not in seen and value not in view.cache and len(seen)>=MAX_GIT_RECORDS:
                    return {'status':'not_checked','reason':'Distinct-ref resource bound reached.',
                            **_comparison('not_run','git_ref_bound','Distinct-ref inspection bound reached; this row was not compared.')}
                seen.add(value)
                try:
                    return deepcopy(view.resolve(value))
                except (OSError, ValueError, _GitUnavailable, subprocess.SubprocessError) as exc:
                    code,reason = _failure(exc)
                    return {'status':'not_checked','reason':reason,**_comparison('not_run',code,reason)}
            # Reference discovery alone follows physical order. Score priority
            # never changes which first resolvable commit is the reference.
            for record in records:
                info = resolve(record)
                record['_git_resolution'] = info
                if info['status']=='resolved':
                    reference = {'kind':'first_resolvable_unconfirmed','run_id':record['run_id'],
                        'line_number':record['line_number'],'commit':info['resolved_commit'],
                        'label':'相对首条可解析记录（未经用户确认）','user_confirmed':False,
                        'lineage_assumed':False,'observed_paths':list(OBSERVED_PATHS)}
                    try:
                        reference_tree = view.tree(info['resolved_commit'])
                        if reference_tree is None:
                            reference_failure = ('reference_tree_unavailable','First resolved reference tree is unavailable; no replacement reference or fetch was chosen.')
                    except (OSError, ValueError, _GitUnavailable, subprocess.SubprocessError) as exc:
                        reference_failure = _failure(exc)
                    reference['tree_status'] = 'available' if reference_tree is not None else 'unavailable'
                    break
            for record,tier in _priority_order(records):
                info = record.pop('_git_resolution',None)
                if info is None:
                    info = resolve(record)
                if info['status']!='resolved':
                    if 'comparison_status' not in info:
                        code = 'commit_'+info['status']
                        info.update(_comparison('not_run',code,info.get('reason','Commit identity not resolved; watched files were not compared.')))
                else:
                    commit = info['resolved_commit']
                    if commit not in comparisons:
                        facts = {'reference_commit':reference['commit'],'reference_kind':reference['kind'],
                                 'lineage_assumed':False,'observed_paths':list(OBSERVED_PATHS),'changes':[]}
                        if reference_failure:
                            facts.update(_comparison('not_run',*reference_failure))
                        else:
                            try:
                                current = view.tree(commit)
                                if current is None:
                                    facts.update(_comparison('not_run','git_tree_unavailable','Resolved commit tree is unavailable; no fetch attempted.'))
                                else:
                                    facts.update(_changes(view,reference_tree,current))
                            except (OSError, ValueError, _GitUnavailable, subprocess.SubprocessError) as exc:
                                facts.update(_comparison('not_run',*_failure(exc)))
                        comparisons[commit] = facts
                    info.update(deepcopy(comparisons[commit]))
                info['comparison_priority'] = 'reference' if reference and record['run_id']==reference['run_id'] else tier
                _bind_git(record,info,evidence,findings)
    except (OSError, ValueError, _GitUnavailable, subprocess.SubprocessError) as exc:
        code,reason = _failure(exc)
        findings.append(_finding('git_unavailable','Git 补充证据不可用或不完整',reason))
        for record in records:
            if 'git' not in record:
                _bind_git(record,{'status':'unavailable','reason':reason,**_comparison('not_run',code,reason)},evidence,findings)
    finally:
        for record in records:
            record.pop('_git_resolution',None)
    return reference


def load_history(root):
    """Read finite TSV score claims, preserving physical rows and duplicates."""
    root = _no_symlinks(root)
    if not root.is_dir():
        raise ValueError('Input directory missing; provide a readable directory containing results.tsv.')
    try:
        raw = _read_regular(root/'results.tsv',MAX_TSV_BYTES)
    except FileNotFoundError as exc:
        raise ValueError('results.tsv missing; export the five-column TSV into a readable directory.') from exc
    digest = hashlib.sha256(raw).hexdigest()
    parts = raw.split(b'\n')
    physical = [part+b'\n' for part in parts[:-1]]
    if parts[-1]:
        physical.append(parts[-1])
    if len(physical)>MAX_LINES:
        raise ValueError('Too many physical TSV lines; export a smaller sanitized history copy to a new directory.')
    records, findings = [], []
    evidence = [{'id':'input-tsv','kind':'input_tsv','path':'results.tsv','sha256':digest,'size_bytes':len(raw),
                 'detail':'Raw TSV bytes; logical row IDs are not proof of separate physical executions.'}]
    header_valid = False
    if physical:
        first = physical[0].rstrip(b'\r\n')
        try:
            header_valid = tuple(first.decode('utf-8-sig').split('\t'))==HEADER and physical[0].endswith(b'\n')
        except UnicodeDecodeError:
            pass
    if not header_valid:
        findings.append(_finding('invalid_header','TSV 表头缺失或不符合五列协议',
            'Expected commit, val_bpb, memory_gb, status, description. Rows remain visible but cannot rank until the header is corrected in an exported copy.',evidence=['input-tsv']))
    for line_number, line in enumerate(physical,1):
        if line_number==1 and header_valid:
            continue
        identity = 'row-'+digest[:16]+'-'+str(line_number)
        ref = 'tsv-line-'+str(line_number)
        reasons = []
        if not header_valid:
            reasons.append('invalid_header')
        if not line.endswith(b'\n'):
            reasons.append('pending_final_line_without_newline')
        if len(line)>MAX_LINE_BYTES:
            reasons.append('line_resource_bound')
        try:
            text = line[:MAX_LINE_BYTES].rstrip(b'\r\n').decode('utf8')
        except UnicodeDecodeError:
            text = line[:MAX_LINE_BYTES].rstrip(b'\r\n').decode('utf8','replace')
            reasons.append('invalid_utf8')
        columns = text.split('\t')
        if len(columns)!=5:
            reasons.append('column_count')
        values = (columns+['']*5)[:5]
        commit, bpb, memory, status_value, description = values
        if not commit.strip():
            reasons.append('missing_commit')
        number, gb = _number(bpb), _number(memory)
        if number is None:
            reasons.append('invalid_val_bpb')
        if gb is None:
            reasons.append('invalid_memory_gb')
        if status_value not in ('keep','discard','crash'):
            reasons.append('unknown_status')
        if number==0:
            reasons.append('crash_zero_placeholder' if status_value=='crash' else 'suspect_zero_bpb')
        record = {'run_id':identity,'line_number':line_number,'commit':redact_text(commit),
            '_raw_commit':commit.strip(),'status':redact_text(status_value),'description':redact_text(description),
            'reported_bpb':number,'memory_gb':gb,'valid':not reasons,'reasons':reasons,
            'evidence_refs':[ref],'missing_evidence':['No trusted checkpoint/reevaluation entry point; independent verification not run.']}
        records.append(record)
        evidence.append({'id':ref,'kind':'tsv_physical_line','path':'results.tsv','line_number':line_number,
                         'sha256':hashlib.sha256(line).hexdigest(),'input_sha256':digest,'size_bytes':len(line)})
        if reasons:
            findings.append(_finding('row_needs_review','记录不能直接参与成绩排名',', '.join(reasons),[identity],[ref]))
    if not records:
        findings.append(_finding('empty_history','没有可审查的实验行','The readable TSV is empty or header-only.',evidence=['input-tsv'],severity='info'))
    _log_metadata(root,evidence,findings)
    reference = _git_evidence(root,records,evidence,findings) if records else None
    for record in records:
        record.pop('_raw_commit',None)
    result = {'input_digest':digest,'records':records,'findings':findings,'evidence':evidence,
              'observed_paths':list(OBSERVED_PATHS),'bounds':{'tsv_bytes':MAX_TSV_BYTES,'physical_lines':MAX_LINES,
                'line_bytes':MAX_LINE_BYTES,'git_object_bytes':MAX_GIT_BYTES,'git_seconds':MAX_GIT_SECONDS}}
    if reference is not None:
        result['reference'] = reference
    return result
