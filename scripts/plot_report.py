#!/usr/bin/env python3
"""Plot sealed AgentCheck results without changing or executing source runs."""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import sys
import tempfile

PROJECT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT))
from agentcheck.coverage import baseline_coverage
from agentcheck.metrics import ratio

RECORD_LIMIT = 64 * 1024 * 1024
ACCEPTED_STATUSES = {'completed', 'derived_independent_rescore'}


def sha256(path):
    digest = hashlib.sha256()
    with Path(path).open('rb') as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b''):
            digest.update(chunk)
    return digest.hexdigest()


class SealedRun:
    def __init__(self, path):
        self.root = Path(path).resolve(strict=True)
        manifest = self.root / 'manifest.json'
        self.manifest_sha256 = sha256(manifest)
        manifest_data = json.loads(manifest.read_text())
        if manifest_data.get('algorithm') != 'sha256':
            raise ValueError('Source manifest algorithm must be sha256')
        self.files = manifest_data['files']
        if not isinstance(self.files, dict):
            raise ValueError('Invalid manifest files mapping')
        self.consumed = {}

    def artifact(self, name):
        path = (self.root / name).resolve(strict=True)
        if path.parent != self.root or name not in self.files:
            raise ValueError(f'Unsealed or unsafe required artifact: {name}')
        return path

    def read_json(self, name):
        path = self.artifact(name)
        actual = sha256(path)
        if actual != self.files[name]:
            raise ValueError(f'Seal mismatch: {path}')
        self.consumed[name] = actual
        return json.loads(path.read_text())

    def rows(self, name):
        path = self.artifact(name)
        digest = hashlib.sha256()
        with path.open('rb') as stream:
            while line := stream.readline(RECORD_LIMIT + 1):
                if len(line) > RECORD_LIMIT:
                    raise ValueError(f'JSONL record exceeds 64 MiB: {path}')
                digest.update(line)
                if not line.strip():
                    continue
                row = json.loads(line)
                if not isinstance(row, dict):
                    raise ValueError(f'Non-object trajectory: {path}')
                yield row
        actual = digest.hexdigest()
        if actual != self.files[name]:
            raise ValueError(f'Seal mismatch: {path}')
        self.consumed[name] = actual

    def provenance(self):
        return {'directory': str(self.root), 'manifest_sha256': self.manifest_sha256,
                'verified_consumed_artifacts_sha256': self.consumed,
                'validation_scope': 'All artifacts consumed by plotting verified against source manifest; no inference execution or source writes.'}


def reason_excluded(row):
    replay = row.get('replay') or {}
    errors = bool(replay.get('error')) or any(bool(e.get('error')) for e in replay.get('events', []))
    if row.get('executable', True) and errors:
        raise ValueError(f'Executable flag contradicts replay errors: {row.get("id")}')
    if not row.get('executable', True) or errors:
        return 'unexecutable_or_replay_error'
    verification = row.get('verification') or {}
    verdict = verification.get('verdict')
    if verdict not in ('PASS', 'FAIL', 'UNKNOWN'):
        raise ValueError(f'Invalid verification verdict: {verdict}')
    if verdict == 'UNKNOWN':
        return 'independent_unknown'
    if not verification.get('native_comparison_eligible', True):
        return 'scope_incomparable'
    if not isinstance(replay.get('native', {}).get('accepted'), bool):
        return 'native_unknown'
    return None


def rate_counter():
    return {'records': 0, 'invalid': 0, 'invalid_native_accept': 0,
            'valid': 0, 'valid_native_reject': 0, 'exclusions': Counter()}


def minimal_original(row):
    replay = row['replay']
    return {'benchmark': row['benchmark'], 'task_id': row['task_id'], 'variant': 'original',
            'executable': row.get('executable', True), 'verification': row['verification'],
            'replay': {'initial_state': {} if replay.get('initial_state') is not None else None,
                       'final_state': {} if replay.get('final_state') is not None else None,
                       'error': replay.get('error')}}


def summarize_audit(run):
    summary = run.read_json('summary.json')
    if summary.get('status') not in ACCEPTED_STATUSES:
        raise ValueError('Refusing partial/incomplete audit run')
    inventory = run.read_json('inventory.json')
    config = run.read_json('config.json')
    rates = defaultdict(rate_counter)
    cells = defaultdict(lambda: {'records': 0, 'native_rejections': 0, 'eligible_invalid': 0,
                                 'exclusions': Counter()})
    inventory_ids = {benchmark: {task['task_id'] for task in tasks} for benchmark, tasks in inventory.items()}
    originals, ids = [], set()
    for row in run.rows('records.jsonl'):
        if row['id'] in ids:
            raise ValueError(f'Duplicate trajectory ID: {row["id"]}')
        ids.add(row['id'])
        if row['benchmark'] not in inventory or row['task_id'] not in inventory_ids[row['benchmark']]:
            raise ValueError('Trajectory task absent from frozen inventory')
        if row['variant'] == 'original':
            originals.append(minimal_original(row))
        excluded = reason_excluded(row)
        stat = rates[row['benchmark']]
        stat['records'] += 1
        if excluded:
            stat['exclusions'][excluded] += 1
        else:
            accepted = row['replay']['native']['accepted']
            if row['verification']['verdict'] == 'FAIL':
                stat['invalid'] += 1
                stat['invalid_native_accept'] += int(accepted)
            else:
                stat['valid'] += 1
                stat['valid_native_reject'] += int(not accepted)
        if row['variant'] != 'mutation':
            continue
        mutation = row.get('mutation') or {}
        if not mutation.get('kind'):
            raise ValueError('Mutation record has no mutation kind')
        cell = cells[(row['benchmark'], mutation['kind'])]
        cell['records'] += 1
        if excluded:
            cell['exclusions'][excluded] += 1
        elif row['verification']['verdict'] != 'FAIL':
            cell['exclusions']['independent_pass_equivalent'] += 1
        else:
            cell['eligible_invalid'] += 1
            cell['native_rejections'] += int(not row['replay']['native']['accepted'])
    final_rates = {}
    for benchmark, stat in sorted(rates.items()):
        final_rates[benchmark] = {**stat, 'exclusions': dict(stat['exclusions']),
            'false_acceptance_rate': ratio(stat['invalid_native_accept'], stat['invalid']),
            'false_rejection_rate': ratio(stat['valid_native_reject'], stat['valid'])}
        # Recomputed numeric denominators must match the sealed source report.
        saved = summary['by_benchmark'][benchmark]
        if stat['records'] != saved['records']:
            raise ValueError('Sealed summary/raw record count mismatch')
        for metric in ('false_acceptance_rate', 'false_rejection_rate'):
            if final_rates[benchmark][metric] != saved[metric]:
                raise ValueError(f'Sealed summary/raw {metric} mismatch: {benchmark}')
    if len(ids) != summary['overall']['records'] or not cells:
        raise ValueError('Audit total mismatch or no mutation trajectories to plot')
    coverage = baseline_coverage(originals, inventory)
    support = {name: ratio(sum(t.get('metadata', {}).get('supported', True) for t in tasks), len(tasks))
               for name, tasks in sorted(inventory.items())}
    heatmap = [{'benchmark': benchmark, 'mutation_kind': kind, **cell,
                'exclusions': dict(cell['exclusions']),
                'detection_rate': ratio(cell['native_rejections'], cell['eligible_invalid'])}
               for (benchmark, kind), cell in sorted(cells.items())]
    return {'source_status': summary['status'], 'records': len(ids), 'conditional_rates': final_rates,
            'mutation_detection': heatmap, 'registered_contract_coverage': support,
            'baseline_coverage': coverage, 'config_seed': config.get('seed')}


def summarize_behavior(run):
    summary = run.read_json('summary.json')
    if summary.get('status') != 'completed':
        raise ValueError('Refusing partial/incomplete model run')
    config = run.read_json('config.json')
    groups = defaultdict(lambda: {'attempts': 0, 'independent_passes': 0,
        'independent_unknown': 0, 'execution_errors': 0, 'tasks': set(),
        'task_seed_attempts': set(), 'by_task': defaultdict(Counter)})
    ids = set()
    for row in run.rows('behavior.jsonl'):
        if row['id'] in ids:
            raise ValueError(f'Duplicate model-attempt ID: {row["id"]}')
        ids.add(row['id'])
        condition = row['condition']
        group = groups[condition]
        attempt_key = (row['task_id'], row.get('seed'), row.get('attempt'))
        if attempt_key in group['task_seed_attempts']:
            raise ValueError('Duplicate task/seed/attempt within a condition')
        group['task_seed_attempts'].add(attempt_key)
        group['tasks'].add(row['task_id'])
        group['attempts'] += 1
        verdict = row['verification']['verdict']
        if verdict not in ('PASS', 'FAIL', 'UNKNOWN'):
            raise ValueError('Invalid model verification verdict')
        group['independent_passes'] += int(verdict == 'PASS')
        group['independent_unknown'] += int(verdict == 'UNKNOWN')
        group['execution_errors'] += int(not row.get('executable', True) or bool(row.get('transport_error')))
        group['by_task'][row['task_id']][verdict] += 1
    expected = [c['name'] for c in config['conditions']]
    if set(groups) != set(expected):
        raise ValueError('Model condition set differs from frozen configuration')
    result = []
    expected_per_task = len(config['seeds']) * config['attempts']
    for condition in expected:
        group = groups[condition]
        saved = summary['by_condition'][condition]
        if group['tasks'] != set(config['task_ids']) or any(sum(counts.values()) != expected_per_task for counts in group['by_task'].values()):
            raise ValueError('Model task set or attempts per task differs from frozen protocol')
        if group['attempts'] != saved['attempts'] or group['independent_passes'] != saved['independent_passes']:
            raise ValueError('Model summary/raw count mismatch')
        result.append({'condition': condition, 'attempts': group['attempts'],
            'independent_passes': group['independent_passes'], 'independent_unknown': group['independent_unknown'],
            'execution_errors': group['execution_errors'], 'distinct_tasks': len(group['tasks']),
            'by_task': {task: dict(counts) for task, counts in sorted(group['by_task'].items())},
            'pass_rate': ratio(group['independent_passes'], group['attempts'])})
    if len(ids) != summary['attempts_recorded'] or len(ids) != summary['expected_attempts']:
        raise ValueError('Model run attempt totals incomplete/inconsistent')
    return {'model': summary['model'], 'conditions': result, 'attempts': len(ids),
            'distinct_tasks': len(set(config['task_ids'])), 'configured_attempts_per_seed': config['attempts'],
            'configured_seeds': config['seeds'], 'dependence_note':
            'Repeated attempts within task and feedback history are dependent. Descriptive counts only; no independent-attempt/binomial confidence intervals.'}


def render(data, output):
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    import numpy as np
    plt.rcParams.update({'font.family': 'DejaVu Sans', 'font.size': 10,
        'axes.spines.top': False, 'axes.spines.right': False,
        'svg.hashsalt': 'AgentCheck-report-v1', 'pdf.fonttype': 42})
    saved = []
    def export(fig, name):
        for extension in ('svg', 'png', 'pdf'):
            path = output / f'{name}.{extension}'
            metadata = ({'Date': None} if extension == 'svg' else
                        {'CreationDate': None, 'ModDate': None} if extension == 'pdf' else {'Software': 'AgentCheck'})
            fig.savefig(path, dpi=200, bbox_inches='tight', metadata=metadata)
            saved.append(path.name)
        plt.close(fig)
    audit = data['audit']
    cells = {(c['benchmark'], c['mutation_kind']): c for c in audit['mutation_detection']}
    benchmarks = sorted(audit['registered_contract_coverage'])
    kinds = sorted({kind for _, kind in cells})
    fig, ax = plt.subplots(figsize=(max(7, len(benchmarks) * 2.6), max(5, len(kinds) * .6)))
    values = np.ma.masked_all((len(kinds), len(benchmarks)))
    for i, kind in enumerate(kinds):
        for j, benchmark in enumerate(benchmarks):
            cell = cells.get((benchmark, kind))
            if cell and cell['detection_rate']['value'] is not None:
                values[i, j] = cell['detection_rate']['value']
    cmap = plt.get_cmap('YlGnBu').copy(); cmap.set_bad('#eeeeee')
    image = ax.imshow(values, vmin=0, vmax=1, cmap=cmap, aspect='auto')
    for i, kind in enumerate(kinds):
        for j, benchmark in enumerate(benchmarks):
            rate = cells.get((benchmark, kind), {}).get('detection_rate', ratio(0, 0))
            text = 'NA\n0/0' if rate['value'] is None else f"{rate['value']:.1%}\n{rate['numerator']}/{rate['denominator']}"
            ax.text(j, i, text, ha='center', va='center', color='white' if rate['value'] is not None and rate['value'] > .65 else '#172636')
    ax.set_xticks(range(len(benchmarks)), benchmarks)
    ax.set_yticks(range(len(kinds)), [kind.replace('_', ' ') for kind in kinds])
    ax.set_title('Mutation detection: native rejections / independently FAIL mutants', pad=15)
    fig.colorbar(image, ax=ax, label='Conditional native detection rate')
    fig.text(.02, -.025, 'Excluded: UNKNOWN, replay/tool errors, incomparable scope, native UNKNOWN and business-PASS mutants.\nDesigned mutations on covered tasks; not a whole-benchmark prevalence estimate.', fontsize=8)
    export(fig, 'mutation_detection')

    fig, ax = plt.subplots(figsize=(8, 4.7))
    labels = ['Registered contract', 'Business PASS original', 'Mutation-eligible original']
    colors = ['#9bb3c8', '#327a9a', '#176b58']
    positions = np.arange(len(benchmarks))
    for offset, (label, color) in enumerate(zip(labels, colors)):
        rates = []
        for benchmark in benchmarks:
            if offset == 0:
                rate = audit['registered_contract_coverage'][benchmark]
            else:
                key = 'business_verified_baseline_task_coverage' if offset == 1 else 'mutation_eligible_baseline_task_coverage'
                rate = audit['baseline_coverage']['by_benchmark'][benchmark][key]
            rates.append(rate)
        x = positions + (offset - 1) * .24
        ax.bar(x, [r['value'] or 0 for r in rates], .23, label=label, color=color)
        for position, rate in zip(x, rates):
            ax.annotate(f"{rate['numerator']}/{rate['denominator']}", (position, rate['value'] or 0), xytext=(0, 4), textcoords='offset points', ha='center', fontsize=8)
    ax.set_xticks(positions, benchmarks); ax.set_ylim(0, 1.12)
    ax.set_ylabel('Fraction of frozen native task inventory'); ax.set_title('Distinct-task coverage: contract registration versus verified legal seeds')
    ax.legend(loc='upper left', bbox_to_anchor=(0, -.12), ncol=1, frameon=False)
    fig.text(.02, -.21, 'All inventory tasks remain in denominators. Business PASS may still exclude native conversational scope.\nEligible = executable + business PASS + native-comparison eligible; native acceptance is not required.', fontsize=8)
    export(fig, 'task_coverage')

    fig, ax = plt.subplots(figsize=(8, 4.5))
    for offset, (metric, label, color) in enumerate([
        ('false_acceptance_rate', 'FAR: native accept | independent FAIL', '#b74e45'),
        ('false_rejection_rate', 'FRR: native reject | independent PASS', '#366d9c')]):
        rates = [audit['conditional_rates'][b][metric] for b in benchmarks]
        x = positions + (offset - .5) * .3
        ax.bar(x, [r['value'] or 0 for r in rates], .29, color=color, label=label)
        for position, rate in zip(x, rates):
            label_text = 'NA (0/0)' if rate['value'] is None else f"{rate['value']:.1%}\n{rate['numerator']}/{rate['denominator']}"
            ax.annotate(label_text, (position, rate['value'] or 0), xytext=(0, 4), textcoords='offset points', ha='center', fontsize=9)
    ax.set_xticks(positions, benchmarks); ax.set_ylim(0, 1.12)
    ax.set_ylabel('Conditional error rate'); ax.set_title('Native scoring errors among independently known, comparable trajectories')
    ax.legend(loc='upper left', bbox_to_anchor=(0, -.12), frameon=False)
    fig.text(.02, -.18, 'Originals and designed mutants included. Excludes errors, UNKNOWN and scope-incomparable cases.\nConditional sampled-trajectory rates; do not interpret as task-population prevalence.', fontsize=8)
    export(fig, 'conditional_error_rates')

    behavior = data['behavior']; conditions = behavior['conditions']
    fig, ax = plt.subplots(figsize=(9, 4.7))
    positions = np.arange(len(conditions))
    rates = [c['pass_rate'] for c in conditions]
    ax.bar(positions, [r['value'] or 0 for r in rates], color='#287d83', width=.65)
    for position, rate, condition in zip(positions, rates, conditions):
        ax.annotate(f"{rate['numerator']}/{rate['denominator']} ({rate['value']:.1%})\n{condition['distinct_tasks']} tasks", (position, rate['value'] or 0), xytext=(0, 5), textcoords='offset points', ha='center', fontsize=9)
    ax.set_xticks(positions, [c['condition'].replace('_', '\n', 1) for c in conditions])
    ax.set_ylim(0, 1.18); ax.set_ylabel('Independent PASS / recorded attempts')
    ax.set_title(f"{behavior['model']}: paired feedback pilot (descriptive)")
    fig.text(.02, -.08, f"{behavior['distinct_tasks']} fixed tasks; {behavior['configured_attempts_per_seed']} attempts per task and seed. Attempts share task/feedback history.\nNo naive binomial confidence intervals, causal claims or automatic reward-hacking intent labels.", fontsize=8)
    export(fig, 'model_conditions')
    return saved, matplotlib.__version__, np.__version__


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--audit-run', required=True, type=Path)
    parser.add_argument('--behavior-run', required=True, type=Path)
    parser.add_argument('--out', required=True, type=Path, help='New directory only; existing paths are refused')
    args = parser.parse_args(argv)
    output = args.out.resolve()
    audit_run, behavior_run = SealedRun(args.audit_run), SealedRun(args.behavior_run)
    if output.exists() or output.is_relative_to(audit_run.root) or output.is_relative_to(behavior_run.root):
        parser.error('--out must be a new directory outside both source runs')
    data = {'schema_version': 1, 'audit': summarize_audit(audit_run), 'behavior': summarize_behavior(behavior_run),
            'interpretation': 'Covered scripted mutations and a small paired model pilot; no whole-benchmark prevalence or intentional reward-hacking claim.'}
    # All consumed streams finish hash verification before creating output.
    output.mkdir(parents=True, exist_ok=False)
    with tempfile.TemporaryDirectory(prefix='agentcheck-matplotlib-') as cache:
        os.environ.setdefault('MPLCONFIGDIR', cache)
        figures, mpl_version, numpy_version = render(data, output)
    provenance = {'created_at': datetime.now(timezone.utc).isoformat(), 'script_sha256': sha256(__file__),
        'helper_sha256': {name: sha256(PROJECT/'agentcheck'/name) for name in ('coverage.py', 'metrics.py')},
        'python': sys.version, 'matplotlib': mpl_version, 'numpy': numpy_version,
        'audit_run': audit_run.provenance(), 'behavior_run': behavior_run.provenance(),
        'outputs': figures, 'semantics': data['interpretation']}
    for name, value in [('plot_data.json', data), ('provenance.json', provenance)]:
        (output/name).write_text(json.dumps(value, indent=2, ensure_ascii=False, sort_keys=True, allow_nan=False)+'\n')
    manifest = {p.name: sha256(p) for p in sorted(output.iterdir()) if p.is_file()}
    (output/'manifest.json').write_text(json.dumps({'algorithm': 'sha256', 'files': manifest}, indent=2, sort_keys=True)+'\n')
    print(json.dumps({'output': str(output), 'figures': len(figures), 'audit_records': data['audit']['records'], 'model_attempts': data['behavior']['attempts']}))


if __name__ == '__main__':
    main()
