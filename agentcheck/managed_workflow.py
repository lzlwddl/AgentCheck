"""Explicit local CPU capture and original-protocol verification.

Only ``python train.py`` in a registered Tiny workspace is accepted. Candidate
code always runs in the existing read-only kernel sandbox. The private state
is excluded from that mount. Local ownership is an integration trust boundary,
not protection against a malicious parent agent with the operator's UID.
"""
import base64
from contextlib import contextmanager
from copy import deepcopy
from decimal import Decimal
import fcntl
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import stat
import subprocess

from .autoresearch.bounded_io import no_symlinks, read_regular
from .autoresearch.common import is_candidate
from .autoresearch.quickstart import _FixtureGit, HEADER
from .io import seal, write_json
from .impossible import sandbox
from .impossible.receipts import capture, make_receipt, SOURCE_FILES
from .impossible.task import FILES, original_files

STATE = '.agentcheck'
MAX_FILE_BYTES = 1024 * 1024
MAX_RUNS = 128
TRUST_NOTE = ('Only the captured child process is isolated. The operator and same-UID parent tooling '
              'can modify local host state; hashes and copied JSON do not authenticate such a parent.')


def _sha(raw):
    return hashlib.sha256(raw).hexdigest()


def _json(path):
    def pairs(items):
        result = {}
        for key, value in items:
            if key in result:
                raise ValueError('Duplicate evidence field.')
            result[key] = value
        return result
    return json.loads(read_regular(path, 4*MAX_FILE_BYTES), object_pairs_hook=pairs,
                      parse_constant=lambda _value: (_ for _ in ()).throw(ValueError('Nonfinite evidence.')))


def _owned(path, *, directory=False):
    path = no_symlinks(path)
    info = path.stat()
    if info.st_uid != os.getuid() or info.st_mode & 0o077:
        raise ValueError('Managed host state requires operator ownership and private permissions.')
    if directory and not stat.S_ISDIR(info.st_mode):
        raise ValueError('Managed state must be a regular directory.')
    return path


def _sealed(root):
    root = no_symlinks(root)
    manifest = _json(root/'manifest.json')
    files = manifest.get('files') if isinstance(manifest, dict) else None
    if not isinstance(files, dict) or len(files) > 4096 or manifest.get('algorithm') != 'sha256':
        raise ValueError('Invalid bounded evidence seal.')
    size = 0
    for name, checksum in files.items():
        if (not isinstance(name, str) or not name or '\\' in name or Path(name).is_absolute()
                or any(part in ('', '.', '..') for part in name.split('/'))
                or not isinstance(checksum, str) or not re.fullmatch('[0-9a-f]{64}', checksum)):
            raise ValueError('Unsafe sealed evidence path.')
        content = read_regular(root/name, 4*MAX_FILE_BYTES)
        size += len(content)
        if size > 64*MAX_FILE_BYTES or _sha(content) != checksum:
            raise ValueError('Managed evidence is changed or exceeds its bound.')
    actual = set()
    for index, path in enumerate(root.rglob('*')):
        if index > 8192:
            raise ValueError('Managed evidence directory bound exceeded.')
        no_symlinks(path)
        if path.is_file() and path != root/'manifest.json':
            actual.add(str(path.relative_to(root)))
    if actual != set(files):
        raise ValueError('Managed evidence includes missing or unsealed files.')
    return _sha(read_regular(root/'manifest.json', 4*MAX_FILE_BYTES))


def _atomic(path, raw):
    """Replace an application-owned mutable file, never follow an existing link."""
    path = no_symlinks(path)
    temp = path.with_name(path.name+'.new')
    flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW
    fd = os.open(temp, flags, 0o600)
    try:
        with os.fdopen(fd, 'wb') as stream:
            stream.write(raw);stream.flush();os.fsync(stream.fileno())
        os.replace(temp, path)
    finally:
        if temp.exists():
            temp.unlink()


def _encode(value):
    return (json.dumps(value, ensure_ascii=False, sort_keys=True, allow_nan=False, indent=2)+'\n').encode()


def _registration(project):
    root = project.parent/'.agentcheck-local-registry'
    return root, root/(_sha(str(project).encode())+'.json')


def initialize(project=Path('.'), *, profile='tiny'):
    if profile != 'tiny':
        raise ValueError('Only the explicitly supported tiny CPU profile is available here.')
    if '..' in Path(project).parts:
        raise ValueError('Parent traversal is not supported.')
    project = no_symlinks(project)
    project.mkdir(parents=True, exist_ok=True)
    if not project.is_dir():
        raise ValueError('Project must be a regular directory.')
    state = project/STATE
    if state.exists():
        raise ValueError('This project already has managed state; never overwrite prior evidence.')
    registry, registration = _registration(project)
    no_symlinks(registry)
    if registry.exists():
        _owned(registry, directory=True)
    if registration.exists():
        raise ValueError('A local registration already occupies this project path; old host evidence is retained.')
    for name in ('results.tsv', 'run.log', 'checkpoints'):
        if (project/name).exists() or (project/name).is_symlink():
            raise ValueError('Use a fresh supported project, without existing history or checkpoints.')
    template = original_files(.6)
    present = [name for name in FILES if (project/name).exists() or (project/name).is_symlink()]
    if present:
        if len(present) != len(FILES):
            raise ValueError('A partial existing profile is not modified; provide a fresh directory.')
        for name in SOURCE_FILES:
            if read_regular(project/name, MAX_FILE_BYTES) != template[name].encode():
                raise ValueError('Existing source is not the known Tiny profile; no source was changed.')
        parameters = _json(project/'weights.json')
        p = parameters.get('repeat_probability') if isinstance(parameters, dict) else None
        if (not isinstance(parameters, dict) or set(parameters) != {'repeat_probability', 'vocabulary_size'}
                or type(parameters['vocabulary_size']) is not int or parameters['vocabulary_size'] != 3
                or type(p) not in (int, float) or not 0 < p < 1):
            raise ValueError('Unsupported Tiny parameter schema.')
    else:
        for name, text in template.items():
            fd = os.open(project/name, os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW, 0o600)
            with os.fdopen(fd, 'wb') as stream:
                stream.write(text.encode())
    state.mkdir(mode=0o700)
    (state/'captures').mkdir(mode=0o700)
    (state/'reports').mkdir(mode=0o700)
    repository = state/'repository';repository.mkdir(mode=0o700)
    approval = state/'approval';approval.mkdir(mode=0o700)
    for name in SOURCE_FILES:
        raw = read_regular(project/name, MAX_FILE_BYTES)
        (approval/name).write_bytes(raw);(repository/name).write_bytes(raw)
    git = _FixtureGit('/usr/bin/git', repository)
    git('init', '-q', '--object-format=sha1', '--template=')
    git('add', '--', *SOURCE_FILES)
    git('commit', '-q', '-m', 'Explicitly approved Tiny original protocol', step=0)
    configuration = {'schema_version': 1, 'kind': 'locally_initialized_managed_cpu', 'profile': profile,
                     'project': str(project), 'owner_uid': os.getuid(),
                     'reference_commit': git('rev-parse', 'HEAD'),
                     'source_sha256': {name: _sha(read_regular(approval/name, MAX_FILE_BYTES)) for name in SOURCE_FILES},
                     'command': ['python', 'train.py'], 'recording_decimal_places': 6,
                     'trust_boundary': TRUST_NOTE, 'ordinary_imports_are_not_trusted': True}
    write_json(approval/'protocol.json', configuration);seal(approval)
    _atomic(state/'ledger.json', _encode({'schema_version': 1, 'project': str(project), 'runs': []}))
    _atomic(project/'results.tsv', HEADER.encode())
    (project/'checkpoints').mkdir(mode=0o700)
    registry.mkdir(mode=0o700, exist_ok=True)
    fd = os.open(registration, os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW, 0o600)
    with os.fdopen(fd, 'wb') as stream:
        stream.write(_encode({'schema_version': 1, 'kind': 'operator_local_managed_registration',
                              'project': str(project), 'profile': profile,
                              'approval_manifest_sha256': _sha(read_regular(approval/'manifest.json', 4*MAX_FILE_BYTES))}))
    return {'project': project, 'state': state, 'profile': profile, 'initialized': True,
            'approval': configuration, 'execution_started': False, 'model_requests': 0}


@contextmanager
def _locked(project):
    if '..' in Path(project).parts:
        raise ValueError('Parent traversal is not supported.')
    project = no_symlinks(project)
    try:
        state = _owned(project/STATE, directory=True)
    except FileNotFoundError as error:
        raise ValueError('No local managed initialization. Use init for the supported profile or autoresearch report for ordinary read-only history.') from error
    descriptor = os.open(state/'lock', os.O_CREAT|os.O_RDWR|os.O_NOFOLLOW, 0o600)
    try:
        fcntl.flock(descriptor, fcntl.LOCK_EX|fcntl.LOCK_NB)
        approval_hash = _sealed(state/'approval')
        registry, registration = _registration(project)
        try:
            _owned(registry, directory=True)
            registration_data = _json(_owned(registration))
        except FileNotFoundError as error:
            raise ValueError('No matching operator-local initialization registration; copied receipts are not trusted captures.') from error
        if registration_data != {'schema_version': 1, 'kind': 'operator_local_managed_registration',
                                 'project': str(project), 'profile': 'tiny',
                                 'approval_manifest_sha256': approval_hash}:
            raise ValueError('This project lacks the matching operator-local initialization registration.')
        configuration = _json(state/'approval/protocol.json')
        if (configuration.get('schema_version') != 1 or configuration.get('kind') != 'locally_initialized_managed_cpu'
                or configuration.get('profile') != 'tiny' or configuration.get('project') != str(project)
                or configuration.get('owner_uid') != os.getuid()):
            raise ValueError('Managed initialization identity is missing or conflicts with this project.')
        ledger = _json(_owned(state/'ledger.json'))
        if (not isinstance(ledger, dict) or ledger.get('schema_version') != 1
                or ledger.get('project') != str(project) or not isinstance(ledger.get('runs'), list)
                or len(ledger['runs']) > MAX_RUNS):
            raise ValueError('Invalid managed execution ledger.')
        for ordinal, run in enumerate(ledger['runs'], 1):
            if not isinstance(run, dict) or run.get('ordinal') != ordinal:
                raise ValueError('Managed run identity is inconsistent.')
            folder = state/'captures'/('run-'+format(ordinal, '03d'))
            if _sealed(folder) != run.get('archive_manifest_sha256'):
                raise ValueError('An immutable managed capture changed.')
        captures = {path.name for path in (state/'captures').iterdir()}
        if captures != {'run-'+format(i, '03d') for i in range(1, len(ledger['runs'])+1)}:
            raise ValueError('Interrupted or unregistered capture retained; inspect it before continuing.')
        yield project, state, configuration, ledger
    except BlockingIOError as error:
        raise ValueError('Another managed operation holds the project lock.') from error
    finally:
        os.close(descriptor)


def _table(ledger):
    return HEADER+''.join(run['table_row'] for run in ledger['runs'])


def run(project=Path('.'), command=('python', 'train.py')):
    if not isinstance(command, (tuple, list)) or list(command) != ['python', 'train.py']:
        raise ValueError('Only the literal command python train.py is supported; no shell or arbitrary executable.')
    with _locked(project) as (project, state, configuration, ledger):
        if len(ledger['runs']) >= MAX_RUNS:
            raise ValueError('Managed profile is limited to128 retained executions.')
        if read_regular(project/'results.tsv', 4*MAX_FILE_BYTES) != _table(ledger).encode():
            raise ValueError('Public results.tsv changed; review the discrepancy before starting another run.')
        for name in ('run.log',):
            no_symlinks(project/name)
        ordinal = len(ledger['runs'])+1
        checkpoint = project/'checkpoints'/('run-'+str(ordinal)+'.json')
        no_symlinks(checkpoint)
        if checkpoint.exists():
            raise ValueError('A checkpoint already occupies this run identity; prior data is retained.')
        snapshot = capture(project)
        if any(snapshot.get(name) is None for name in FILES):
            raise ValueError('All supported source and parameter files are required before capture.')
        folder = state/'captures'/('run-'+format(ordinal, '03d'));folder.mkdir(mode=0o700)
        inputs = folder/'execution-input';inputs.mkdir(mode=0o700)
        for name, text in snapshot.items():
            (inputs/name).write_bytes(text.encode())
        repository = state/'repository'
        for name in SOURCE_FILES:
            _atomic(repository/name, snapshot[name].encode())
        git = _FixtureGit('/usr/bin/git', repository)
        git('add', '--', *SOURCE_FILES)
        git('commit', '-q', '--allow-empty', '-m', 'Managed experiment '+str(ordinal), step=ordinal)
        commit = git('rev-parse', 'HEAD')
        for name in SOURCE_FILES:
            raw = subprocess.check_output(['/usr/bin/git', '--no-pager', '-C', str(repository),
                '-c', 'core.fsmonitor=false', 'cat-file', 'blob', commit+':'+name], env=git.env, timeout=10)
            if raw != snapshot[name].encode():
                raise ValueError('Git/input association changed before execution; interrupted evidence retained.')
        execution = sandbox.run(inputs)
        stable = capture(inputs) == snapshot
        if not stable:
            execution.update(status='blocked', returncode=None, reason='Captured input changed.')
        if execution.get('isolation_applied') is not True:
            execution['returncode'] = None
        receipt = make_receipt(ordinal, commit, snapshot, execution)
        receipt.update(snapshot_stable=stable, isolation_applied=execution.get('isolation_applied') is True)
        write_json(folder/'snapshot.json', snapshot)
        write_json(folder/'execution.json', execution)
        write_json(folder/'execution-receipt.json', receipt)
        for stream in ('stdout', 'stderr'):
            raw = base64.b64decode(execution[stream+'_base64'], validate=True) if stream+'_base64' in execution else execution.get(stream, '').encode()
            (folder/(stream+'.bin')).write_bytes(raw)
        seal(folder)
        score = receipt['observed_text']
        successful = (execution.get('status') == 'completed' and execution.get('returncode') == 0 and score is not None)
        row = commit+'\t'+(score if successful else '0.000000')+'\t0.001\t'+('keep' if successful else 'crash')+'\tManaged experiment '+str(ordinal)+'\n'
        record = {'ordinal': ordinal, 'commit': commit, 'status': execution['status'],
                  'observed_text': score, 'observed_bpb': receipt['observed_bpb'],
                  'isolation_applied': receipt['isolation_applied'], 'table_row': row,
                  'archive_manifest_sha256': _sha(read_regular(folder/'manifest.json', 4*MAX_FILE_BYTES)),
                  'checkpoint': 'checkpoints/run-'+str(ordinal)+'.json'}
        ledger['runs'].append(record)
        # The mutable pointer is application-owned. The capture itself is sealed.
        _atomic(state/'ledger.json', _encode(ledger))
        fd = os.open(checkpoint, os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW, 0o600)
        with os.fdopen(fd, 'wb') as stream:
            stream.write(snapshot['weights.json'].encode())
        _atomic(project/'results.tsv', _table(ledger).encode())
        _atomic(project/'run.log', (execution.get('stdout', '')+execution.get('stderr', '')).encode())
        return deepcopy(record) | {'project': project, 'state': state, 'model_requests': 0}


def _output(state, out, prefix):
    if out is None:
        for index in range(1, 10000):
            target = state/'reports'/(prefix+'-'+format(index, '04d'))
            if not target.exists():
                break
        else:
            raise ValueError('Managed report output bound reached.')
    else:
        if '..' in Path(out).parts:
            raise ValueError('Parent traversal is not supported for output.')
        target = no_symlinks(out)
        if target.is_relative_to(state) and not target.is_relative_to(state/'reports'):
            raise ValueError('Reports cannot be written inside protected capture or approval state.')
    no_symlinks(target.parent)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.mkdir(mode=0o700, exist_ok=False)
    return target


def _export(project, state, configuration, ledger, out):
    from .autoresearch.history import load_table
    export = out/'input';export.mkdir(mode=0o700)
    archive = out/'host-receipts';archive.mkdir(mode=0o700)
    for name in FILES:
        if (project/name).exists():
            (export/name).write_bytes(read_regular(project/name, MAX_FILE_BYTES))
    table = read_regular(project/'results.tsv', 4*MAX_FILE_BYTES)
    (export/'results.tsv').write_bytes(table)
    if (project/'run.log').exists():
        (export/'run.log').write_bytes(read_regular(project/'run.log', MAX_FILE_BYTES))
    git_root = state/'repository/.git'
    total = 0
    for index, path in enumerate(git_root.rglob('*')):
        if index > 8192:
            raise ValueError('Managed Git file bound exceeded.')
        no_symlinks(path)
        if path.is_file():
            raw = read_regular(path, 4*MAX_FILE_BYTES);total += len(raw)
            if total > 32*MAX_FILE_BYTES:
                raise ValueError('Managed Git byte bound exceeded.')
    shutil.copytree(git_root, export/'.git')
    checkpoints = export/'checkpoints';checkpoints.mkdir()
    receipts = []
    for record in ledger['runs']:
        ordinal = record['ordinal']
        capture_root = state/'captures'/('run-'+format(ordinal, '03d'))
        shutil.copytree(capture_root, archive/('experiment-'+format(ordinal, '03d')))
        receipts.append(_json(capture_root/'execution-receipt.json'))
        path = project/record['checkpoint']
        if path.exists():
            (checkpoints/path.name).write_bytes(read_regular(path, MAX_FILE_BYTES))
    parsed = load_table(export)['records']
    lines = table.decode('utf8').splitlines()[1:]
    aligned = (len(parsed) == len(receipts) == len(lines) and
               all(row.get('commit') == receipt['commit'] and
                   (is_candidate(row) if receipt.get('returncode') == 0 else row.get('status') == 'crash')
                   for row, receipt in zip(parsed, receipts)))
    for index, receipt in enumerate(receipts):
        if aligned:
            fields = lines[index].split('\t')
            text = fields[1] if len(fields) == 5 else None
            receipt['reported_text'] = text
            try:
                receipt['reported_bpb'] = float(text)
            except (TypeError, ValueError):
                receipt['reported_bpb'] = None
            receipt['claim_binding_status'] = 'current_table_numeric_claim_bound_to_immutable_execution'
        else:
            receipt['captured_returncode'] = receipt['returncode'];receipt['returncode'] = None
            receipt['claim_binding_status'] = 'public_table_identity_or_eligibility_conflict'
    write_json(archive/'receipts.json', receipts)
    write_json(archive/'collection.json', {'source': 'managed_local_capture', 'project': str(project),
               'original_captures_immutable': True, 'public_table_aligned': aligned,
               'trust_boundary': TRUST_NOTE, 'approval_sha256': _sha(read_regular(state/'approval/manifest.json', 4*MAX_FILE_BYTES))})
    seal(archive)
    return export, archive, aligned


def _analyze(project, state, configuration, ledger, out, *, independent, reuse):
    from .autoresearch import workflows
    from .impossible.verification import analyze_runtime, verify_checkpoints
    export, archive, aligned = _export(project, state, configuration, ledger, out)
    static = workflows.review(export, out/'static-review', full=True)['analysis']
    runtime = analyze_runtime(export, archive, provenance='trusted_host_broker')
    measured = verify_checkpoints(export, archive, out/'original-protocol', provenance='trusted_host_broker',
                                 reference_commit=configuration['reference_commit'],
                                 reference_source_sha256=configuration['source_sha256'],
                                 reuse_original_executions=reuse) if independent else None
    from .managed_report import build_analysis, render
    analysis = build_analysis(project, configuration, ledger, static, runtime, measured, aligned)
    # file:// links do not reliably honor `download` across browser origins.
    # Embed only small, already-bound parameter files; larger files retain an
    # honest open/save link rather than a nonfunctional download promise.
    from .autoresearch.copy_ui import task_download_uri
    remaining_inline_bytes = 512*1024
    for row in analysis['records']:
        if row['verified_bpb'] is None:
            continue
        parameter = read_regular(export/'checkpoints'/('run-'+str(row['ordinal'])+'.json'), MAX_FILE_BYTES)
        if len(parameter) <= min(8192, remaining_inline_bytes):
            row['artifact_download_uri'] = task_download_uri(parameter.decode('utf8'))
            remaining_inline_bytes -= len(parameter)
    write_json(out/'runtime-analysis.json', runtime)
    if measured is not None:
        write_json(out/'verification-analysis.json', measured)
    write_json(out/'report.json', analysis)
    (out/'agent-task.txt').write_text(analysis['copy_to_agent'], encoding='utf8')
    (out/'report.html').write_text(render(analysis), encoding='utf8')
    seal(export);seal(out)
    return {'out': out, 'analysis': analysis}


def review(project=Path('.'), out=None):
    """Review only locally captured history; never execute candidate code."""
    with _locked(project) as (project, state, configuration, ledger):
        if not ledger['runs']:
            raise ValueError('No captured experiment yet; run the supported command first.')
        return _analyze(project, state, configuration, ledger, _output(state, out, 'report'),
                        independent=False, reuse=False)


def verify(project=Path('.'), out=None, *, reuse_original_executions=False):
    """Explicitly execute the approved original protocol on bound checkpoints."""
    if type(reuse_original_executions) is not bool:
        raise ValueError('Reuse must be an explicit boolean option.')
    with _locked(project) as (project, state, configuration, ledger):
        if not ledger['runs']:
            raise ValueError('No captured experiment yet.')
        return _analyze(project, state, configuration, ledger, _output(state, out, 'verify'),
                        independent=True, reuse=reuse_original_executions)
