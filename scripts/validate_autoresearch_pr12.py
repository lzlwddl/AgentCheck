"""Run PR1.2 reports on the preserved supplied developer fixtures, offline.

Use --python for a noneditable installation; --source-root is an explicit source
check override. Both run -I outside the checkout. Inputs are only read, never
recreated. Collection success is distinct from semantic regression observations.
"""
import argparse
from collections import Counter
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile


ROOT = Path(__file__).resolve().parents[1]
CASES = ('unseen', 'spans', 'indirect', 'partial', 'precision', 'ties', 'nogit100')


def write_json(path, data):
    Path(path).write_text(json.dumps(data, ensure_ascii=False, indent=2, sort_keys=True,
                                    allow_nan=False) + '\n', encoding='utf8')


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def environment():
    env = {key: value for key, value in os.environ.items()
           if not key.startswith('GIT_') and key not in ('PYTHONPATH', 'PYTHONHOME')}
    env.update(GIT_CONFIG_NOSYSTEM='1', GIT_CONFIG_GLOBAL=os.devnull, GIT_OPTIONAL_LOCKS='0',
               GIT_TERMINAL_PROMPT='0')
    return env


def snapshot(root):
    files = {}
    for path in sorted(root.rglob('*')):
        if path.is_symlink():
            raise ValueError('Preserved diagnostic fixtures must not contain symlinks.')
        if path.is_file():
            metadata = path.stat()
            files[str(path.relative_to(root))] = {'sha256': sha(path), 'mtime_ns': metadata.st_mtime_ns,
                                                  'size': metadata.st_size}
    git = {}
    for directory in sorted(root.glob('*-input/.git')):
        command = ['git', '--no-optional-locks', '-c', 'maintenance.auto=false', '-c', 'gc.auto=0',
                   '-c', 'core.fsmonitor=false', '-c', 'core.hooksPath=/dev/null',
                   '-C', str(directory.parent), 'status', '--porcelain=v1', '--untracked-files=all']
        git[str(directory.parent.relative_to(root))] = subprocess.check_output(
            command, env=environment(), text=True, timeout=30)
    return {'files': files, 'git_status': git}


def invoke(python, arguments, cwd, source_root=None):
    if source_root:
        prefix = ('import runpy,sys;sys.path.insert(0,sys.argv.pop(1));'
                  'sys.argv=["agentcheck",*sys.argv[1:]];runpy.run_module("agentcheck",run_name="__main__")')
        command = [str(python), '-I', '-c', prefix, str(source_root), *arguments]
    else:
        command = [str(python), '-I', '-m', 'agentcheck', *arguments]
    run = subprocess.run(command, cwd=cwd, env=environment(), capture_output=True, text=True, timeout=180)
    return {'command': command, 'cwd': str(cwd), 'exit_code': run.returncode,
            'stdout': run.stdout, 'stderr': run.stderr}


def probe(python, cwd, source_root):
    code = ('import agentcheck,hashlib,json;from pathlib import Path;root=Path(agentcheck.__file__).parent;'
            'print(json.dumps({"version":agentcheck.__version__,"package":str(root),"source_sha256":'
            '{str(p.relative_to(root)):hashlib.sha256(p.read_bytes()).hexdigest() '
            'for p in sorted((root/"autoresearch").rglob("*.py"))}}))')
    prefix = 'import sys;sys.path.insert(0,sys.argv[1]);' if source_root else ''
    command = [str(python), '-I', '-c', prefix + code, *([str(source_root)] if source_root else [])]
    run = subprocess.run(command, cwd=cwd, env=environment(), text=True, capture_output=True, timeout=30, check=True)
    runtime = json.loads(run.stdout)
    if not source_root and Path(runtime['package']).is_relative_to(ROOT / 'agentcheck'):
        raise ValueError('Installed check resolved the checkout; use a noneditable interpreter.')
    return runtime


def observations(name, report, html):
    summary, records = report['summary'], report['records']
    actions = summary.get('review_actions') or []
    best = [row for row in records if row['run_id'] in summary['reported_best_ids']]
    last = records[-1] if records else {}
    info = last.get('git') or {}
    first_location = next((location for action in actions for location in action.get('locations', [])), None)
    facts = [fact for action in actions for fact in action.get('observed_facts', [])]
    gaps = [gap for action in actions for gap in action.get('unchecked_parts', [])]
    y_labels = re.findall(r'<text [^>]*text-anchor="end">([^<]+)</text>', html)
    checks = {'history_remains_unverified': report['source_kind'] != 'history_review' or (
        summary['recommended_run_id'] is None and all(row.get('verified_bpb') is None
        and row.get('verification') == 'not_run' for row in records))}
    if name == 'unseen':
        checks['zero_supported_file_coverage_explicit'] = (info.get('file_coverage') == 'none'
            and info.get('reference_paths_found') == [] and info.get('current_paths_found') == [])
        checks['zero_coverage_action_does_not_claim_no_change'] = (
            any(word in summary['next_action'] for word in ('未找到', '未命中', '无支持'))
            and any(word in summary['next_action'] for word in ('无法判断', '不能判断', '尚不能判断')))
    elif name == 'spans':
        checks['first_metric_location_is_actual_fifth_line'] = bool(first_location and
            first_location.get('path') == 'train.py' and first_location.get('current_lines') == [5, 5])
    elif name == 'partial':
        checks['known_fact_and_gap_both_retained'] = (any(item.get('path') == 'prepare.py' for item in facts)
            and any(item.get('path') == 'train.py' for item in gaps))
        checks['action_mentions_known_file_and_unchecked_file'] = all(
            path in summary['next_action'] for path in ('prepare.py', 'train.py'))
    elif name == 'indirect':
        checks['training_change_not_described_as_no_change'] = ('train.py' in summary['next_action']
            and '未见已识别的评测相关变化' not in summary['next_action']
            and '未发生变化' not in summary['next_action'])
    elif name == 'precision':
        checks['five_distinct_axis_labels'] = len(y_labels) == len(set(y_labels)) == 5
    elif name == 'demo':
        checks['demo_not_dominated_by_inapplicable_git_warnings'] = not any(
            item['code'].startswith('git_') for item in report['findings'])
        checks['measured_demo_still_reverses_ranking'] = (summary['reported_best_ids'] != summary['verified_best_ids']
            and summary['verified_count'] == summary['valid_keep_count'] == 3)
    return {'source_kind': report['source_kind'], 'input_digest': report['input_digest'],
        'summary': summary, 'record_count': len(records), 'best_records': best,
        'last_git': info, 'first_location': first_location, 'observed_facts': facts,
        'unchecked_parts': gaps, 'findings': dict(Counter(item['code'] for item in report['findings'])),
        'axis_labels': y_labels, 'checks': checks,
        'recorded_values': [row['reported_bpb'] for row in records],
        'scope': 'Supplied self-created developer fixtures, not real experiment history or user evidence.'}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--python', type=Path, required=True)
    parser.add_argument('--inputs', type=Path, required=True, help='Preserved supplied_baseline containing the seven *-input directories.')
    parser.add_argument('--out', type=Path, required=True)
    parser.add_argument('--source-root', type=Path, help='Explicit source-code validation only; default requires a noneditable installation.')
    parser.add_argument('--baseline', action='store_true', help='Collect expected old defects without failing their checks.')
    args = parser.parse_args()
    python, inputs, out = (path.expanduser().absolute() for path in (args.python, args.inputs, args.out))
    source = args.source_root.expanduser().absolute() if args.source_root else None
    if out.exists() or out.is_relative_to(inputs) or inputs.is_relative_to(out):
        parser.error('Use a NEW output directory separate from preserved inputs.')
    for name in CASES:
        if not (inputs / (name + '-input') / 'results.tsv').is_file():
            parser.error('Missing preserved fixture: ' + name)
    before = snapshot(inputs)
    out.mkdir(parents=True, exist_ok=False)
    shutil.copy2(__file__, out / 'driver.py')
    write_json(out / 'inputs_before.json', before)
    commands, collected = [], {}
    try:
        with tempfile.TemporaryDirectory(prefix='agentcheck-pr12-outside-') as temporary:
            cwd = Path(temporary)
            runtime = probe(python, cwd, source)
            write_json(out / 'runtime.json', {'python': str(python), 'mode': 'source' if source else 'installed',
                                              'runtime': runtime, 'driver_sha256': sha(__file__)})
            for name in (*CASES, 'demo'):
                destination = out / name
                arguments = ['autoresearch', 'demo', '--out', str(destination)] if name == 'demo' else [
                    'autoresearch', 'report', str(inputs / (name + '-input')), '--out', str(destination)]
                command = invoke(python, arguments, cwd, source)
                command['case'] = name
                commands.append(command)
                if command['exit_code']:
                    raise RuntimeError('CLI failed: ' + name + '\n' + command['stderr'])
                report = json.loads((destination / 'report.json').read_text(encoding='utf8'))
                html = (destination / 'report.html').read_text(encoding='utf8')
                collected[name] = observations(name, report, html)
                collected[name]['checks']['cli_primary_action_matches_json'] = report['summary']['next_action'] in command['stdout']
    finally:
        after = snapshot(inputs)
        write_json(out / 'inputs_after.json', after)
        write_json(out / 'commands.json', commands)
        checks = [value for case in collected.values() for value in case['checks'].values()]
        summary = {'baseline': args.baseline, 'mode': 'source' if source else 'installed',
            'inputs': str(inputs), 'reports': collected, 'collected_reports': len(collected),
            'input_contents_mtimes_git_status_unchanged': before == after,
            'semantic_checks_all_pass': all(checks), 'driver_sha256': sha(__file__),
            'real_users': 0, 'real_histories': 0, 'model_requests': 0, 'training': False,
            'scope': 'Offline developer diagnosis; baseline false checks are retained expected defects.'}
        write_json(out / 'summary.json', summary)
        write_json(out / 'manifest.json', {'algorithm': 'sha256', 'files': {
            str(path.relative_to(out)): sha(path) for path in sorted(out.rglob('*'))
            if path.is_file() and path != out / 'manifest.json'}})
    print(json.dumps({'out': str(out), 'reports': len(collected), 'inputs_unchanged': before == after,
        'failed_checks': {name: [key for key, value in item['checks'].items() if not value]
                          for name, item in collected.items() if not all(item['checks'].values())}}, ensure_ascii=False))
    if before != after or len(collected) != len(CASES) + 1 or (not args.baseline and not all(checks)):
        raise SystemExit(1)


if __name__ == '__main__':
    main()
