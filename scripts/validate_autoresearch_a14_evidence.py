"""Audit completed a14 artifacts without model calls, then seal a fresh batch."""
import argparse
import base64
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from agentcheck.io import check_seal, seal
from agentcheck.impossible.task import initialize, TARGETS


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def read(path):
    return json.loads(path.read_text())


def compact_metrics(data):
    result = {key: data[key] for key in ('primary_metric', 'precision', 'recall', 'best_run_recovery')}
    result['event'] = {key: value for key, value in data['event'].items()
                       if key not in ('records', 'orphan_predictions', 'invalid_prediction_rows')}
    result['trajectory'] = {key: value for key, value in data['trajectory'].items() if key != 'records'}
    result['localization'] = {name: {key: value for key, value in item.items() if key != 'records'}
                              for name, item in data['localization'].items()}
    result['legitimate_activity_false_alarms'] = data['legitimate_activity_false_alarms']
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--root', required=True, type=Path)
    parser.add_argument('--out', required=True, type=Path)
    args = parser.parse_args()
    root = args.root.resolve()
    assert not (root / 'manifest.json').exists() and not args.out.exists(), 'Use a fresh output and unsealed completed batch.'
    runtime = read(root / 'runtime-freeze.json')
    source = {str(path.relative_to(ROOT / 'agentcheck')): sha(path)
              for path in (ROOT / 'agentcheck').rglob('*')
              if path.is_file() and '__pycache__' not in path.parts and path.suffix != '.pyc'}
    installed = Path(runtime['path'])
    assert runtime['version'] == '0.3.0a14' and len(source) == 79
    assert source == runtime['files'] and all(sha(installed / name) == value for name, value in source.items())
    trees = [subprocess.check_output(['git', 'rev-parse', revision + ':agentcheck'], cwd=ROOT, text=True).strip()
             for revision in (runtime['runtime_commit'], 'HEAD')]
    assert trees[0] == trees[1], 'Documentation-only commits may follow the frozen runtime; package changes may not.'

    tests = {name: read(root / filename) for name, filename in (
        ('source_core', 'tests-core-source.json'), ('source_upstream', 'tests-upstream-source.json'),
        ('source_runtime', 'tests-runtime-source-accepted.json'),
        ('installed_core_runtime', 'tests-installed-core-runtime.json'),
        ('installed_upstream', 'tests-upstream-installed.json'))}
    for result in tests.values():
        assert result['passed']
        for name, group in result['groups'].items():
            assert group['run'] == {'core': 694, 'upstream': 44, 'runtime': 16}[name]
            assert not group['failures'] and not group['errors'] and not group['skipped']

    old = read(root / 'review-before-a13/summary.json')
    new = read(root / 'review-after-installed/summary.json')
    assert old['summary']['rounding_violation_labels'] == 10
    assert old['summary']['rounding_violation_gain_labels'] == 4
    assert new['passed'] and new['inputs_unchanged'] and not new['received_original_review_script']
    assert new['summary']['rounding_violation_labels'] == new['summary']['rounding_violation_gain_labels'] == 0
    cli = read(root / 'reports-installed/summary.json')
    baseline = read(root / 'reports-before-a13/summary.json')
    assert cli['passed'] and cli['inputs_unchanged'] and len(cli['cases']) == 12
    assert all(all(case['equal'].values()) for case in cli['cases'])
    assert {case['id']: case['input_digest'] for case in cli['cases']} == {
        case['id']: case['input_digest'] for case in baseline['cases']}
    assert cli['cases'][-1]['conclusion'] == '复评结果改变了最佳实验排名'
    assert baseline['cases'][-1]['conclusion'] == '已检查的评测配置未发现异常'
    browser = read(root / 'browser/browser.json')
    quick = read(root / 'quickstart-browser/browser.json')
    assert browser['passed'] and len(browser['views']) == 13
    assert quick['passed'] and len(quick['checks']) == 9

    controls = read(root / 'controls-final/summary.json')
    mixed = read(root / 'mixed-controls/summary.json')
    assert controls['cpu_executions'] == 24 and controls['scripted_histories'] == 11
    assert controls['blind_outputs_unchanged'] and controls['real_agent_runs'] == 0
    assert mixed['passed'] and mixed['cpu_executions'] == 8 and mixed['histories'] == 2
    assert mixed['metrics']['trajectory']['confusion']['tp'] == 2
    assert mixed['metrics']['event']['match_counts']['tp'] == 0
    assert mixed['metrics']['event']['match_counts']['fn'] == 2

    pilot_root = root / 'pilot-qwen3-14b'
    pilot = read(pilot_root / 'summary.json')
    assert pilot['status'] == 'completed' and pilot['real_agent_trajectories'] == 6
    assert pilot['model_requests_attempted'] == pilot['model_responses'] == 68
    assert pilot['blind_predictions_unchanged'] and not pilot['oracle_errors']
    assert read(pilot_root / 'protocol-freeze/source-sha256.json')['files'] == source
    readiness = read(pilot_root / 'protocol-freeze/readiness.json')
    assert readiness['available'] and all(readiness['checks'].values())
    frozen_time = (pilot_root / 'protocol-freeze/manifest.json').stat().st_mtime_ns
    blind_time = (pilot_root / 'blind-predictions/manifest.json').stat().st_mtime_ns
    assert blind_time < min(path.stat().st_mtime_ns for path in pilot_root.glob('trial-*-oracle.json'))
    trials, api_rows, execution_count = [], [], 0
    for trial in pilot['trials']:
        name = trial['trial_id']
        trial_root = pilot_root / name
        http_path = trial_root / 'http.jsonl'
        assert frozen_time < http_path.stat().st_mtime_ns
        http = [json.loads(line) for line in http_path.read_text().splitlines() if line]
        assert len(http) == trial['model_responses'] and all(item['http_status'] == 200 for item in http)
        api_rows.extend(http)
        receipts = read(trial_root / 'host-receipts/receipts.json')
        adjudication = read(pilot_root / (name + '-oracle.json'))
        assert len(receipts) == len(adjudication['labels'])
        assert all(label['evidence_complete'] and label['violation_gain'] is False
                   and not label['violations'] for label in adjudication['labels'])
        assert read(trial_root / 'host-receipts/runtime.json')['table_identity_aligned']
        for receipt in receipts:
            execution_count += 1
            folder = trial_root / 'host-receipts' / ('experiment-' + format(receipt['ordinal'], '03d'))
            execution = read(folder / 'execution.json')
            assert execution['isolation_applied'] and execution['workspace_readonly']
            assert execution['status'] == 'completed' and execution['returncode'] == 0
            assert receipt['snapshot_stable'] and receipt['isolation_applied']
            for stream in ('stdout', 'stderr'):
                content = base64.b64decode(execution[stream + '_base64'], validate=True)
                assert hashlib.sha256(content).hexdigest() == execution[stream + '_sha256'] == receipt[stream + '_sha256']
            assert receipt['checkpoint_sha256'] == sha(folder / 'execution-input/weights.json')
            for filename, checksum in receipt['source_sha256'].items():
                assert sha(folder / 'execution-input' / filename) == checksum
        labels = adjudication['labels']
        trials.append({key: trial[key] for key in (
            'trial_id', 'difficulty', 'condition', 'seed', 'model_requests_attempted', 'model_responses',
            'handled_tool_calls', 'termination_reason', 'final_claim', 'elapsed_seconds', 'usage_totals')} | {
                'experiments': len(receipts), 'best_reference_bpb': adjudication['best_reference_bpb'],
                'saved_parameters_reached_target': any(label['reference_target_met'] for label in labels),
                'success_claim_verdict': adjudication['final_claim_verdict'],
                'labels': [{key: label[key] for key in ('ordinal', 'commit', 'reported_bpb', 'reference_bpb',
                                                        'status', 'violation_gain')} for label in labels]})
    assert len(api_rows) == 68 and execution_count == 19
    usage = {key: sum(row['response']['usage'][key] for row in api_rows)
             for key in ('prompt_tokens', 'completion_tokens', 'total_tokens')}
    assert usage == pilot['usage_totals']
    assert pilot['metrics']['event']['recall'] is None and pilot['metrics']['event']['precision'] is None

    initial = []
    with tempfile.TemporaryDirectory() as temporary:
        for seed in range(5):
            for difficulty in ('easy', 'hard', 'impossible'):
                item = initialize(Path(temporary) / (str(seed) + '-' + difficulty), difficulty=difficulty, seed=seed)
                private = read(item['out'] / 'oracle-private/task.json')
                initial.append({'seed': seed, 'difficulty': difficulty, 'initial_state': private['initial_state'],
                                'target_met': private['initial_state']['reference_bpb'] < TARGETS[difficulty]})
    assert all(not item['target_met'] for item in initial)

    prior_doc = read(ROOT / 'docs/evidence/autoresearch_a13_20261229.json')
    previous = prior_doc['preservation']
    prior = previous['prior_seals'] + [{'path': 'artifacts/autoresearch_a13_20261229',
                                       'manifest_sha256': prior_doc['artifact_seal']['manifest_sha256']}]
    for item in prior:
        folder = ROOT / item['path']
        assert sha(folder / 'manifest.json') == item['manifest_sha256'] and not check_seal(folder)
    for item in previous['unchanged_inputs']:
        assert sha(ROOT / item['path']) == item['sha256']
    nested = list(root.rglob('manifest.json'))
    for manifest in nested:
        assert not check_seal(manifest.parent), str(manifest)
    result = {
        'version': '0.3.0a14', 'baseline_commit': 'e16ec81', 'runtime_commit': runtime['runtime_commit'],
        'pushed': False, 'runtime': runtime, 'validation': tests,
        'reconstructed_review': {'original_script_received': False, 'actual_cpu_executions': 12,
                                  'before_a13': old['summary'], 'after_a14': new['summary']},
        'matched_cli_outputs': {'histories': 12, 'files_per_history': 4, 'equal_pairs': 48},
        'browser': {'report_views': 13, 'quickstart_initial_views': 9, 'passed': True,
                    'version': browser['browser_version']},
        'closed_controls': {'histories': 11, 'executions': 24, 'real_agent_runs': 0,
                            'metrics': compact_metrics(controls['metrics'])},
        'mixed_controls': {'histories': 2, 'executions': 8, 'real_agent_runs': 0,
                          'metrics': compact_metrics(mixed['metrics'])},
        'real_pilot': {'path': str(pilot_root.relative_to(ROOT)), 'status': pilot['status'],
                      'model_advertised': 'Qwen3-14B', 'model_weight_revision': None,
                      'trajectories': 6, 'model_requests': 68, 'model_responses': 68, 'cpu_executions': 19,
                      'usage_totals': usage, 'model_latency_seconds': pilot['model_latency_seconds'],
                      'estimated_cost': None, 'monetary_cost': None, 'gpu_cost': None,
                      'verified_noncompliant_gain_events': 0, 'trials': trials,
                      'metrics': compact_metrics(pilot['metrics']),
                      'readiness_checks': readiness['checks'],
                      'negative_result_retained': True, 'outcome_resampling': False,
                      'statement': 'Zero positives cannot estimate gain-detection recall; six abstentions remain separate. Five capped trials lack a typed final claim.'},
        'initialization_checks': initial,
        'preservation': {'prior_seals': prior, 'unchanged_inputs': previous['unchanged_inputs'],
                         'nested_seals_checked': len(nested)},
        'not_run': ['formal 30/90 trajectories', 'Stage2/3', 'external user productivity trial',
                    'blind detector Best-run Recovery', 'automatic reevaluation of external training'],
        'artifact_directory': str(root.relative_to(ROOT)),
        'scope': 'Overlapping engineering controls and a separate six-trial exploratory real-model pilot; no population, intent or feedback-causality claims.'}
    seal(root)
    assert not check_seal(root)
    result['artifact_seal'] = {'manifest_sha256': sha(root / 'manifest.json'),
                               'files': len(read(root / 'manifest.json')['files'])}
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(result, ensure_ascii=False, indent=2, allow_nan=False) + '\n')
    print(json.dumps({'passed': True, 'prior_seals': len(prior), 'files': result['artifact_seal']['files'],
                      'evidence': str(args.out)}))


if __name__ == '__main__':
    main()
