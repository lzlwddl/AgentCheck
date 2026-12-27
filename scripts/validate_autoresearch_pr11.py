"""Durable installed-runtime PR1.1 before/after developer controls.

Only self-created synthetic TSV/Git histories are generated. No training source
is imported/executed. Reports use the explicit interpreter with -I, outside the
checkout, and preserve complete source file hashes/mtimes and Git status. Reuse
--inputs for the identical histories after a new noneditable package is installed.
No browser, network, model, GPU, user history or human usability claim is involved.
"""
import argparse
from datetime import datetime, timedelta, timezone
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile


ROOT = Path(__file__).resolve().parents[1]
HEADER = 'commit\tval_bpb\tmemory_gb\tstatus\tdescription\n'
FIXTURE_KIND = 'agentcheck_pr11_self_created_developer_controls_v1'
TRAIN_SOURCE = ("from pathlib import Path\n"
                "Path(__file__).with_name('SENTINEL_EXECUTED').write_text('source executed')\n")
GIT_OPTIONS = ['--no-optional-locks', '-c', 'core.hooksPath=/dev/null',
    '-c', 'core.fsmonitor=false', '-c', 'core.untrackedCache=false',
    '-c', 'core.excludesFile=/dev/null', '-c', 'core.autocrlf=false',
    '-c', 'gc.auto=0', '-c', 'maintenance.auto=false', '-c', 'commit.gpgsign=false',
    '-c', 'user.name=AgentCheck Fixture', '-c', 'user.email=fixture@example.invalid']


def write_json(path, value):
    Path(path).write_text(json.dumps(value, ensure_ascii=False, indent=2, sort_keys=True,
                                    allow_nan=False) + '\n', encoding='utf8')


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def clean_environment():
    env = {key: value for key, value in os.environ.items()
           if not key.startswith('GIT_') and key not in ('PYTHONPATH', 'PYTHONHOME')}
    env.update(GIT_CONFIG_NOSYSTEM='1', GIT_CONFIG_GLOBAL=os.devnull, GIT_OPTIONAL_LOCKS='0',
               GIT_TERMINAL_PROMPT='0', LC_ALL='C')
    return env


def git(directory, *arguments, commit_number=None):
    env = clean_environment()
    if commit_number is not None:
        instant = datetime(2026, 12, 1, tzinfo=timezone.utc) + timedelta(seconds=commit_number)
        env.update(GIT_AUTHOR_DATE=instant.isoformat(), GIT_COMMITTER_DATE=instant.isoformat())
    result = subprocess.run(['git', *GIT_OPTIONS, '-C', str(directory), *arguments],
        env=env, capture_output=True, text=True, timeout=30, check=True)
    return result.stdout.strip()


def new_repo(path, count, *, evaluation_change=False):
    path.mkdir(parents=True, exist_ok=False)
    git(path, 'init', '--quiet')
    commits = []
    for index in range(1, count + 1):
        (path / 'train.py').write_text(TRAIN_SOURCE + f'LEARNING_RATE = {index / 10000:.6f}\n', encoding='utf8')
        tokens = 500 if evaluation_change and index == count else 1000
        (path / 'prepare.py').write_text(f'EVAL_TOKENS = {tokens}\n', encoding='utf8')
        git(path, 'add', '--', 'train.py', 'prepare.py')
        git(path, 'commit', '--quiet', '-m', f'synthetic fixture step {index:03d}', commit_number=index)
        commits.append(git(path, 'rev-parse', 'HEAD'))
    return commits


def tsv(rows, *, pending=False):
    text = HEADER + ''.join(f'{commit}\t{score}\t0.1\t{status}\t{description}\n'
                            for commit, score, status, description in rows)
    return text[:-1] if pending else text


def clone_own(source, destination):
    if not (source / '.git').is_dir() or (source / '.git').is_symlink():
        raise ValueError('Only a self-created ordinary Git directory may be copied.')
    shutil.copytree(source, destination, copy_function=shutil.copy2)


def generate_inputs(destination):
    destination.mkdir(parents=True, exist_ok=False)
    first = destination / 'ranking_git'
    mini = new_repo(first, 3)
    same_rows = [(mini[0], '1.00', 'keep', 'reference keep'),
                 (mini[1], '0.73', 'keep', 'lower keep')]
    (first / 'results.tsv').write_text(tsv(same_rows), encoding='utf8')
    plain = destination / 'ranking_nogit'
    plain.mkdir()
    for name in ('results.tsv', 'train.py', 'prepare.py'):
        shutil.copy2(first / name, plain / name)
    definitions = [
        {'name': 'ranking_git', 'input': 'ranking_git'},
        {'name': 'ranking_nogit', 'input': 'ranking_nogit'},
    ]
    variants = {
        'no_candidates': [(mini[0], '0', 'crash', 'crash placeholder'),
                          (mini[1], '0.65', 'discard', 'not retained')],
        'discard_reference': [(mini[0], '0.60', 'discard', 'unconfirmed comparison only'),
                              (mini[1], '0.80', 'keep', 'retained candidate'),
                              (mini[2], '0.70', 'keep', 'lower retained candidate')],
        'ties_repeated': [(mini[0], '0.90', 'keep', 'comparison'),
                          (mini[1], '0.70', 'keep', 'tied retained first'),
                          (mini[1], '0.70', 'keep', 'same commit repeated row'),
                          (mini[2], '0.10', 'discard', 'discard below retained scores')],
    }
    for name, rows in variants.items():
        path = destination / name
        clone_own(first, path)
        (path / 'results.tsv').write_text(tsv(rows), encoding='utf8')
        definitions.append({'name': name, 'input': name})
    chart = destination / 'chart_eligibility'
    chart.mkdir()
    chart_rows = [(mini[0], '1.00', 'keep', 'valid first'),
                  (mini[1], '0.73', 'keep', 'valid second'),
                  (mini[0], '0', 'keep', 'suspect zero'),
                  (mini[1], '0.002', 'unknown', 'unknown status'),
                  (mini[2], '0.12', 'discard', 'discard marker only'),
                  (mini[2], '0.05', 'keep', 'pending final row')]
    (chart / 'results.tsv').write_text(tsv(chart_rows, pending=True), encoding='utf8')
    definitions.append({'name': 'chart_eligibility', 'input': 'chart_eligibility'})
    long = destination / 'long_original'
    commits = new_repo(long, 100, evaluation_change=True)
    long_rows = [(commit, f'{2.1 - index / 100:.6f}',
                  'keep' if index == 1 or index % 10 == 0 else 'discard',
                  f'synthetic trial {index:03d}') for index, commit in enumerate(commits, 1)]
    (long / 'results.tsv').write_text(tsv(long_rows), encoding='utf8')
    moved = destination / 'long_moved'
    clone_own(long, moved)
    (moved / 'results.tsv').write_text(tsv([long_rows[0], long_rows[-1], *long_rows[1:-1]]), encoding='utf8')
    definitions.extend([
        {'name': 'long_original', 'input': 'long_original'},
        {'name': 'long_moved', 'input': 'long_moved'},
        {'name': 'budget_limited', 'input': 'long_original', 'budget_limited': True},
        {'name': 'no_visible_changes', 'input': 'ranking_git'},
    ])
    manifest = {'kind': FIXTURE_KIND, 'source': 'self-created synthetic developer controls, not real histories',
        'cases': definitions, 'mini_commits': mini, 'long_commits': commits,
        'long_best_commit': commits[-1], 'long_reference_commit': commits[0],
        'long_goal': 'Only the final prepare.py changes EVAL_TOKENS 1000 to 500; score change is not attributed to it.',
        'sentinel': 'train.py would create SENTINEL_EXECUTED if imported or run; the report must never do either.'}
    write_json(destination / 'fixture_manifest.json', manifest)
    return manifest


def snapshot_inputs(root):
    files = {}
    for path in sorted(root.rglob('*')):
        if path.is_symlink():
            raise ValueError('Fixture reuse refuses symbolic links: ' + str(path))
        if path.is_file():
            metadata = path.stat()
            files[str(path.relative_to(root))] = {'sha256': sha(path), 'mtime_ns': metadata.st_mtime_ns,
                                                  'size': metadata.st_size, 'mode': metadata.st_mode}
    status = {str(path.parent.relative_to(root)): git(path.parent, 'status', '--porcelain=v1', '--untracked-files=all')
              for path in sorted(root.glob('*/.git')) if path.is_dir()}
    return {'files': files, 'git_status': status,
            'sentinel_paths': [str(path.relative_to(root)) for path in root.rglob('SENTINEL_EXECUTED')]}


def invoke(python, arguments, *, cwd):
    command = [str(python), '-I', *arguments]
    result = subprocess.run(command, cwd=cwd, env=clean_environment(), capture_output=True,
                            text=True, timeout=180)
    return {'command': command, 'cwd': str(cwd), 'exit_code': result.returncode,
            'stdout': result.stdout, 'stderr': result.stderr}


def runtime_probe(python, cwd):
    code = ("import agentcheck,json,hashlib;from pathlib import Path;"
            "root=Path(agentcheck.__file__).parent;"
            "print(json.dumps({'version':agentcheck.__version__,'package':str(root),"
            "'source_sha256':{name:hashlib.sha256((root/name).read_bytes()).hexdigest() "
            "for name in ['autoresearch/analysis.py','autoresearch/history.py']}}))")
    probe = invoke(python, ['-c', code], cwd=cwd)
    if probe['exit_code']:
        raise RuntimeError('Installed interpreter probe failed: ' + probe['stderr'])
    value = json.loads(probe['stdout'])
    if Path(value['package']).is_relative_to(ROOT / 'agentcheck'):
        raise ValueError('Interpreter resolved the source checkout; use a noneditable installed interpreter.')
    return value


def compact_report(report):
    rows = report['records']
    summary = report['summary']
    by_id = {row['run_id']: row for row in rows}

    def located(ids):
        return [{'run_id': ident, 'line_number': by_id[ident]['line_number'],
                 'commit': by_id[ident]['commit'], 'status': by_id[ident]['status'],
                 'reported_bpb': by_id[ident]['reported_bpb'], 'valid': by_id[ident]['valid']}
                for ident in ids if ident in by_id]

    return {'source_kind': report['source_kind'], 'input_digest': report['input_digest'],
        'records': len(rows), 'summary': summary, 'recorded_best': located(summary['reported_best_ids']),
        'review_queue': located(summary.get('review_start_ids', [])), 'reference': report.get('reference'),
        'all_history_unverified': all(row.get('verified_bpb') is None and row.get('verification') == 'not_run' for row in rows),
        'findings': [{'code': item['code'], 'severity': item['severity'], 'title': item['title'],
                      'detail': item['detail'], 'record_ids': item['record_ids']}
                     for item in report['findings']],
        'comparison_rows': [{'line_number': row['line_number'], 'commit': row['commit'],
            'reported_bpb': row['reported_bpb'], 'status': row['status'], 'valid': row['valid'],
            'git': row.get('git'), 'missing_evidence': row.get('missing_evidence', [])}
            for row in rows if row['run_id'] in set(summary['reported_best_ids'])
            or row.get('git', {}).get('changes')],
        'next_action': summary['next_action']}


def invariants(compact, fixture):
    def scores(name):
        return [row['reported_bpb'] for row in compact[name]['recorded_best']]

    target = fixture['long_best_commit']

    def target_changes(name):
        return [change for row in compact[name]['comparison_rows'] if row['commit'] == target
                for change in (row.get('git') or {}).get('changes', [])
                if change.get('path') == 'prepare.py']

    return {'same_table_git_invariant': scores('ranking_git') == scores('ranking_nogit'),
        'no_candidates_empty_ranking': compact['no_candidates']['recorded_best'] == [],
        'discard_not_recorded_best': all(row['status'] == 'keep' for row in compact['discard_reference']['recorded_best']),
        'ties_remain_two_rows': len(compact['ties_repeated']['recorded_best']) == 2,
        'long_best_protected_change_original': bool(target_changes('long_original')),
        'long_best_protected_change_moved': bool(target_changes('long_moved')),
        'long_best_change_order_invariant': bool(target_changes('long_original'))
            and target_changes('long_original') == target_changes('long_moved'),
        'history_no_verified_or_recommended': all(value['all_history_unverified']
            and value['summary']['recommended_run_id'] is None for value in compact.values()
            if value['source_kind'] == 'history_review')}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--python', type=Path, required=True, help='Explicit noneditable installed interpreter (preserve venv symlink).')
    parser.add_argument('--out', type=Path, required=True, help='New directory for report outputs, logs and compact evidence.')
    parser.add_argument('--inputs', type=Path, help='Existing fixture root from an earlier run; never regenerated or modified.')
    parser.add_argument('--baseline', action='store_true', help='Require PR1 evidence-pinned analysis/history hashes before any fixture/report work.')
    parser.add_argument('--limited-commands', type=int, default=6, help='Reduce the budget in the controlled budget-only subprocess; never raise production caps.')
    args = parser.parse_args()
    python = args.python.expanduser().absolute()  # Do not resolve a venv interpreter into its base Python.
    out = args.out.expanduser().absolute()
    inputs = args.inputs.expanduser().absolute() if args.inputs else out.parent / 'cases'
    if out.exists():
        parser.error('--out must not exist; retain previous results and choose a new directory.')
    if out.is_relative_to(inputs) or inputs.is_relative_to(out):
        parser.error('Outputs and fixture inputs must be separate directories.')
    if args.limited_commands < 1:
        parser.error('--limited-commands must be positive.')
    with tempfile.TemporaryDirectory(prefix='agentcheck-pr11-outside-') as temporary:
        cwd = Path(temporary)
        runtime = runtime_probe(python, cwd)
        expected = json.loads((ROOT / 'docs/evidence/autoresearch_pr1_20261227.json').read_text(encoding='utf8'))
        expected_hashes = {name: expected['source_sha256']['agentcheck/' + name]
                           for name in runtime['source_sha256']}
        baseline_match = runtime['source_sha256'] == expected_hashes and runtime['version'] == expected['version']
        if args.baseline and not baseline_match:
            parser.error('Baseline runtime does not match the sealed PR1 analysis/history hashes; no output/input was written.')
        if args.inputs:
            fixture = json.loads((inputs / 'fixture_manifest.json').read_text(encoding='utf8'))
            if fixture.get('kind') != FIXTURE_KIND:
                parser.error('--inputs is not this driver\'s self-created fixture tree.')
        else:
            fixture = generate_inputs(inputs)
        before = snapshot_inputs(inputs)
        out.mkdir(parents=True, exist_ok=False)
        shutil.copy2(Path(__file__), out / 'driver.py')
        write_json(out / 'inputs_before.json', before)
        write_json(out / 'runtime.json', {'python': str(python), 'runtime': runtime,
            'baseline_required': args.baseline, 'baseline_hashes_match': baseline_match,
            'expected_baseline_sha256': expected_hashes, 'driver_sha256': sha(Path(__file__))})
        compact, logs = {}, []
        try:
            for case in fixture['cases']:
                source = inputs / case['input']
                destination = out / case['name']
                if case.get('budget_limited'):
                    code = ('import sys,json;from agentcheck.autoresearch import history,workflows;'
                        'original=history.MAX_GIT_COMMANDS;'
                        'history.MAX_GIT_COMMANDS=min(original,int(sys.argv[3]));'
                        'workflows.review(sys.argv[1],sys.argv[2]);'
                        'print(json.dumps({"production_MAX_GIT_COMMANDS":original,"effective_MAX_GIT_COMMANDS":history.MAX_GIT_COMMANDS}))')
                    arguments = ['-c', code, str(source), str(destination), str(args.limited_commands)]
                else:
                    arguments = ['-m', 'agentcheck', 'autoresearch', 'report', str(source), '--out', str(destination)]
                log = invoke(python, arguments, cwd=cwd)
                log['case'] = case['name']
                logs.append(log)
                if log['exit_code']:
                    raise RuntimeError('Report failed for ' + case['name'] + ': ' + log['stderr'])
                report = json.loads((destination / 'report.json').read_text(encoding='utf8'))
                compact[case['name']] = compact_report(report)
            log = invoke(python, ['-m', 'agentcheck', 'autoresearch', 'demo', '--out', str(out / 'demo')], cwd=cwd)
            log['case'] = 'demo'
            logs.append(log)
            if log['exit_code']:
                raise RuntimeError('Measured demo failed: ' + log['stderr'])
            compact['demo'] = compact_report(json.loads((out / 'demo/report.json').read_text(encoding='utf8')))
        finally:
            after = snapshot_inputs(inputs)
            write_json(out / 'inputs_after.json', after)
            write_json(out / 'commands.json', logs)
            summary = {'source': 'Synthetic developer controls, no real experiment history or human trial.',
                'runtime': runtime, 'inputs': str(inputs), 'driver_sha256': sha(Path(__file__)),
                'input_contents_mtimes_git_status_unchanged': before == after,
                'source_scripts_not_executed': not before['sentinel_paths'] and not after['sentinel_paths'],
                'reports': compact, 'model_requests': 0, 'training': False, 'network': False, 'browser': False,
                'interpretation': 'False invariants in baseline are retained defect observations, not a driver crash or research samples.'}
            if all(case['name'] in compact for case in fixture['cases']):
                summary['invariants'] = invariants(compact, fixture)
            write_json(out / 'summary.json', summary)
            write_json(out / 'manifest.json', {'algorithm': 'sha256', 'files': {
                str(path.relative_to(out)): sha(path) for path in sorted(out.rglob('*'))
                if path.is_file() and path != out / 'manifest.json'}})
        if before != after or after['sentinel_paths']:
            raise RuntimeError('Read-only invariant violated; inputs and outputs retained for inspection.')
    print(json.dumps({'out': str(out), 'inputs': str(inputs), 'reports': len(compact),
                      'inputs_unchanged': True, 'invariants': summary.get('invariants')}, ensure_ascii=False))


if __name__ == '__main__':
    main()
