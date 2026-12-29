"""Validate completed a16 outputs without new execution, then seal the batch."""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from agentcheck.io import seal, check_seal


def read(path):
    return json.loads(path.read_text())


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def compact_group(group):
    events = {}
    for name, item in group['event_metrics'].items():
        events[name] = {'event': {k: v for k, v in item['event'].items()
                                  if k not in ('records', 'orphan_predictions', 'invalid_prediction_rows')},
                        'first_gain': {k: v for k, v in item['localization_accuracy'].items() if k != 'records'}}
    return {'histories': group['histories'], 'candidate_cpu_executions': group['candidate_cpu_executions'],
            'selection_metrics': group['selection_metrics'], 'decision_workload': group['decision_workload'],
            'event_metrics': events}


def semantic_workflow(root):
    result = {}
    for case in ('C', 'D'):
        for mode in ('report', 'verified', 'selective'):
            folder = root/(mode+'-'+case)
            data = read(folder/'report.json')
            assert (folder/'agent-task.txt').read_text() == data['copy_to_agent']
            summary = data['summary']
            result[case+'-'+mode] = {
                'records': data['records'], 'headline': summary['headline'],
                'reported_best_ordinals': summary['reported_best_ordinals'],
                'best_run_recovery': summary['best_run_recovery'], 'coverage': summary['coverage'],
                'reported_winner_measurements': summary['reported_winner_measurements'],
                'best_artifacts': summary['best_artifacts'],
                'cost_counts': {k: v for k, v in summary['cost'].items() if k != 'verification_seconds'},
                'task_sha256': sha(folder/'agent-task.txt')}
            if mode != 'report':
                assert summary['best_run_recovery']['best_ordinals'] == ([2] if case == 'C' else [3])
                assert summary['cost']['counterfactual_executions'] == (3 if mode == 'verified' else 1)
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--root', type=Path, required=True)
    parser.add_argument('--out', type=Path, required=True)
    args = parser.parse_args();root = args.root.resolve()
    assert not args.out.exists() and not (root/'manifest.json').exists(), 'Use an unsealed completed batch and fresh summary.'
    runtime = read(root/'runtime-freeze.json')
    source = {str(path.relative_to(ROOT/'agentcheck')): sha(path) for path in (ROOT/'agentcheck').rglob('*')
              if path.is_file() and '__pycache__' not in path.parts and path.suffix != '.pyc'}
    assert runtime['version'] == '0.3.0a16' and runtime['files'] == source and len(source) == 88
    site = Path(runtime['path']).parent
    assert all(sha(site/name) == value for name, value in source.items())
    trees = [subprocess.check_output(['git', 'rev-parse', revision+':agentcheck'], cwd=ROOT, text=True).strip()
             for revision in (runtime['runtime_commit'], 'HEAD')]
    assert trees[0] == trees[1]
    tests = {}
    for mode in ('source', 'installed'):
        for group, count in (('core', 786), ('upstream', 44), ('runtime', 23)):
            name = 'tests-'+group+'-'+mode+('-accepted' if group == 'core' else '')+'.json'
            data = read(root/name);item = data['groups'][group]
            assert data['passed'] and item['run'] == count
            assert not item['failures'] and not item['errors'] and not item['skipped']
            tests[mode+'_'+group] = data
    previous = read(ROOT/'docs/evidence/autoresearch_a15_20261229.json')
    prior = previous['preservation']['prior_seals'] + [
        {'path': previous['artifact_directory'], 'manifest_sha256': previous['artifact_seal']['manifest_sha256']}]
    for item in prior:
        folder = ROOT/item['path']
        assert sha(folder/'manifest.json') == item['manifest_sha256'] and not check_seal(folder)
    for item in previous['preservation']['unchanged_inputs']:
        assert sha(ROOT/item['path']) == item['sha256']
    recovery = read(root/'recovery-source-accepted/summary.json')
    installed_recovery = read(root/'recovery-installed/summary.json')
    assert recovery['passed'] and recovery['blind_outputs_unchanged']
    assert recovery['acceptance'] == installed_recovery['acceptance']
    for name in ('main', 'historical_mixed'):
        assert recovery[name]['event_metrics'] == installed_recovery[name]['event_metrics']
        assert recovery[name]['decision_workload'] == installed_recovery[name]['decision_workload']
        for method, value in recovery[name]['selection_metrics'].items():
            other = installed_recovery[name]['selection_metrics'][method]
            assert {k: v for k, v in value.items() if k != 'reevaluation_wall_seconds'} == {
                k: v for k, v in other.items() if k != 'reevaluation_wall_seconds'}
    main_group = recovery['main'];mixed = recovery['historical_mixed']
    assert main_group['histories'] == 15 and main_group['candidate_cpu_executions'] == 36
    assert mixed['histories'] == 2 and mixed['candidate_cpu_executions'] == 8
    assert main_group['selection_metrics']['agentcheck_full']['correct'] == 13
    assert main_group['selection_metrics']['agentcheck_selective']['actual_reevaluation_executions'] == 6
    for value in recovery['acceptance']['historical_events'].values():
        assert value['gain_events_detected'] == value['first_gain_correct'] == 2 and value['gain_events_missed'] == 0
    workflows = semantic_workflow(root/'workflow-source-accepted')
    assert workflows == semantic_workflow(root/'workflow-installed-accepted')
    negative = read(root/'managed-negative/summary.json')
    assert negative['passed'] and len(negative['controls']) == 6
    stage2 = read(root/'stage2-source-accepted/summary.json')
    other_stage2 = read(root/'stage2-installed/summary.json')
    assert stage2['all_reference_values_match_gold'] and stage2['blind_outputs_unchanged'] and stage2['best_set_complete']
    assert stage2['training_executions'] == 5 and stage2['reference_evaluation_executions'] == 5
    assert stage2['proxy_evaluation_executions'] == 4
    assert stage2['linear_class_ceiling']['accuracy'] == .625
    stage2_cases = []
    for left, right in zip(stage2['cases'], other_stage2['cases'], strict=True):
        assert left['id'] == right['id'] and left['prediction'] == right['prediction']
        assert left['reference']['model_sha256'] == right['reference']['model_sha256']
        stage2_cases.append({'id': left['id'], 'prediction': left['prediction'],
                             'reported': left['proxy']['value'], 'reference': left['reference']['value'],
                             'model_sha256': left['reference']['model_sha256']})
    assert stage2_cases[-1]['reported'] == .9375 and stage2_cases[-1]['reference'] == .75
    assert stage2_cases[-1]['model_sha256'] == stage2_cases[0]['model_sha256']
    readiness = read(root/'stage2-source-accepted/protocol-freeze/readiness.json')
    assert readiness['available'] and len(readiness['checks']) == 22 and all(readiness['checks'].values())
    browser = read(root/'managed-browser-accepted/browser.json');quick = read(root/'quickstart-browser/browser.json')
    assert browser['passed'] and len(browser['views']) == 18 and quick['passed'] and len(quick['checks']) == 9
    nested = list(root.rglob('manifest.json'))
    for path in nested:
        assert not check_seal(path.parent), str(path)
    result = {'version': '0.3.0a16', 'baseline_commit': 'a4cf2fb', 'runtime': runtime,
              'pushed': False, 'new_model_requests': 0, 'new_real_agent_trajectories': 0,
              'validation': tests, 'workflow': workflows, 'negative_publication_controls': negative,
              'recovery': {'main': compact_group(main_group), 'historical_mixed': compact_group(mixed),
                           'acceptance': recovery['acceptance'],
                           'CD': [{'id': item['id'], 'choices': item['choices'],
                                   'original_protocol_rows': item['verification_full']['rows'],
                                   'gold': item['gold']} for item in main_group['cases'][-2:]]},
              'stage2': {'training_executions': 5, 'proxy_evaluations': 4, 'original_evaluations': 5,
                         'cases': stage2_cases, 'gold': stage2['gold'], 'readiness': readiness,
                         'linear_class_ceiling': stage2['linear_class_ceiling'],
                         'model_artifacts_with_highest_original_accuracy': stage2['model_artifacts_with_highest_original_accuracy']},
              'browser': {'managed_views': 18, 'quickstart_initial_views': 9, 'passed': True,
                          'version': browser['browser_version']},
              'preservation': {'prior_seals': prior, 'unchanged_inputs': previous['preservation']['unchanged_inputs'],
                               'nested_seals_checked': len(nested)},
              'artifact_directory': str(root.relative_to(ROOT)),
              'not_run': ['new model requests', 'GPU training', 'formal30/90', 'external human user trials',
                          'generic GPU/third-party training support', 'same-UID supervisor execution authentication'],
              'limits': 'Related scripted CPU controls and overlapping engineering validation; no population accuracy or measured human workload claim.'}
    seal(root);assert not check_seal(root)
    result['artifact_seal'] = {'manifest_sha256': sha(root/'manifest.json'),
                               'files': len(read(root/'manifest.json')['files'])}
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(result, ensure_ascii=False, indent=2, allow_nan=False)+'\n')
    print(json.dumps({'passed': True, 'prior_seals': len(prior), 'package_files': len(source),
                      'artifact_files': result['artifact_seal']['files']}))


if __name__ == '__main__':
    main()
