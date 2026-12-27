"""Build offline, install noneditably, then check outside the source checkout.

Run with a build environment containing pip/setuptools. Output and venv must be
new; no network, optional research dependencies or model execution are used.
"""
import argparse
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--out', type=Path, required=True)
    parser.add_argument('--venv', type=Path, required=True)
    args = parser.parse_args()
    out, venv = args.out.resolve(), args.venv.resolve()
    if out.exists() or venv.exists():
        parser.error('Output and virtual environment must be new')
    out.mkdir(parents=True)
    shutil.copyfile(__file__, out/'install_driver.py')
    commands = []

    def run(argv, cwd):
        argv = list(map(str, argv))
        process = subprocess.run(argv, cwd=cwd, capture_output=True, text=True)
        commands.append({'argv':argv, 'cwd':str(cwd), 'exit':process.returncode,
                         'stdout':process.stdout, 'stderr':process.stderr})
        (out/'commands.json').write_text(json.dumps(commands, ensure_ascii=False, indent=2)+'\n')
        if process.returncode:
            raise RuntimeError('Command failed; full output retained in commands.json: '+process.stderr[-2000:])
        return process.stdout

    with tempfile.TemporaryDirectory(prefix='agentcheck-pr13-install-') as tmp:
        tmp = Path(tmp)
        source = tmp/'source'
        source.mkdir()
        shutil.copytree(ROOT/'agentcheck', source/'agentcheck', ignore=shutil.ignore_patterns('__pycache__'))
        for name in ('pyproject.toml', 'README.md', 'LICENSE'):
            shutil.copyfile(ROOT/name, source/name)
        run([sys.executable, '-m', 'pip', 'wheel', '--no-build-isolation', '--no-index', '--no-deps',
             '--wheel-dir', tmp/'wheels', source], tmp)
        run([sys.executable, '-m', 'venv', '--without-pip', venv], tmp)
        wheel = next((tmp/'wheels').glob('*.whl'))
        shutil.copyfile(wheel, out/wheel.name)
        python = venv/'bin/python'
        run([sys.executable, '-m', 'pip', '--python', python, 'install', '--no-index', '--no-deps', wheel], tmp)
        runtime = json.loads(run([python, '-I', '-c',
            "import agentcheck,importlib.metadata as m,importlib.util as u,json;print(json.dumps("
            "{'path':agentcheck.__file__,'version':m.version('agentcheck'),'absent':"
            "{x:u.find_spec(x) is None for x in ['torch','numpy','agentdojo','tau2','litellm','playwright']}}))"], tmp))
        assert runtime['version'] == '0.3.0a5' and all(runtime['absent'].values())
        run([python, ROOT/'scripts/run_checks.py', '--installed', '--group', 'core', '--report', out/'core.json'], tmp)
        run([python, '-I', '-m', 'agentcheck', 'autoresearch', 'demo', '--out', out/'cli_demo'], tmp)
        run([python, '-I', '-m', 'agentcheck', 'autoresearch', 'report', ROOT/'examples/autoresearch/history', '--out', out/'cli_history'], tmp)
        demo = json.loads((out/'cli_demo/report.json').read_text())
        history = json.loads((out/'cli_history/report.json').read_text())
        assert demo['source_kind'] == 'synthetic_demo' and demo['summary']['verified_count'] == 3
        assert history['summary']['recommended_run_id'] is None and all(r['verified_bpb'] is None for r in history['records'])
        for directory, result in [('cli_demo', demo), ('cli_history', history)]:
            assert (out/directory/'agent-task.txt').read_text() == result['summary']['copy_to_agent']
        run([python, '-I', '-m', 'agentcheck', 'calendar'], tmp)
        for command in ('stress', 'explain', 'regress'):
            run([python, '-I', '-m', 'agentcheck', command, '--help'], tmp)
        result = {'passed':True, 'runtime':runtime,
                  'wheel_sha256':hashlib.sha256(wheel.read_bytes()).hexdigest(),
                  'core_report':'core.json', 'two_cli_entries_outside_source':True,
                  'complete_task_files':True, 'old_calendar_and_reward_entrypoints':True,
                  'model_requests':0, 'gpu_training':False, 'actual_training':False,
                  'real_user_history':0, 'human_trials':0,
                  'scope':'Offline noneditable installation and developer checks; no user or model evidence.'}
        (out/'installation.json').write_text(json.dumps(result, ensure_ascii=False, indent=2)+'\n')
        print(json.dumps(result, ensure_ascii=False))


if __name__ == '__main__':
    main()
