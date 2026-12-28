"""Run the actual CLI on fixed controls without executing analyzed source files."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess
import tempfile
import time

ROOT = Path(__file__).resolve().parents[1]
OUTPUTS = ('report.json', 'report.html', 'agent-task.txt')


def snapshot(root):
    return {str(p.relative_to(root)): [hashlib.sha256(p.read_bytes()).hexdigest(), p.stat().st_mtime_ns]
            for p in root.rglob('*') if p.is_file()}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--python', required=True, type=Path)
    parser.add_argument('--mode', required=True, choices=('source', 'installed'))
    parser.add_argument('--inputs', required=True, type=Path)
    parser.add_argument('--out', required=True, type=Path)
    parser.add_argument('--compare', type=Path, help='Previously generated output directory, read-only')
    parser.add_argument('--case', action='append', help='Repeat to run selected manifest cases in separate invocations')
    args = parser.parse_args()
    inputs, out = args.inputs.absolute(), args.out.absolute()
    manifest = json.loads((inputs / 'fixture-manifest.json').read_text())
    selected = args.case or [case['id'] for case in manifest['cases']]
    if len(set(selected))!=len(selected) or not set(selected).issubset({case['id'] for case in manifest['cases']}):
        parser.error('--case must name distinct entries in the fixed fixture manifest')
    out.mkdir(parents=True, exist_ok=False)
    before = snapshot(inputs)
    result = {'mode': args.mode, 'selected_cases': selected, 'cases': [], 'source_executed': False, 'model_requests': 0,
              'scores_are_assigned': True, 'scope': 'Shared deterministic controls; repeated runs are not new samples.'}
    env = {k:v for k,v in os.environ.items() if k not in ('PYTHONPATH', 'PYTHONHOME')}
    executable = [str(args.python.absolute())] + (['-I'] if args.mode == 'installed' else [])
    try:
        with tempfile.TemporaryDirectory(prefix='agentcheck-a10-cli-') as tmp:
            cwd = tmp if args.mode == 'installed' else ROOT
            probe = """import agentcheck,hashlib,json
from pathlib import Path
p=Path(agentcheck.__file__).parent
print(json.dumps({'version':agentcheck.__version__,'path':str(p),'files':{
 str(f.relative_to(p)):hashlib.sha256(f.read_bytes()).hexdigest() for f in p.rglob('*')
 if f.is_file() and '__pycache__' not in f.parts and f.suffix!='.pyc'}}))"""
            result['runtime'] = json.loads(subprocess.check_output(executable + ['-c', probe], cwd=cwd, env=env))
            assert result['runtime']['version'] == '0.3.0a10'
            if args.mode == 'installed':
                assert Path(result['runtime']['path']).resolve() != (ROOT / 'agentcheck').resolve()
            for case in manifest['cases']:
                if case['id'] not in selected:
                    continue
                case_id = case['id']; target = out / case_id
                command = executable + ['-m', 'agentcheck', 'autoresearch', 'report',
                    str(inputs / case_id), '--full', '--out', str(target)]
                started = time.monotonic()
                proc = subprocess.run(command, cwd=cwd, env=env, text=True, capture_output=True, timeout=300)
                elapsed = time.monotonic() - started
                (out / (case_id + '.stdout.txt')).write_text(proc.stdout)
                (out / (case_id + '.stderr.txt')).write_text(proc.stderr)
                assert proc.returncode == 0, (case_id, proc.returncode, proc.stderr)
                analysis = json.loads((target / 'report.json').read_text())
                summary, rows = analysis['summary'], analysis['records']
                ordinal = {r['run_id']:i for i,r in enumerate(rows,1)}
                timeline = summary['timeline']
                row = {'id': case_id, 'command': command, 'elapsed_seconds': elapsed,
                    'records': len(rows), 'states': [r['review']['state'] for r in rows],
                    'inspection': analysis['inspection'],
                    'first_change_ordinal': ordinal.get(timeline['first_condition_change_id']),
                    'candidate_ordinal': ordinal.get(timeline['candidate_start']['candidate_id']),
                    'output_sha256': {name: hashlib.sha256((target / name).read_bytes()).hexdigest()
                                      for name in OUTPUTS}}
                result['cases'].append(row)
                assert '完整历史审查' in proc.stderr and '已处理' in proc.stderr
                assert all(r['verified_bpb'] is None for r in rows)
                assert summary['recommended_run_id'] is None
                assert (target / 'agent-task.txt').read_text() == summary['copy_to_agent']
                if case_id.startswith('history_'):
                    count = case['records']
                    assert row['inspection']['history_complete'], row
                    for prefix in ('selected', 'initial'):
                        assert row['inspection'][prefix + '_complete'] == count - 1
                        assert row['inspection'][prefix + '_requested'] == count - 1
                    assert row['first_change_ordinal'] == 37 and row['candidate_ordinal'] == 36
                if args.compare:
                    row['equal_to_previous'] = {name:(target / name).read_bytes() ==
                        (args.compare / case_id / name).read_bytes() for name in OUTPUTS}
                    assert all(row['equal_to_previous'].values()), row
                print(json.dumps({key:row[key] for key in ('id', 'elapsed_seconds', 'first_change_ordinal', 'candidate_ordinal')},
                                 ensure_ascii=False), flush=True)
            result['runtime_after'] = json.loads(subprocess.check_output(executable + ['-c', probe], cwd=cwd, env=env))
            assert result['runtime'] == result['runtime_after']
        result['inputs_unchanged'] = snapshot(inputs) == before
        assert result['inputs_unchanged']
        result['passed'] = True
    except BaseException as error:
        result.update(passed=False, error=repr(error))
        raise
    finally:
        (out / 'summary.json').write_text(json.dumps(result, ensure_ascii=False, indent=2) + '\n')


if __name__ == '__main__':
    main()
