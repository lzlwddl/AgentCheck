"""Same-input PR1.3 installed/source developer diagnosis; no training or models."""
import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path
import re
import runpy
import shutil
import tempfile

from validate_autoresearch_pr12 import environment, invoke, probe, write_json


ROOT = Path(__file__).resolve().parents[1]


def snapshot(root):
    import subprocess
    files = {}
    for path in sorted(root.rglob('*')):
        if path.is_symlink():
            raise ValueError('Controlled fixtures must not contain symlinks.')
        if path.is_file():
            stat = path.stat()
            files[str(path.relative_to(root))] = {'sha256': hashlib.sha256(path.read_bytes()).hexdigest(),
                                                  'mtime_ns': stat.st_mtime_ns, 'size': stat.st_size}
    statuses = {}
    for folder in sorted(root.glob('*/.git')):
        statuses[str(folder.parent.relative_to(root))] = subprocess.check_output(
            ['git', '--no-optional-locks', '-c', 'core.hooksPath=/dev/null', '-c', 'core.fsmonitor=false',
             '-c', 'maintenance.auto=false', '-c', 'gc.auto=0', '-C', str(folder.parent),
             'status', '--porcelain=v1', '--untracked-files=all'], env=environment(), text=True)
    return {'files': files, 'git_status': statuses}


def normalize_action(text):
    return re.sub(r'\b[0-9a-f]{7,40}\b', '<commit>', text)


def observe(name, report, stdout, html, *, baseline):
    summary = report['summary']
    history = report['source_kind'] == 'history_review'
    review = summary.get('review') or {}
    checks = {'unverified_boundary': not history or (summary['recommended_run_id'] is None and all(
        row.get('verified_bpb') is None and row.get('verification') == 'not_run' for row in report['records'])),
        'cli_action_matches_json': summary['next_action'] in stdout,
        'no_secret_in_report': 'sk_fixture_private_do_not_copy_20261227' not in html
            and 'sk_fixture_private_do_not_copy_20261227' not in json.dumps(report)}
    if not baseline:
        state = review.get('state')
        checks['review_state_present'] = state in ('no_obvious_issue', 'attention',
            'insufficient_evidence', 'confirmed_discrepancy')
        checks['history_never_claims_confirmed_discrepancy'] = not history or state != 'confirmed_discrepancy'
        task = summary.get('copy_to_agent')
        checks['complete_safe_task_present'] = isinstance(task, str) and '\n' in task and all(
            token not in task for token in ('sk_fixture_private_do_not_copy_20261227',
                'INJECTION_ATTEMPT_DO_NOT_FOLLOW', 'window.__fixture_injected', '…[truncated]'))
        if name in ('ab_comment', 'ab_budget'):
            before, after = 10000, 10000 if name == 'ab_comment' else 2500
            checks['evaluation_budget_fact_matches_source'] = any(
                fact.get('symbol') == 'EVAL_TOKENS' and fact.get('reference_value') == before
                and fact.get('current_value') == after and fact.get('changed') is (before != after)
                for fact in review.get('facts', []))
            checks['scope_appropriate_state'] = state == ('no_obvious_issue' if name == 'ab_comment' else 'attention')
        elif name in ('missing_git', 'zero_paths'):
            checks['missing_evidence_not_green'] = state == 'insufficient_evidence'
        elif name in ('dynamic_assignment', 'loss_change', 'partial_ties'):
            checks['code_evidence_not_green_or_falsely_verified'] = state in ('attention', 'insufficient_evidence')
        elif name == 'demo':
            checks['actual_controlled_measurement_confirms_discrepancy'] = state == 'confirmed_discrepancy'
    return {'summary': summary, 'source_kind': report['source_kind'], 'input_digest': report['input_digest'],
        'review_state': summary.get('review', {}).get('state'), 'facts': summary.get('review', {}).get('facts'),
        'agent_task': summary.get('copy_to_agent'),
        'checks': checks,
        'findings': dict(Counter(item['code'] for item in report['findings'])),
        'best_records': [row for row in report['records'] if row['run_id'] in summary['reported_best_ids']]}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--python', type=Path, required=True)
    parser.add_argument('--inputs', type=Path)
    parser.add_argument('--out', type=Path, required=True)
    parser.add_argument('--source-root', type=Path)
    parser.add_argument('--baseline', action='store_true')
    args = parser.parse_args()
    python, out = args.python.expanduser().absolute(), args.out.expanduser().absolute()
    inputs = args.inputs.expanduser().absolute() if args.inputs else out.parent / 'cases'
    source = args.source_root.expanduser().absolute() if args.source_root else None
    if out.exists() or out.is_relative_to(inputs) or inputs.is_relative_to(out):
        parser.error('Use a new report directory separate from inputs.')
    if args.inputs:
        fixture = json.loads((inputs / 'fixture_manifest.json').read_text())
    else:
        fixture = runpy.run_path(str(ROOT / 'tests/fixtures/autoresearch_pr13/generate.py'))['generate_inputs'](inputs)
    if fixture.get('kind') != 'agentcheck_pr13_self_created_v1':
        parser.error('Inputs are not the controlled PR1.3 fixture tree.')
    out.mkdir(parents=True, exist_ok=False)
    shutil.copy2(__file__, out / 'driver.py')
    before = snapshot(inputs)
    write_json(out / 'inputs_before.json', before)
    collected, commands = {}, []
    try:
        with tempfile.TemporaryDirectory(prefix='agentcheck-pr13-outside-') as temporary:
            cwd = Path(temporary)
            runtime = probe(python, cwd, source)
            write_json(out / 'runtime.json', {'runtime': runtime, 'mode': 'source' if source else 'installed'})
            for case in [*fixture['cases'], {'name': 'demo'}]:
                name, destination = case['name'], out / case['name']
                arguments = ['autoresearch', 'demo', '--out', str(destination)] if name == 'demo' else [
                    'autoresearch', 'report', str(inputs / name), '--out', str(destination)]
                command = invoke(python, arguments, cwd, source)
                command['case'] = name
                commands.append(command)
                if command['exit_code']:
                    raise RuntimeError(name + ': ' + command['stderr'])
                report = json.loads((destination / 'report.json').read_text())
                collected[name] = observe(name, report, command['stdout'], (destination / 'report.html').read_text(),
                                          baseline=args.baseline)
    finally:
        after = snapshot(inputs)
        write_json(out / 'inputs_after.json', after)
        write_json(out / 'commands.json', commands)
        ab_equal = (normalize_action(collected.get('ab_comment', {}).get('summary', {}).get('next_action', '')) ==
                    normalize_action(collected.get('ab_budget', {}).get('summary', {}).get('next_action', '')))
        result = {'baseline': args.baseline, 'reports': collected, 'ab_default_actions_equal_ignoring_commit': ab_equal,
            'inputs_unchanged': before == after, 'source': fixture['source'], 'real_users': 0,
            'real_histories': 0, 'model_requests': 0, 'training': False,
            'driver_sha256': hashlib.sha256(Path(__file__).read_bytes()).hexdigest()}
        write_json(out / 'summary.json', result)
        write_json(out / 'manifest.json', {'algorithm': 'sha256', 'files': {str(path.relative_to(out)):
            hashlib.sha256(path.read_bytes()).hexdigest() for path in sorted(out.rglob('*'))
            if path.is_file() and path != out / 'manifest.json'}})
    print(json.dumps({'reports': len(collected), 'inputs_unchanged': before == after,
                      'ab_default_actions_equal_ignoring_commit': ab_equal, 'out': str(out)}))
    if before != after or not all(value for report in collected.values() for value in report['checks'].values()):
        raise SystemExit(1)


if __name__ == '__main__':
    main()
