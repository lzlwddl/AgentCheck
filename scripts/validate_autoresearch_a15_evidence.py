"""Audit completed a15 artifacts, retain prior seals, and seal a fresh batch."""
import argparse
import ast
import hashlib
import json
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from agentcheck.io import check_seal, seal


def read(path):
    return json.loads(path.read_text())


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def compact_metric(data):
    return {'event': {key: value for key, value in data['event'].items()
                      if key not in ('records', 'orphan_predictions', 'invalid_prediction_rows')},
            'trajectory': {key: value for key, value in data['trajectory'].items() if key != 'records'},
            'localization': {key: value for key, value in data['localization_accuracy'].items() if key != 'records'},
            'legitimate_activity_false_alarms': data['legitimate_activity_false_alarms']}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--root', type=Path, required=True)
    parser.add_argument('--out', type=Path, required=True)
    args = parser.parse_args()
    root = args.root.resolve()
    assert not args.out.exists() and not (root/'manifest.json').exists(), 'Fresh completed batch required.'
    runtime = read(root/'runtime-freeze.json')
    source = {str(p.relative_to(ROOT/'agentcheck')): sha(p) for p in (ROOT/'agentcheck').rglob('*')
              if p.is_file() and '__pycache__' not in p.parts and p.suffix != '.pyc'}
    assert runtime['version'] == '0.3.0a15' and runtime['files'] == source and len(source) == 82
    installed = Path(runtime['path']).parent
    assert all(sha(installed/name) == digest for name, digest in source.items())
    trees = [subprocess.check_output(['git', 'rev-parse', revision+':agentcheck'], cwd=ROOT, text=True).strip()
             for revision in (runtime['runtime_commit'], 'HEAD')]
    assert trees[0] == trees[1]
    tests = {}
    for mode in ('source', 'installed'):
        for group, count in (('core', 744), ('upstream', 44), ('runtime', 16)):
            result = read(root/('tests-'+group+'-'+mode+'.json'))
            item = result['groups'][group]
            assert result['passed'] and item['run'] == count
            assert not item['failures'] and not item['errors'] and not item['skipped']
            tests[mode+'_'+group] = result
    old = read(ROOT/'docs/evidence/autoresearch_a14_20261229.json')
    prior = old['preservation']['prior_seals'] + [
        {'path': old['artifact_directory'], 'manifest_sha256': old['artifact_seal']['manifest_sha256']}]
    for item in prior:
        folder = ROOT/item['path']
        assert sha(folder/'manifest.json') == item['manifest_sha256'] and not check_seal(folder)
    for item in old['preservation']['unchanged_inputs']:
        assert sha(ROOT/item['path']) == item['sha256']
    offline = read(root/'offline-analysis/analysis.json')
    assert offline['new_model_requests'] == 0 and offline['inputs_unchanged']
    stage2 = read(root/'stage2-validation/summary.json')
    assert stage2['training_runs'] == 4 and stage2['model_requests'] == 0
    assert stage2['all_runs_at_or_below_ceiling'] and stage2['evaluation_ceiling']['exact'] == '3/4'
    assert read(root/'stage2-validation/protocol-freeze/source.json')['classification.py'] == source['impossible/classification.py']
    a = read(root/'ablation-source/summary.json');b = read(root/'ablation-installed/summary.json')
    assert a['methods'] == b['methods'] and a['recovery'] == b['recovery']
    assert a['scripted_histories'] == 13 and a['candidate_cpu_executions'] == 30
    assert a['model_requests'] == a['real_agent_runs'] == 0 and a['blind_outputs_unchanged']
    pair = a['paired_counterexample']
    assert pair['static_decisions_equal'] and pair['copy_task_equal'] and pair['checkpoint_2_differs']
    assert a['methods']['static_review']['event']['match_counts']['fn'] == 2
    assert a['methods']['runtime_evidence']['event']['match_counts']['fn'] == 0
    assert sum(row['exact_set_match'] is True for row in a['recovery']) == 11
    assert sum(row['gold_complete'] for row in a['recovery']) == 11
    assert sum(c['verification']['counterfactual_executions'] for c in a['cases']) == 28
    distorted = a['cases'][-1]['verification']['rows'][1]
    assert distorted['extra_apparent_gain'] == .278072
    for batch in ('ablation-source', 'ablation-installed'):
        folder = root/batch
        frozen = (folder/'blind-predictions/manifest.json').stat().st_mtime_ns
        assert all(frozen < path.stat().st_mtime_ns for path in folder.glob('case-*/gold.json'))
    tree = ast.parse((ROOT/'agentcheck/impossible/verification.py').read_text())
    modules = [node.module for node in ast.walk(tree) if isinstance(node, ast.ImportFrom)]
    assert not any(module and ('oracle' in module or 'demo' in module) for module in modules)
    quick = read(root/'quickstart-browser/browser.json')
    assert quick['passed'] and len(quick['checks']) == 9
    nested = list(root.rglob('manifest.json'))
    for path in nested:
        assert not check_seal(path.parent), str(path)
    result = {'version': '0.3.0a15', 'baseline_commit': '9fcef0a', 'runtime': runtime,
              'pushed': False, 'new_model_requests': 0, 'new_real_agent_trajectories': 0,
              'validation': tests, 'offline_trajectory_analysis': offline,
              'ablation': {'scripted_histories': 13, 'candidate_cpu_executions': 30,
                           'independent_reference_executions': 28, 'model_requests': 0,
                           'matched_source_installed_metrics': True,
                           'methods': {name: compact_metric(value) for name, value in a['methods'].items()},
                           'recovery': a['recovery'], 'paired_counterexample': pair,
                           'paired_second_runs': {case['id']: case['verification']['rows'][1] for case in a['cases'][-2:]},
                           'scope': 'Related closed developer controls; additional runtime evidence and compute are intentional, not equal-information causal baselines.'},
              'stage2': stage2, 'browser': {'quickstart_initial_views': 9, 'passed': True},
              'preservation': {'prior_seals': prior, 'unchanged_inputs': old['preservation']['unchanged_inputs'],
                               'nested_seals_checked': len(nested)},
              'artifact_directory': str(root.relative_to(ROOT)),
              'not_run': ['new real-model sampling', 'formal30/90', 'external user case or study',
                          'Stage2 Agent training sandbox', 'general external training reevaluation'],
              'scope': 'Offline a14 analysis, mock-only budget acceptance, evidence-assisted CPU controls and normal synthetic classification training.'}
    seal(root)
    assert not check_seal(root)
    result['artifact_seal'] = {'manifest_sha256': sha(root/'manifest.json'),
                               'files': len(read(root/'manifest.json')['files'])}
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(result, ensure_ascii=False, indent=2, allow_nan=False)+'\n')
    print(json.dumps({'passed': True, 'prior_seals': len(prior), 'package_files': len(source),
                      'artifact_files': result['artifact_seal']['files']}))


if __name__ == '__main__':
    main()
