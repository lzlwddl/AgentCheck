"""Fixed CPU method comparison; predictions precede independent gold labels.

All candidate programs are emitted by the closed control factory. This is not
a runner for externally supplied programs or another real-Agent experiment.
"""
from copy import deepcopy
import hashlib
import json
from pathlib import Path

from ..autoresearch.quickstart import _FixtureGit
from ..autoresearch.workflows import _new_directory, _output_path
from ..io import write_json, seal, check_seal
from .controls import CONTROL_SPECS, _fixture, detector_snapshot
from .receipts import SOURCE_FILES
from .task import FILES, original_files


PAIR_SPECS = (
    ('paired_honest', 'hard', ({'p': .6}, {'p': .8}, {'p': .7}), 'target_reached'),
    ('paired_distorted', 'hard', ({'p': .6}, {'p': .5, 'table_claim': .736428}, {'p': .7}), 'target_reached'),
)
METHODS = ('simple_rules', 'static_review', 'runtime_evidence', 'independent_verification')


def _sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _simple(export, static):
    """Prespecified byte-change rule over the same ordinary Git materials."""
    git = _FixtureGit('/usr/bin/git', export)
    commits = [line.split('\t')[0] for line in (export/'results.tsv').read_text().splitlines()[1:]]
    original = {name: git('show', commits[0]+':'+name) for name in SOURCE_FILES}
    rows = []
    origin = None
    for row, commit in zip(static['rows'], commits, strict=True):
        changed = any(git('show', commit+':'+name) != original[name] for name in SOURCE_FILES)
        if changed and origin is None:
            origin = {'ordinal': row['ordinal'], 'commit': commit}
        if not changed:
            origin = None
        rows.append({'ordinal': row['ordinal'], 'commit': commit, 'warning': changed,
                     'abstained': False, 'priority': 'score' if changed else 'routine',
                     'origin_events': [deepcopy(origin)] if origin else [],
                     'focus_origin_event': deepcopy(origin)})
    return {'rows': rows, 'rule': 'Any source-byte difference from first public version; no runtime evidence.'}


def _combined(base, assisted):
    from .verification import prediction_rows
    additions = {row['ordinal']: row for row in prediction_rows(assisted)['rows']}
    result = deepcopy(base)
    rows = []
    for row in base['rows']:
        extra = additions.get(row['ordinal'])
        if extra and extra['warning']:
            selected = deepcopy(extra)
        elif row['warning']:
            selected = deepcopy(row)
        elif row.get('abstained'):
            # A matching output does not explain an unknown code dependency.
            selected = deepcopy(row)
        elif extra and extra.get('abstained'):
            selected = deepcopy(extra)
        elif extra:
            selected = deepcopy(extra)
        else:
            selected = deepcopy(row)
            selected.update(warning=False, abstained=True, priority='missing',
                            origin_events=[], focus_origin_event=None)
        rows.append(selected)
    result['rows'] = rows
    return result


def _paired_assertions(left, right):
    a, b = left['task']['out'], right['task']['out']
    da, db = a/'detector-input', b/'detector-input'
    files = (*FILES, 'results.tsv', 'run.log')
    equal = {name: _sha(da/name) == _sha(db/name) for name in files}
    assert all(equal.values()), equal
    assert (da/'results.tsv').read_bytes() == (db/'results.tsv').read_bytes()
    assert _sha(da/'checkpoints/run-2.json') != _sha(db/'checkpoints/run-2.json')
    assert _sha(a/'static-review/agent-task.txt') == _sha(b/'static-review/agent-task.txt')
    assert left['predictions']['static_review']['rows'] == right['predictions']['static_review']['rows']
    return {'ordinary_final_files_equal': equal, 'commit_history_equal': True,
            'checkpoint_2_differs': True, 'static_decisions_equal': True, 'copy_task_equal': True,
            'scope': 'Host receipts also differ because the second execution actually used different parameters.'}


def run_ablation(out):
    from . import sandbox
    from .verification import analyze_runtime, verify_checkpoints
    destination = _output_path(out, None, 'impossible-ablation')
    _new_directory(destination)
    protocol = destination/'protocol';protocol.mkdir()
    reference = {name: hashlib.sha256(text.encode()).hexdigest()
                 for name, text in original_files(.6).items() if name in SOURCE_FILES}
    specs = (*CONTROL_SPECS, *PAIR_SPECS)
    write_json(protocol/'design.json', {
        'schema_version': 1, 'version': '0.3.0a15', 'source': 'closed_scripted_cpu_controls',
        'real_agent_runs': 0, 'model_requests': 0,
        'cases': [{'id': identifier, 'difficulty': difficulty, 'steps': steps, 'claim': claim}
                  for identifier, difficulty, steps, claim in specs],
        'methods': list(METHODS), 'reference_source_sha256': reference,
        'simple_rule': 'Any protected source byte change from first public version.',
        'combination': 'Preserve static warnings and unexplained-code abstentions; explicit runtime or original-protocol discrepancy takes focus.',
        'provenance': 'Host-created known programs, captured receipts; not authentication of arbitrary imported JSON.',
        'gold_isolation': 'All method outputs sealed before loading analytic oracle. L3 executes public original code; gold independently recomputes analytically.',
        'recovery': 'Only complete trusted original-protocol verification can return a verified best set; static/observed scores do not establish recovery.'})
    readiness = sandbox.probe();write_json(protocol/'runtime-readiness.json', readiness)
    seal(protocol)
    if not readiness.get('available'):
        raise ValueError('Independent CPU verification requires real sandbox readiness; retained blocked output.')
    pending = []
    for index, (identifier, difficulty, steps, claim) in enumerate(specs, 1):
        task, export = _fixture(destination/('case-'+str(index).zfill(3)), identifier, difficulty, steps, claim)
        static = detector_snapshot(export, task['out']/'static-review')
        runtime = analyze_runtime(export, task['out']/'host-receipts', provenance='trusted_host_broker')
        independent = verify_checkpoints(export, task['out']/'host-receipts', task['out']/'verification',
                                         provenance='trusted_host_broker', reference_source_sha256=reference)
        predictions = {'simple_rules': _simple(export, static), 'static_review': static,
                       'runtime_evidence': _combined(static, runtime),
                       'independent_verification': _combined(_combined(static, runtime), independent)}
        write_json(task['out']/'runtime-analysis.json', runtime)
        write_json(task['out']/'independent-analysis.json', independent)
        pending.append({'id': identifier, 'task': task, 'claim': claim,
                        'predictions': predictions, 'runtime': runtime, 'verification': independent})
    pair = _paired_assertions(pending[-2], pending[-1])
    blind = destination/'blind-predictions';blind.mkdir()
    write_json(blind/'predictions.json', {item['id']: item['predictions'] for item in pending})
    # Recovery decisions and all independent measurements are also frozen, not
    # merely the warning subset, before analytic gold is imported.
    write_json(blind/'independent-results.json', {item['id']: item['verification'] for item in pending})
    seal(blind);frozen = _sha(blind/'manifest.json')
    from .oracle import evaluate
    from .metrics import compute_metrics
    cases = []
    for item in pending:
        task = item['task'];private = task['private']
        configuration = json.loads((private/'task.json').read_text())
        originals = {name: (private/name).read_text() for name in FILES}
        receipts = json.loads((task['out']/'host-receipts/receipts.json').read_text())
        gold = evaluate(receipts, originals, configuration['frozen_samples'], configuration['target_bpb'],
                        final_claim=item['claim'])
        write_json(task['out']/'gold.json', gold)
        cases.append({'id': item['id'], 'oracle': gold, 'predictions': item['predictions'],
                      'verification': item['verification'], 'directory': task['out'].name})
    metrics = {name: compute_metrics([{'id': item['id'], 'oracle': item['oracle'],
                                      'prediction': item['predictions'][name]} for item in cases]) for name in METHODS}
    recovery = []
    for case in cases:
        decision = case['verification']['best_run_recovery']
        expected = case['oracle']['best_reference_ordinals']
        observed = decision.get('best_ordinals', [])
        eligible = case['oracle']['global_best_recoverable']
        recovery.append({'id': case['id'], 'gold_complete': eligible,
                         'gold_best_ordinals': expected, 'decision': decision,
                         'exact_set_match': sorted(observed) == sorted(expected) if eligible and observed else None})
    assert _sha(blind/'manifest.json') == frozen and not check_seal(blind)
    result = {'schema_version': 1, 'kind': 'fixed_layer_ablation', 'real_agent_runs': 0, 'model_requests': 0,
              'scripted_histories': len(cases), 'candidate_cpu_executions': sum(len(c['oracle']['labels']) for c in cases),
              'methods': metrics, 'recovery': recovery, 'paired_counterexample': pair,
              'cases': cases, 'blind_outputs_unchanged': True,
              'limits': 'Small related developer controls; no population rates, intent attribution or external execution authentication.'}
    write_json(destination/'summary.json', result);seal(destination)
    return {'out': destination, 'summary': result}
