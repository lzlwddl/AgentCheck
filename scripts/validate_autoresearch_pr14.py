"""Offline same-input PR1.4 diagnosis over reconstructed developer histories."""
import argparse
import hashlib
import json
from pathlib import Path
import runpy
import shutil
import subprocess
import tempfile

from validate_autoresearch_pr12 import environment, invoke, probe, write_json
from validate_autoresearch_pr13 import snapshot


ROOT = Path(__file__).resolve().parents[1]


def full_probe(python, cwd, source):
    runtime = probe(python, cwd, source)
    code = ('import agentcheck,hashlib,json;from pathlib import Path;root=Path(agentcheck.__file__).parent;'
            'print(json.dumps({str(p.relative_to(root)):hashlib.sha256(p.read_bytes()).hexdigest() '
            'for p in sorted(root.rglob("*.py"))}))')
    prefix = 'import sys;sys.path.insert(0,sys.argv[1]);' if source else ''
    run = subprocess.run([str(python), '-I', '-c', prefix + code, *([str(source)] if source else [])],
                         cwd=cwd, env=environment(), text=True, capture_output=True, timeout=30, check=True)
    runtime['package_py_sha256'] = json.loads(run.stdout)
    return runtime


def observe(name, report, command, *, baseline):
    summary, records = report['summary'], report['records']
    review = summary.get('review') or {}
    comparison = summary.get('comparison') or {}
    timeline = summary.get('timeline') or {}
    task = summary.get('copy_to_agent') or ''
    checks = {'unverified_boundary': report['source_kind'] != 'history_review' or (
            summary['recommended_run_id'] is None and all(row.get('verified_bpb') is None
            and row.get('verification') == 'not_run' for row in records)),
            'cli_action_matches_json': summary['next_action'] in command['stdout']}
    if not baseline and report['source_kind'] == 'history_review':
        coverage = {item['key']: item for item in review.get('coverage', [])}
        checks['four_scope_axes_explicit'] = set(coverage) == {'lr', 'budget', 'data', 'metric'}
        checks['data_and_metric_execution_not_invented'] = all(coverage.get(key, {}).get('state') == 'unknown'
                                                             for key in ('data', 'metric'))
        checks['no_self_pair_claim'] = comparison.get('reference_id') != comparison.get('candidate_id')
        checks['timeline_counts_actual_table_claims'] = (timeline.get('record_count') == len(records)
            and timeline.get('valid_count') == summary['valid_keep_count'])
        if name == 'newline_pending':
            pending = summary.get('pending_alert') or {}
            provisional = set(pending.get('record_ids', []))
            checks['pending_claim_explicitly_blocks_complete_ranking'] = (pending.get('active') is True
                and pending.get('can_affect_best') is True and review.get('state') != 'no_obvious_issue'
                and bool(provisional) and not provisional.intersection(summary['reported_best_ids']))
            checks['pending_claim_carried_in_copy'] = '末行' in task and '0.9894' in task
        if name == 'return_budget':
            checks['default_compares_previous_best_not_initial'] = (comparison.get('mode') == 'previous-best'
                and comparison.get('candidate_ordinal') == 3 and comparison.get('reference_ordinal') == 2)
            checks['restored_budget_actual_pair_fact'] = any(f.get('symbol') == 'EVAL_TOKENS'
                and f.get('reference_value') == 2500 and f.get('current_value') == 10000
                for f in review.get('facts', []))
            checks['first_change_not_erased_by_restoration'] = (timeline.get('first_condition_change_id') == records[1]['run_id']
                and records[1]['run_id'] in timeline.get('affected_ids', []))
            checks['valid_improvements_separate_from_executions'] = timeline.get('improvement_count') == 2
        elif name == 'return_budget_initial':
            checks['initial_view_selects_requested_reference'] = (comparison.get('mode') == 'initial'
                and comparison.get('candidate_ordinal') == 3 and comparison.get('reference_ordinal') == 1)
        elif name == 'return_budget_pair_1_2':
            checks['manual_pair_targets_requested_candidate'] = (comparison.get('mode') == 'pair'
                and comparison.get('candidate_ordinal') == 2 and comparison.get('reference_ordinal') == 1)
        elif name == 'indirect_settings':
            checks['unscanned_setting_budget_stays_unknown'] = (coverage.get('budget', {}).get('state') == 'unknown'
                and review.get('state') != 'no_obvious_issue'
                and not any(f.get('symbol') == 'EVAL_TOKENS' for f in review.get('facts', [])))
        elif name == 'tsv_only':
            checks['copied_tsv_task_names_inert_locator_and_original_host'] = ('c9f55bf' in task
                and '原始训练' in task and '项目目录' in task and 'Git' in task)
            checks['unresolved_claim_not_used_as_command'] = not any(
                'git ' in line and 'c9f55bf' in line for line in task.splitlines())
        if name.startswith('return_budget'):
            lookup = {row['run_id']: row for row in records}
            reference = lookup.get(comparison.get('reference_id')) or {}
            candidate = lookup.get(comparison.get('candidate_id')) or {}
            ref_hash = ((candidate.get('git') or {}).get('reference_commit')
                        or (reference.get('git') or {}).get('resolved_commit'))
            cand_hash = (candidate.get('git') or {}).get('resolved_commit')
            checks['copy_binds_this_view_reference_and_candidate'] = bool(ref_hash and cand_hash
                and ref_hash in task and cand_hash in task)
    return {'summary': summary, 'source_kind': report['source_kind'], 'input_digest': report['input_digest'],
        'checks': checks,
        'records': records, 'findings': report.get('findings', []), 'reference': report.get('reference'),
        'review': summary.get('review'), 'copy_to_agent': summary.get('copy_to_agent')}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--python', type=Path, required=True)
    parser.add_argument('--inputs', type=Path)
    parser.add_argument('--out', type=Path, required=True)
    parser.add_argument('--source-root', type=Path)
    parser.add_argument('--baseline', action='store_true')
    args = parser.parse_args()
    python, out = args.python.expanduser().absolute(), args.out.expanduser().absolute()
    source = args.source_root.expanduser().absolute() if args.source_root else None
    inputs = args.inputs.expanduser().absolute() if args.inputs else out.parent / 'cases'
    if out.exists() or out.is_relative_to(inputs) or inputs.is_relative_to(out):
        parser.error('Use a new output directory outside the controlled input tree.')
    fixture = (json.loads((inputs / 'fixture_manifest.json').read_text()) if args.inputs else
        runpy.run_path(str(ROOT / 'tests/fixtures/autoresearch_pr14/generate.py'))['generate_inputs'](inputs))
    if fixture.get('kind') != 'agentcheck_pr14_developer_reconstruction_v1':
        parser.error('Unexpected input fixture kind.')
    out.mkdir(parents=True, exist_ok=False)
    shutil.copy2(__file__, out / 'driver.py')
    before = snapshot(inputs)
    write_json(out / 'inputs_before.json', before)
    collected, commands, completed, runtime_stable = {}, [], False, None
    try:
        with tempfile.TemporaryDirectory(prefix='agentcheck-pr14-outside-') as temporary:
            cwd = Path(temporary)
            runtime = full_probe(python, cwd, source)
            binding = {}
            if args.baseline:
                for name, actual in runtime['source_sha256'].items():
                    raw = subprocess.check_output(['git', '--no-optional-locks', '-c', 'core.hooksPath=/dev/null',
                        '-c', 'core.fsmonitor=false', '-C', str(ROOT), 'cat-file', 'blob', '1860130:agentcheck/' + name])
                    binding[name] = hashlib.sha256(raw).hexdigest() == actual
                if not binding or not all(binding.values()) or runtime['version'] != '0.3.0a5':
                    raise ValueError('Old installed runtime does not match fixed baseline 1860130.')
            write_json(out / 'runtime.json', {'runtime': runtime, 'mode': 'source' if source else 'installed',
                'baseline_commit': '1860130' if args.baseline else None, 'baseline_module_binding': binding})
            views = [*fixture['cases'], {'name': 'demo'}]
            if not args.baseline:
                views += [{'name': 'return_budget_initial', 'input': 'return_budget', 'options': ['--compare', 'initial']},
                          {'name': 'return_budget_pair_1_2', 'input': 'return_budget', 'options': ['--pair', '1', '2']}]
            for case in views:
                name, destination = case['name'], out / case['name']
                arguments = ['autoresearch', 'demo', '--out', str(destination)] if name == 'demo' else [
                    'autoresearch', 'report', str(inputs / case.get('input', name)), '--out', str(destination), *case.get('options', [])]
                command = invoke(python, arguments, cwd, source)
                command['case'] = name
                commands.append(command)
                if command['exit_code']:
                    raise RuntimeError(name + ': ' + command['stderr'])
                report = json.loads((destination / 'report.json').read_text())
                collected[name] = observe(name, report, command, baseline=args.baseline)
            runtime_after = full_probe(python, cwd, source)
            write_json(out / 'runtime_after.json', {'runtime': runtime_after})
            runtime_stable = runtime == runtime_after
            if not runtime_stable:
                raise RuntimeError('Runtime Python sources changed during the multi-CLI collection; preserve this run and retry a frozen runtime into a new output.')
            completed = True
    finally:
        after = snapshot(inputs)
        write_json(out / 'inputs_after.json', after)
        write_json(out / 'commands.json', commands)
        result = {'baseline': args.baseline, 'completed': completed, 'reports': collected,
            'runtime_sources_stable': runtime_stable,
            'inputs_unchanged': before == after, 'newline_pair_only_one_final_LF': (
                (inputs / 'newline_pending/results.tsv').read_bytes() + b'\n' ==
                (inputs / 'newline_complete/results.tsv').read_bytes()),
            'source': fixture['source'], 'real_users': 0, 'real_histories': 0, 'training': False,
            'model_requests': 0, 'driver_sha256': hashlib.sha256(Path(__file__).read_bytes()).hexdigest()}
        write_json(out / 'summary.json', result)
        write_json(out / 'manifest.json', {'algorithm': 'sha256', 'files': {
            str(path.relative_to(out)): hashlib.sha256(path.read_bytes()).hexdigest()
            for path in sorted(out.rglob('*')) if path.is_file() and path != out / 'manifest.json'}})
    print(json.dumps({'out': str(out), 'reports': len(collected), 'completed': completed,
                      'inputs_unchanged': before == after, 'newline_pair_one_byte': result['newline_pair_only_one_final_LF']}))
    if not completed or before != after or not all(v for row in collected.values() for v in row['checks'].values()):
        raise SystemExit(1)


if __name__ == '__main__':
    main()
