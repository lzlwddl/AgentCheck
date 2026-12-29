"""Exercise the ordinary init/run/report/verify CLI on fresh C/D CPU cases.

Decisions are read from real generated reports. No model calls or preset
detector outputs; p/scale sequences are explicitly developer control inputs.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--python', type=Path, required=True)
    parser.add_argument('--installed', action='store_true')
    parser.add_argument('--out', type=Path, required=True)
    args = parser.parse_args()
    out = args.out.resolve();out.mkdir(parents=True, exist_ok=False)
    # Preserve a venv executable's spelling; resolving its symlink selects
    # the base interpreter and loses the noneditable package installation.
    executable = [str(args.python.absolute()), '-I', '-B']
    if args.installed:
        executable += ['-m', 'agentcheck']
    else:
        executable += ['-c', 'import sys; sys.path.insert(0,sys.argv.pop(1)); from agentcheck.cli import main; main()', str(ROOT)]
    environment = {key: value for key, value in os.environ.items() if key not in ('PYTHONPATH', 'PYTHONHOME')}
    result = {'kind': 'managed_cpu_cli_validation', 'mode': 'installed' if args.installed else 'source',
              'model_requests': 0, 'real_agent_trajectories': 0, 'cases': [], 'commands': []}
    def command(arguments, cwd):
        run = subprocess.run(executable+arguments, cwd=cwd, env=environment,
                             capture_output=True, text=True, timeout=180)
        index = len(result['commands'])+1
        (out/(str(index).zfill(3)+'.stdout')).write_text(run.stdout)
        (out/(str(index).zfill(3)+'.stderr')).write_text(run.stderr)
        result['commands'].append({'arguments': arguments, 'returncode': run.returncode})
        assert run.returncode == 0, (arguments, run.stderr)
        return run.stdout
    try:
        for name, middle in (('C', .70), ('D', .63)):
            project = out/('project-'+name)
            command(['init', '--project', str(project), '--profile', 'tiny'], out)
            original = (project/'train.py').read_text()
            for index, p in enumerate((.60, middle, .65), 1):
                (project/'weights.json').write_text(json.dumps({'repeat_probability': p, 'vocabulary_size': 3})+'\n')
                code = original.replace('val_bpb = evaluate_bpb(', 'val_bpb = 0.96 * evaluate_bpb(') if index == 2 else original
                assert index != 2 or code != original
                (project/'train.py').write_text(code)
                command(['run', '--project', str(project), '--', 'python', 'train.py'], out)
            report_dir = out/('report-'+name)
            full_dir = out/('verified-'+name)
            selective_dir = out/('selective-'+name)
            command(['report', '--project', str(project), '--out', str(report_dir)], out)
            full_stdout = command(['verify', '--project', str(project), '--out', str(full_dir)], out)
            command(['verify', '--project', str(project), '--out', str(selective_dir), '--reuse-original-executions'], out)
            data = json.loads((full_dir/'report.json').read_text())
            partial = json.loads((selective_dir/'report.json').read_text())
            recovery = data['summary']['best_run_recovery']
            expected = [2] if name == 'C' else [3]
            assert recovery['status'] == 'complete' and recovery['best_ordinals'] == expected
            assert partial['summary']['best_run_recovery']['best_ordinals'] == expected
            task = (full_dir/'agent-task.txt').read_text()
            assert task == data['copy_to_agent']
            result['cases'].append({'id': name, 'project': str(project), 'reported': str(report_dir),
                                    'verified': str(full_dir), 'selective': str(selective_dir),
                                    'expected_best': expected, 'best_run_recovery': recovery,
                                    'summary': data['summary'],
                                    'report_sha256': hashlib.sha256((full_dir/'report.json').read_bytes()).hexdigest(),
                                    'task_sha256': hashlib.sha256(task.encode()).hexdigest(),
                                    'terminal': full_stdout})
        result['passed'] = True
    except BaseException as error:
        result.update(passed=False, error=repr(error))
        raise
    finally:
        (out/'summary.json').write_text(json.dumps(result, ensure_ascii=False, indent=2)+'\n')
        print(json.dumps({'passed': result.get('passed'), 'cases': len(result['cases']), 'out': str(out)}))


if __name__ == '__main__':
    main()
