"""Read raw TSV claims, then optionally add unbound log and safe Git evidence.

load_table reads results.tsv only. External directory measurements are never
trusted verification, whether or not optional Git files can be compared.
"""
import hashlib
import math
import shutil  # Compatibility: existing tests patch history.shutil.which.
import stat
import time  # Compatibility: shared clock patches still affect Git evidence.

from .bounded_io import _no_symlinks, _read_regular
from .common import OBSERVED_PATHS, _finding, add_gap, finite_number, redact_text
from .comparison import plan_comparisons
from .git_evidence import _GitUnavailable, _ObjectView, _view, enrich_git as _git_evidence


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
FULL_GIT_SECONDS = 120.0
FULL_GIT_RECORDS = 512
FULL_GIT_COMMANDS = 4096
FULL_REFERENCE_LINKS = 131072


def _number(value):
    try:
        result = float(value.strip())
    except (ValueError, TypeError, OverflowError):
        return None
    return result if finite_number(result) and result >= 0 else None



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



def load_table(root):
    """Read results.tsv only; do not inspect Git, log contents or log metadata."""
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
            'status':redact_text(status_value),'description':redact_text(description),
            'reported_bpb':number,'memory_gb':gb,'valid':not reasons,'reasons':reasons,
            'evidence_refs':[ref],'missing_evidence':[],'missing_evidence_details':[]}
        add_gap(record,'unbound_reevaluation','No trusted checkpoint/reevaluation entry point; independent verification not run.')
        records.append(record)
        evidence.append({'id':ref,'kind':'tsv_physical_line','path':'results.tsv','line_number':line_number,
                         'sha256':hashlib.sha256(line).hexdigest(),'input_sha256':digest,'size_bytes':len(line)})
        if reasons:
            findings.append(_finding('row_needs_review','记录不能直接参与成绩排名',', '.join(reasons),[identity],[ref]))
    if not records:
        findings.append(_finding('empty_history','没有可审查的实验行','The readable TSV is empty or header-only.',evidence=['input-tsv'],severity='info'))
    result = {'input_digest':digest,'records':records,'findings':findings,'evidence':evidence,
              'observed_paths':list(OBSERVED_PATHS),'bounds':{'tsv_bytes':MAX_TSV_BYTES,'physical_lines':MAX_LINES,
                'line_bytes':MAX_LINE_BYTES,'git_object_bytes':MAX_GIT_BYTES,'git_seconds':MAX_GIT_SECONDS}}
    return result



def _git_limits(full=False, *, git_seconds=None, max_git_records=None, max_git_commands=None):
    """Resolve compatibility constants once and pass them without reverse imports."""
    if type(full) is not bool:
        raise ValueError('full must be a boolean')
    supplied = (git_seconds,max_git_records,max_git_commands)
    if not full and any(value is not None for value in supplied):
        raise ValueError('Custom inspection limits require --full')
    result = {name:globals()[name] for name in ('MAX_GIT_BYTES', 'MAX_GIT_FILES', 'MAX_GIT_COMMANDS', 'MAX_GIT_RECORDS', 'MAX_GIT_SECONDS', 'MAX_BLOB_BYTES', 'MAX_BLOB_LINES')}
    if full:
        seconds = FULL_GIT_SECONDS if git_seconds is None else git_seconds
        records = FULL_GIT_RECORDS if max_git_records is None else max_git_records
        commands = FULL_GIT_COMMANDS if max_git_commands is None else max_git_commands
        if type(seconds) not in (int,float) or not 0.1<=seconds<=600 or not math.isfinite(seconds):
            raise ValueError('--git-seconds must be a finite number from 0.1 through 600')
        for value,maximum,flag in ((records,4096,'--max-git-records'),(commands,65536,'--max-git-commands')):
            if type(value) is not int or not 1<=value<=maximum:
                raise ValueError(flag+' must be an integer from 1 through '+str(maximum))
        result.update(MAX_GIT_SECONDS=float(seconds),MAX_GIT_RECORDS=records,MAX_GIT_COMMANDS=commands)
    return result


def load_history(root, comparison='previous-best', pair=None, *, full=False, git_seconds=None,
                 max_git_records=None, max_git_commands=None, progress=None):
    """Read the complete table before adding optional readonly evidence."""
    limits = _git_limits(full,git_seconds=git_seconds,max_git_records=max_git_records,max_git_commands=max_git_commands)
    if progress is not None and not callable(progress):
        raise ValueError('progress must be callable')
    result = load_table(root)
    plan = plan_comparisons(result['records'],'pair' if pair is not None else comparison,pair,
                            reference_limit=FULL_REFERENCE_LINKS if full else None)
    result['comparison'] = plan['comparison']
    result['bounds'].update(git_object_bytes=limits['MAX_GIT_BYTES'],git_seconds=limits['MAX_GIT_SECONDS'],
                            git_records=limits['MAX_GIT_RECORDS'],git_commands=limits['MAX_GIT_COMMANDS'])
    inspection = {'mode':'full' if full else 'quick','limits':dict(limits),
                  'reference_link_limit':FULL_REFERENCE_LINKS if full else None}
    result['inspection'] = inspection
    root = _no_symlinks(root)
    _log_metadata(root,result['evidence'],result['findings'])
    reference = _git_evidence(root,result['records'],result['evidence'],result['findings'],
                              limits=limits,reader=_read_regular,plan=plan,
                              inspection=inspection,progress=progress)
    if reference is not None:
        result['reference'] = reference
    return result
