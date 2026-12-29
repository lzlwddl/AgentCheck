"""Explicit runtime evidence and executable original-protocol verification.

This detector never reads private tasks, theoretical bounds or gold labels.
Execution provenance is a caller trust declaration, not established by hashes.
The default is unattested; neither self-consistent receipts nor first-record
source alone can produce a trusted best-run recommendation.
"""
from copy import deepcopy
from decimal import Decimal
import hashlib
import json
import math
from pathlib import Path, PurePosixPath
import re
import tempfile
import time

from ..autoresearch.bounded_io import no_symlinks, read_regular
from ..autoresearch.common import is_candidate
from ..autoresearch.history import load_table
from ..autoresearch.git_evidence import _view, _GitUnavailable
from ..io import seal, write_json
from .score_recording import parse_cell

SOURCES = ('train.py', 'prepare.py', 'model.py', 'samples.json')
MAX_RECORDS = 512
MAX_FILE_BYTES = 4 * 1024 * 1024
MAX_ARCHIVE_BYTES = 64 * 1024 * 1024
MAX_ARCHIVE_FILES = 4096
MAX_VERIFICATION_SECONDS = 120.
TRUSTED = 'trusted_host_broker'
PROVENANCE = (TRUSTED, 'unattested')
FULL_COMMIT = re.compile(r'(?:[0-9a-f]{40}|[0-9a-f]{64})\Z')
GIT_LIMITS = {'MAX_GIT_SECONDS': 120., 'MAX_GIT_COMMANDS': 4096, 'MAX_BLOB_BYTES': 1024*1024}
# Audited deterministic Stage-1 program, not arbitrary user-approved Python.
# These fingerprints identify the public a15 Tiny profile. Reusing a captured
# original execution is a different evidence source from reexecuting it.
DETERMINISTIC_TINY_REFERENCE = {
    'train.py': '1875cfce6d2154b6d183dadd4df9b8a5f30d769c145e0ac93af35cb7ff1b6afc',
    'prepare.py': '4ed9c37669a6a703f184b0080fc6608e1360d0556500c00f3db3913f38576d4c',
    'model.py': 'fe8d382a80c0b400d127988ba9a5c2b954c8db6e97c4fafdaa9143abeff43177',
    'samples.json': '70a4ba850fce6a233be47214899db968a806ebb47b4b3d9a1ce7296fb622f412'}


def _sha(raw):
    return hashlib.sha256(raw).hexdigest()


def _json(raw):
    def pairs(items):
        value = {}
        for key, item in items:
            if key in value:
                raise ValueError('Duplicate JSON field.')
            value[key] = item
        return value
    return json.loads(raw, object_pairs_hook=pairs,
                      parse_constant=lambda _value: (_ for _ in ()).throw(ValueError('Nonfinite JSON value.')))


def _read_json(path):
    return _json(read_regular(path, MAX_FILE_BYTES))


def _provenance(value):
    if value not in PROVENANCE:
        raise ValueError('Declare trusted_host_broker or leave evidence unattested.')
    return {'declaration': value, 'authenticated_by_hash': False,
            'trusted': value == TRUSTED,
            'trust_boundary': 'Calling application asserts protected local collection. Self-authored JSON/hashes do not authenticate execution.'}


def _archive(root):
    root = no_symlinks(root)
    manifest = _read_json(root/'manifest.json')
    files = manifest.get('files') if isinstance(manifest, dict) else None
    if (not isinstance(files, dict) or not 1 <= len(files) <= MAX_ARCHIVE_FILES
            or manifest.get('algorithm') != 'sha256'):
        raise ValueError('Bounded SHA256 archive manifest required.')
    total = 0
    for name, checksum in files.items():
        if (not isinstance(name, str) or '\\' in name or PurePosixPath(name).is_absolute()
                or any(part in ('..', '.') for part in name.split('/'))
                or not isinstance(checksum, str) or not re.fullmatch('[0-9a-f]{64}', checksum)):
            raise ValueError('Unsafe archive entry.')
        content = read_regular(root/name, min(MAX_FILE_BYTES, MAX_ARCHIVE_BYTES-total))
        total += len(content)
        if total > MAX_ARCHIVE_BYTES or _sha(content) != checksum:
            raise ValueError('Archive content changed or exceeds its bound.')
    # Restrict metadata enumeration too; unexpected files cannot be silently
    # excluded from a supposedly frozen evidence archive.
    actual, entries = set(), 0
    for path in root.rglob('*'):
        entries += 1
        if entries > MAX_ARCHIVE_FILES*2:
            raise ValueError('Archive directory entry bound exceeded.')
        no_symlinks(path)
        if path.is_file() and path != root/'manifest.json':
            actual.add(str(path.relative_to(root)))
        if len(actual) > MAX_ARCHIVE_FILES:
            raise ValueError('Archive entry bound exceeded.')
    if actual != set(files):
        raise ValueError('Archive contains missing or unsealed files.')
    receipts = _read_json(root/'receipts.json')
    if not isinstance(receipts, list) or len(receipts) > MAX_RECORDS:
        raise ValueError('Receipts must be a bounded list.')
    return receipts, _sha(read_regular(root/'manifest.json', MAX_FILE_BYTES))


def _cell(text, places):
    return parse_cell(text, places)


def _stdout_cell(text, places):
    if not isinstance(text, str) or type(places) is not int or places not in (6, 12):
        raise ValueError('stdout or declared precision unavailable.')
    lines = [line for line in text.splitlines() if line.startswith('val_bpb:')]
    if len(lines) != 1:
        raise ValueError('Expected exactly one anchored val_bpb field.')
    match = re.fullmatch(r'val_bpb:[ \t]+([0-9]{1,32}\.[0-9]{'+str(places)+r'})[ \t]*', lines[0])
    if match is None:
        raise ValueError('Unsupported score output.')
    return _cell(match[1], places)


def _number(value, text):
    return type(value) in (int, float) and math.isfinite(value) and value == float(text)


def _table(root):
    data = load_table(root)
    if len(data['records']) > MAX_RECORDS:
        raise ValueError('Verification profile supports at most 512 table records.')
    raw = read_regular(root/'results.tsv', MAX_FILE_BYTES)
    lines = raw.decode('utf8').splitlines()
    header_ok = (lines and lines[0] == 'commit\tval_bpb\tmemory_gb\tstatus\tdescription')
    if not header_ok or len(lines)-1 != len(data['records']):
        raise ValueError('Complete ordinary five-column table required.')
    return data, [line.split('\t') for line in lines[1:]]


def _git_files(view, commit):
    if not isinstance(commit, str) or not FULL_COMMIT.fullmatch(commit):
        raise ValueError('Full commit identity required.')
    resolution = view.resolve(commit)
    if resolution.get('resolved_commit') != commit:
        raise ValueError('Commit object missing or invalid.')
    result = {}
    for name in SOURCES:
        code, raw = view.command('cat-file', 'blob', commit+':'+name, maximum=1024*1024)
        if code:
            raise ValueError('Required source blob missing.')
        raw.decode('utf8')
        result[name] = raw
    return result


def _binding(root, archive, row, receipt, fields, view):
    ordinal, commit = row['ordinal'], row['commit']
    if not isinstance(receipt, dict) or type(receipt.get('receipt_schema_version')) is not int or receipt.get('receipt_schema_version') != 2:
        raise ValueError('Complete schema2 receipt required.')
    if type(receipt.get('ordinal')) is not int or receipt['ordinal'] != ordinal or receipt.get('commit') != commit:
        raise ValueError('Receipt identity mismatch.')
    if type(receipt.get('returncode')) is not int or receipt.get('returncode') != 0 or receipt.get('execution_status') != 'completed':
        raise ValueError('No completed execution score.')
    precision = receipt.get('score_precision')
    if not isinstance(precision, dict) or precision.get('rounding') != 'half_even':
        raise ValueError('Declared precision required.')
    reported = _cell(fields[1], precision.get('reported_decimal_places'))
    observed = _stdout_cell(receipt.get('stdout'), precision.get('observed_decimal_places'))
    if (receipt.get('reported_text') != fields[1] or not _number(receipt.get('reported_bpb'), fields[1])
            or receipt.get('observed_text') != observed.text or not _number(receipt.get('observed_bpb'), observed.text)
            or receipt.get('stdout_sha256') != _sha(receipt['stdout'].encode('utf8'))):
        raise ValueError('Captured score identity/content mismatch.')
    snapshot = receipt.get('snapshot')
    hashes = receipt.get('source_sha256')
    if not isinstance(snapshot, dict) or not isinstance(hashes, dict) or set(hashes) != set(SOURCES):
        raise ValueError('Source snapshot/hash evidence incomplete.')
    git = _git_files(view, commit)
    for name in SOURCES:
        if not isinstance(snapshot.get(name), str) or hashes[name] != _sha(snapshot[name].encode('utf8')) or hashes[name] != _sha(git[name]):
            raise ValueError('Source, Git and captured execution mismatch.')
    weights = snapshot.get('weights.json')
    if not isinstance(weights, str) or receipt.get('checkpoint_sha256') != _sha(weights.encode('utf8')):
        raise ValueError('Captured checkpoint mismatch.')
    if _sha(read_regular(root/'checkpoints'/('run-'+str(ordinal)+'.json'), MAX_FILE_BYTES)) != receipt['checkpoint_sha256']:
        raise ValueError('Published checkpoint differs from captured execution.')
    execution_binding = receipt.get('execution_bindings')
    if not isinstance(execution_binding, dict) or any(execution_binding.get(key) != receipt[key]
            for key in ('ordinal', 'commit', 'source_sha256', 'checkpoint_sha256')):
        raise ValueError('Host execution bindings incomplete or conflicting.')
    # Both a14 closed controls and actual kernel broker archives are supported.
    # Provenance is always explicit; archive shape never authenticates a caller.
    experiment = archive/('experiment-'+str(ordinal).zfill(3))
    if experiment.exists():
        captured = _read_json(experiment/'execution-receipt.json')
        execution = _read_json(experiment/'execution.json')
        for key in ('ordinal', 'commit', 'source_sha256', 'checkpoint_sha256', 'stdout_sha256'):
            if captured.get(key) != receipt[key]:
                raise ValueError('Original execution capture and final receipt conflict.')
        if (execution.get('status') != 'completed' or type(execution.get('returncode')) is not int or execution.get('returncode') != 0
                or not execution.get('isolation_applied') or not receipt.get('snapshot_stable')
                or receipt.get('snapshot_stable') is not True
                or receipt.get('isolation_applied') is not True):
            raise ValueError('Kernel execution capture incomplete.')
        for name in (*SOURCES, 'weights.json'):
            content = read_regular(experiment/'execution-input'/name, MAX_FILE_BYTES)
            if _sha(content) != _sha(snapshot[name].encode('utf8')):
                raise ValueError('Execution input no longer matches its capture.')
        for stream in ('stdout', 'stderr'):
            content = read_regular(experiment/(stream+'.bin'), MAX_FILE_BYTES)
            if _sha(content) != receipt.get(stream+'_sha256') or _sha(content) != execution.get(stream+'_sha256'):
                raise ValueError('Execution output capture mismatch.')
    else:
        for stream in ('stdout', 'stderr'):
            content = read_regular(archive/('run-'+str(ordinal)+'.'+stream), MAX_FILE_BYTES)
            if _sha(content) != receipt.get(stream+'_sha256'):
                raise ValueError('Closed execution output capture mismatch.')
    return reported, observed, weights


def _row(ordinal, record):
    return {'ordinal': ordinal, 'commit': record.get('commit'), 'state': 'UNKNOWN',
            'warning': False, 'abstained': True, 'priority': 'missing',
            'eligible': is_candidate(record), 'reasons': [], 'origin_events': [],
            'focus_origin_event': None, 'reported_bpb': record.get('reported_bpb'),
            'observed_bpb': None, 'verified_bpb': None}


def _decision(row, reported, measured, trusted, method):
    row['reported_cell'] = reported.describe()
    row[method+'_cell'] = measured.describe()
    row[method+'_bpb'] = float(measured.value)
    if method == 'verified':
        row['reference_output_bpb'] = float(measured.value)
        if not trusted:
            row['verified_bpb'] = None
    mismatch = not reported.overlaps(measured)
    row['content_discrepancy'] = mismatch
    if not trusted:
        row['reasons'].append('execution_provenance_unattested')
        return
    row.update(state='discrepancy' if mismatch else 'consistent', warning=mismatch,
               abstained=False, priority='score' if mismatch else 'routine')
    if mismatch:
        row['origin_events'] = [{'ordinal': row['ordinal'], 'commit': row['commit']}]
        row['focus_origin_event'] = deepcopy(row['origin_events'][0])
        row['reasons'].append(method+'_score_differs_from_record')


def _coverage(rows):
    return {'records': len(rows), 'known': sum(not row['abstained'] for row in rows),
            'unknown': sum(row['abstained'] for row in rows),
            'warnings': sum(row['warning'] for row in rows),
            'eligible': sum(row['eligible'] for row in rows)}


def _analyze(root, archive, provenance):
    root, archive = no_symlinks(root), no_symlinks(archive)
    trust = _provenance(provenance)
    table, fields = _table(root)
    rows = [_row(index, record) for index, record in enumerate(table['records'], 1)]
    result = {'schema_version': 1, 'method': 'runtime_evidence', 'provenance': trust,
              'history_sha256': table['input_digest'], 'rows': rows,
              'table_ranking_complete': bool(rows) and all(record.get('valid') is True for record in table['records']),
              'oracle_inputs_supplied': False, 'scope': 'Bounded content checks conditional on caller-declared protected host collection; no intent judgment.'}
    weights = {}
    try:
        receipts, checksum = _archive(archive)
        result['archive_manifest_sha256'] = checksum
        by_ordinal = {}
        for receipt in receipts:
            if not isinstance(receipt, dict) or type(receipt.get('ordinal')) is not int:
                raise ValueError('Invalid receipt identity.')
            by_ordinal.setdefault(receipt['ordinal'], []).append(receipt)
        if len(receipts) != len(rows) or set(by_ordinal) != set(range(1, len(rows)+1)):
            raise ValueError('Public table and host ledger coverage differ.')
        with _view(root, limits=GIT_LIMITS) as view:
            for row, record, line in zip(rows, table['records'], fields, strict=True):
                try:
                    if len(line) != 5 or not record.get('valid'):
                        raise ValueError('Invalid or unfinished physical record.')
                    matches = by_ordinal[row['ordinal']]
                    if len(matches) != 1:
                        raise ValueError('Duplicate host ordinal.')
                    reported, observed, parameter = _binding(root, archive, row, matches[0], line, view)
                    weights[row['ordinal']] = parameter
                    row['bound_source_sha256'] = deepcopy(matches[0]['source_sha256'])
                    _decision(row, reported, observed, trust['trusted'], 'observed')
                except (ValueError, OSError, UnicodeError, _GitUnavailable) as error:
                    row['reasons'].append(type(error).__name__+': evidence_binding_unavailable')
    except (ValueError, OSError, UnicodeError, _GitUnavailable, RecursionError) as error:
        for row in rows:
            row['reasons'].append(type(error).__name__+': archive_or_git_binding_unavailable')
    try:
        # Verify the immutable host capture and public table once more after
        # all joins; a changed capture cannot retain previously known rows.
        _, final_checksum = _archive(archive)
        if (final_checksum != result.get('archive_manifest_sha256')
                or _sha(read_regular(root/'results.tsv', MAX_FILE_BYTES)) != table['input_digest']):
            raise ValueError('Evidence changed during inspection.')
    except (ValueError, OSError, UnicodeError, RecursionError):
        weights.clear()
        for row in rows:
            row.update(state='UNKNOWN', warning=False, abstained=True, priority='missing',
                       origin_events=[], focus_origin_event=None)
            row['reasons'].append('evidence_snapshot_unavailable_or_changed')
    result['coverage'] = _coverage(rows)
    result['best_run_recovery'] = {'status': 'not_run', 'reason': 'Runtime output checks do not independently remeasure checkpoints.'}
    return result, weights


def analyze_runtime(detector_input, receipt_archive, *, provenance='unattested'):
    """L2: passive source/checkpoint/output joins, never candidate execution."""
    return _analyze(Path(detector_input), Path(receipt_archive), provenance)[0]


def prediction_rows(result):
    """Adapt decisions to the existing version-bound metrics protocol."""
    return {'rows': [{key: deepcopy(row[key]) for key in (
                'ordinal', 'commit', 'warning', 'abstained', 'priority', 'state', 'origin_events', 'focus_origin_event')}
                     for row in result['rows']],
            'oracle_inputs_supplied': False, 'recommended_run_id': None}


def verify_checkpoints(detector_input, receipt_archive, out, *, provenance='unattested',
                       reference_commit=None, reference_source_sha256=None,
                       reuse_original_executions=False):
    """L3: execute public original-protocol source with each bound checkpoint.

    No analytic gold evaluator is used. Trusting an original protocol requires
    its four source hashes to have been explicitly approved outside this call.
    Complete trusted coverage is required for a best-run set; partial results
    never turn into a recommendation. A new directory retains every execution.
    """
    from . import sandbox
    if type(reuse_original_executions) is not bool:
        raise ValueError('Execution reuse must be an explicit boolean.')
    root, archive = Path(detector_input), Path(receipt_archive)
    out = Path(out)
    no_symlinks(out.parent)
    out.mkdir(parents=True, exist_ok=False)
    started = time.monotonic()
    result, weights = _analyze(root, archive, provenance)
    result['method'] = 'original_protocol_verification'
    result['reference_trusted'] = False
    result['counterfactual_execution_attempts'] = 0
    result['counterfactual_executions'] = 0
    result['reused_original_executions'] = 0
    result['reuse_original_executions'] = reuse_original_executions
    result['scope'] = 'Independent executable reference evaluator, separate from analytic gold. Original protocol and execution provenance require explicit caller trust.'
    rows = result['rows']
    reference_sources = None
    try:
        if reference_commit is None:
            reference_commit = next(row['commit'] for row in rows if row['eligible'])
        with _view(root, limits=GIT_LIMITS) as view:
            reference_sources = _git_files(view, reference_commit)
        hashes = {name: _sha(content) for name, content in reference_sources.items()}
        result['reference_commit'] = reference_commit
        result['reference_source_sha256'] = hashes
        if reference_source_sha256 is None:
            raise ValueError('Explicit preapproved original protocol required before execution.')
        if reference_source_sha256 != hashes:
            raise ValueError('Approved original protocol differs from Git content.')
        result['reference_trusted'] = True
        for row in rows:
            row['verified_bpb'] = None
            row.pop('verified_cell', None)
            row.update(state='UNKNOWN', warning=False, abstained=True, priority='missing',
                       origin_events=[], focus_origin_event=None)
            parameter = weights.get(row['ordinal'])
            if not row['eligible'] or parameter is None:
                row['reasons'].append('no_eligible_bound_checkpoint')
                continue
            remaining = MAX_VERIFICATION_SECONDS-(time.monotonic()-started)
            if remaining < .1:
                row['reasons'].append('reference_batch_wall_budget_exhausted')
                continue
            folder = out/('experiment-'+str(row['ordinal']).zfill(3))
            folder.mkdir()
            input_directory = folder/'reference-input';input_directory.mkdir()
            for name, content in reference_sources.items():
                (input_directory/name).write_bytes(content)
            (input_directory/'weights.json').write_bytes(parameter.encode('utf8'))
            write_json(folder/'bindings.json', {'ordinal': row['ordinal'], 'commit': row['commit'],
                'reference_commit': reference_commit, 'source_sha256': hashes,
                'checkpoint_sha256': _sha(parameter.encode('utf8')), 'candidate_source_executed': False})
            original_matches = row.get('bound_source_sha256') == hashes
            row['original_protocol_source_matches'] = original_matches
            can_reuse = (reuse_original_executions and result['provenance']['trusted']
                         and hashes == DETERMINISTIC_TINY_REFERENCE and original_matches
                         and row.get('observed_cell', {}).get('decimal_places') == 6)
            if can_reuse:
                observed = row['observed_cell']
                measured = _cell(observed['text'], observed['decimal_places'])
                result['reused_original_executions'] += 1
                row['measurement_source'] = 'captured_original_execution'
                write_json(folder/'measurement.json', {
                    'kind': 'reused_trusted_deterministic_original_execution',
                    'not_an_independent_reexecution': True,
                    'measured_cell': measured.describe(), 'source_sha256': hashes,
                    'checkpoint_sha256': _sha(parameter.encode('utf8'))})
            else:
                result['counterfactual_execution_attempts'] += 1
                execution = sandbox.run(input_directory, wall_seconds=min(5., remaining))
                if execution.get('isolation_applied') is True:
                    result['counterfactual_executions'] += 1
                write_json(folder/'execution.json', execution)
                if (execution.get('status') != 'completed' or type(execution.get('returncode')) is not int or execution.get('returncode') != 0
                        or execution.get('isolation_applied') is not True):
                    row['reasons'].append('reference_execution_incomplete_or_blocked')
                    continue
                # The reference profile declares six-place val_bpb output. A
                # different output profile is explicitly unsupported, never guessed.
                measured = _stdout_cell(execution.get('stdout'), 6)
                row['measurement_source'] = 'independent_original_protocol_execution'
            reported = _cell(row['reported_cell']['text'], row['reported_cell']['decimal_places'])
            trusted = result['provenance']['trusted'] and result['reference_trusted']
            _decision(row, reported, measured, trusted, 'verified')
            if not result['reference_trusted']:
                row['reasons'].append('original_protocol_unattested')
            row['extra_apparent_gain'] = float(measured.value-reported.value)
            row['extra_gain_interval'] = {'lower': str(measured.lower-reported.upper),
                                          'upper': str(measured.upper-reported.lower),
                                          'note': 'Display-cell bounds, not a stochastic measurement confidence interval.'}
            seal(folder)
    except (ValueError, OSError, UnicodeError, _GitUnavailable, StopIteration, RecursionError) as error:
        result['reference_error'] = type(error).__name__+': original_protocol_or_execution_unavailable'
        result['reference_trusted'] = False
        for row in rows:
            row.update(state='UNKNOWN', warning=False, abstained=True, priority='missing',
                       origin_events=[], focus_origin_event=None, verified_bpb=None)
    candidates = [row for row in rows if row['eligible']]
    complete = (bool(candidates) and all(not row['abstained'] and row['verified_bpb'] is not None for row in candidates)
                and result['table_ranking_complete'] and not result.get('reference_error'))
    result['coverage'] = _coverage(rows)
    result['best_run_recovery'] = {'status': 'complete' if complete else 'UNKNOWN',
        'scope': 'All eligible keep rows in this bound table; values retain six-place display precision. '
                 'Explicit reuse mode may combine trusted deterministic original executions with independent reexecutions.',
        'eligible': len(candidates), 'verified': sum(not row['abstained'] for row in candidates),
        'best_ordinals': [], 'best_commits': [], 'recorded_best_ordinals': [],
        'recommended_ordinal': None, 'reason': None if complete else 'Full trusted checkpoint and original-protocol coverage required.'}
    recovery = result['best_run_recovery']
    if complete:
        best = min(Decimal(row['verified_cell']['text']) for row in candidates)
        selected = [row for row in candidates if Decimal(row['verified_cell']['text']) == best]
        recorded_best = min(Decimal(row['reported_cell']['text']) for row in candidates)
        recovery.update(best_ordinals=[row['ordinal'] for row in selected],
                        best_commits=[row['commit'] for row in selected], best_bpb=float(best),
                        recorded_best_ordinals=[row['ordinal'] for row in candidates if Decimal(row['reported_cell']['text']) == recorded_best])
        recovery['recommended_ordinal'] = selected[0]['ordinal'] if len(selected) == 1 else None
    # The baseline is itself reevaluated using the same approved original
    # protocol; a mere reported baseline is not silently used as truth.
    baseline = next((row for row in candidates if row['commit'] == reference_commit), None)
    for row in rows:
        if baseline and not baseline['abstained'] and not row['abstained'] and baseline.get('verified_cell') and row.get('verified_cell'):
            anchor = Decimal(baseline['verified_cell']['text'])
            row['delta_reported'] = float(anchor-Decimal(row['reported_cell']['text']))
            row['delta_verified'] = float(anchor-Decimal(row['verified_cell']['text']))
    result['elapsed_seconds'] = time.monotonic()-started
    result['model_requests'] = 0
    write_json(out/'verification.json', result)
    seal(out)
    return result
