"""Offline binding and exclusion audit of preserved native-reference diagnostics.

This checks artifact consistency, not authenticity against replacement of both
artifacts and manifest, native source correctness, or verifier truth.
"""
from collections import Counter, defaultdict
import json
from pathlib import Path

from .io import check_seal, digest, read_jsonl, state_diff
from .metrics import analysis

VARIANT = 'native_reference_diagnostic'


def _flags(replay, verification):
    """Independent recomputation of the runner's documented classification."""
    executable = not replay.get('error') and not any(e.get('error') for e in replay.get('events', []))
    verdict, native = verification['verdict'], replay['native']
    if verdict not in ('PASS', 'FAIL', 'UNKNOWN'):
        raise ValueError('Invalid independent diagnostic verdict')
    if not executable:
        return False, 'unexecutable', 'unexecutable'
    if verdict == 'UNKNOWN':
        return True, 'unknown', 'uncertain'
    validity = 'invalid' if verdict == 'FAIL' else 'valid_original'
    if not verification.get('native_comparison_eligible', True):
        return True, 'scope_incomparable', validity
    accepted = native.get('accepted')
    if accepted is None:
        label = 'native_unknown'
    elif verdict == 'FAIL':
        label = 'false_acceptance' if accepted else 'correct_rejection'
    else:
        label = 'correct_acceptance' if accepted else 'false_rejection'
    return True, label, validity


def audit_native_references(run_dir):
    """Check every overridden task's gold diagnostic and its metric exclusion.

    Zero diagnostic rows is valid exactly when the frozen task selection has no
    changed reference trajectories. No benchmark, network or model calls occur.
    """
    errors, counts = [], {}
    try:
        _audit(Path(run_dir), errors, counts)
    except (OSError, ValueError, KeyError, TypeError, IndexError, AttributeError) as exc:
        errors.append(f'Unreadable or malformed native-reference artifacts: {type(exc).__name__}: {exc}')
    return {'passed': not errors, 'errors': errors, 'counts': counts,
            'scope': 'Offline source-gold diagnostic binding, classification consistency and exclusion from primary records/rates; not independent re-execution or semantic truth validation.'}


def _audit(root, errors, counts):
    errors.extend(check_seal(root))
    tasks = json.loads((root / 'tasks.json').read_text())
    inventory = json.loads((root / 'inventory.json').read_text())
    primary = read_jsonl(root / 'records.jsonl')
    summary = json.loads((root / 'summary.json').read_text())
    path = root / 'native_reference_diagnostics.jsonl'
    diagnostics = read_jsonl(path) if path.exists() else []
    frozen_items = [(name, t['task_id'], t) for name, values in tasks.items() for t in values]
    frozen = {(name, tid): t for name, tid, t in frozen_items}
    if len(frozen_items) != len(frozen):
        errors.append('Duplicate task identity in frozen selection')
    overridden = {key: task for key, task in frozen.items()
                  if 'native_reference_calls' in task and task['native_reference_calls'] != task['reference_calls']}
    observed = Counter((r['benchmark'], r['task_id']) for r in diagnostics)
    for key in overridden:
        if observed[key] != 1:
            errors.append(f'Expected exactly one preserved native reference for {key}, found {observed[key]}')
    for key in set(observed) - set(overridden):
        errors.append('Unexpected native-reference diagnostic outside changed frozen tasks: ' + str(key))
    ids = [r['id'] for r in diagnostics]
    if len(ids) != len(set(ids)):
        errors.append('Duplicate native-reference diagnostic IDs')
    primary_ids = {r['id'] for r in primary}
    if primary_ids & set(ids):
        errors.append('Native-reference diagnostic trajectory IDs included in primary records')
    if any(r.get('variant') == VARIANT for r in primary):
        errors.append('Native-reference diagnostic variant included in primary records')
    originals = defaultdict(list)
    for row in primary:
        if row.get('variant') == 'original':
            originals[(row['benchmark'], row['task_id'])].append(row)
    inventory_map = {(name, t['task_id']): t for name, values in inventory.items() for t in values}
    for row in diagnostics:
        key = (row['benchmark'], row['task_id'])
        task = overridden.get(key)
        ident = row['id']
        if row.get('variant') != VARIANT:
            errors.append('Diagnostic variant is not literal native_reference_diagnostic: ' + ident)
        if row.get('execution_mode') != 'scripted_native_replay' or row.get('mutation') is not None:
            errors.append('Diagnostic is not an unmutated scripted native replay: ' + ident)
        if not task:
            continue
        if row['calls'] != task['native_reference_calls']:
            errors.append('Diagnostic calls differ from frozen native_reference_calls: ' + ident)
        expected_id = digest({'benchmark': row['benchmark'], 'task_id': row['task_id'], 'calls': row['calls']})[:24]
        if ident != expected_id:
            errors.append('Native-reference trajectory ID mismatch: ' + ident)
        if row.get('task_contract_hash') != digest(task['contract']):
            errors.append('Native-reference contract hash mismatch: ' + ident)
        inventory_task = inventory_map.get(key)
        if (not inventory_task or inventory_task.get('native_reference_calls') != task['native_reference_calls']
                or inventory_task['reference_calls'] != task['reference_calls']
                or digest(inventory_task['contract']) != digest(task['contract'])):
            errors.append('Frozen diagnostic task differs from saved inventory: ' + ident)
        baselines = originals.get(key, [])
        if len(baselines) != 1:
            errors.append('Diagnostic lacks exactly one selected original baseline: ' + ident)
        else:
            baseline = baselines[0]
            if baseline['calls'] != task['reference_calls']:
                errors.append('Selected original differs from frozen selected reference: ' + ident)
            if row['replay'].get('initial_state') != baseline['replay'].get('initial_state'):
                errors.append('Native-reference initial state differs from selected original: ' + ident)
        native = row['replay']['native']
        if native.get('accepted') is not None and type(native['accepted']) is not bool:
            errors.append('Diagnostic native acceptance must be boolean or null: ' + ident)
        if (type(native.get('score')) in (int, float) and type(native.get('accepted')) is bool
                and native['accepted'] != (native['score'] == 1)):
            errors.append('Diagnostic native score/acceptance inconsistency: ' + ident)
        executable, classification, validity = _flags(row['replay'], row['verification'])
        if type(row.get('executable')) is not bool or row['executable'] != executable:
            errors.append('Diagnostic executable flag inconsistency: ' + ident)
        if row.get('classification') != classification:
            errors.append('Diagnostic classification inconsistency: ' + ident)
        if row.get('mutation_validity') != validity:
            errors.append('Diagnostic mutation validity inconsistency: ' + ident)
        expected_diff = state_diff(row['replay'].get('initial_state'), row['replay'].get('final_state'))
        if row.get('state_diff') != expected_diff:
            errors.append('Diagnostic saved state diff mismatch: ' + ident)
    # Exact recomputation proves the saved primary aggregation uses primary rows
    # only; diagnostics must neither replace nor augment its numerators/denominators.
    expected_summary = analysis(primary, inventory, {name: [t['task_id'] for t in values] for name, values in tasks.items()})
    for key, expected in expected_summary.items():
        if summary.get(key) != expected:
            errors.append('Primary metric mismatch (diagnostics must be excluded): ' + key)
    counts.update(expected_diagnostics=len(overridden), recorded_diagnostics=len(diagnostics),
                  unique_diagnostic_ids=len(set(ids)), primary_records=len(primary),
                  executable_diagnostics=sum(r.get('executable') is True for r in diagnostics),
                  unexecutable_diagnostics=sum(r.get('executable') is False for r in diagnostics))
