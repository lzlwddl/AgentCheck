from pathlib import Path
import json,subprocess
root=Path('/home/lzlwddl/AOS_research/AgentCheck');out=root/'reviews/repository_cli_final_20261226';out.mkdir(exist_ok=False);help_dir=out/'help';help_dir.mkdir()
commands=['inventory','run','audit','replay','serve','behavior','rescore','adjudicate','calendar','calendar-demo','calendar-experiment']
rows=[]
for label,venv in [('baseline','.venv-p1d-check-final'),('refactored','.venv-repository-check')]:
 py=root/venv/'bin/python'
 for command in commands:
  p=subprocess.run([str(py),'-I','-m','agentcheck',command,'--help'],cwd='/tmp',capture_output=True,text=True)
  assert p.returncode==0,(label,command,p.stderr)
  (help_dir/(label+'-'+command+'.txt')).write_text(p.stdout+p.stderr)
  rows.append({'package':label,'command':command,'exit':p.returncode})
code="""
import io,contextlib,json,sys
from pathlib import Path
from unittest.mock import patch
from agentcheck.cli import main
import agentcheck.cli as entry
checks=[]
def invoke(argv):
 with contextlib.redirect_stdout(io.StringIO()),contextlib.redirect_stderr(io.StringIO()):
  try:main(argv)
  except SystemExit as e:return e.code
 return 0
with patch('agentcheck.cli.run' if hasattr(entry,'run') else 'agentcheck.runner.run',return_value={'overall':{},'integration_failures':['fixture_failure']}):
 import tempfile
 with tempfile.TemporaryDirectory() as tmp:
  p=Path(tmp)/'config.json';p.write_text('{}')
  checks.append(['run_integration_failure',invoke(['run','--config',str(p),'--out',str(Path(tmp)/'new')])])
with patch('agentcheck.cli.replay_case' if hasattr(entry,'replay_case') else 'agentcheck.runner.replay_case',return_value={'passed':False}):
 checks.append(['replay_mismatch',invoke(['replay','unused','--case','fixture'])])
checks.append(['calendar_mutually_exclusive_args',invoke(['calendar','--scenario','drifted','--flow','B'])])
checks.append(['unknown_command',invoke(['not-a-command'])])
assert checks==[['run_integration_failure',2],['replay_mismatch',1],['calendar_mutually_exclusive_args',2],['unknown_command',2]],checks
print(json.dumps(checks))
"""
for label,venv in [('baseline','.venv-p1d-check-final'),('refactored','.venv-repository-check')]:
 p=subprocess.run([str(root/venv/'bin/python'),'-I','-c',code],cwd='/tmp',text=True,capture_output=True,check=True)
 rows.append({'package':label,'mocked_dispatch_exit_checks':json.loads(p.stdout)})
# Fresh current process explicitly records the lazy import boundary.
code="""
import contextlib,io,json,sys
from agentcheck.cli import main
with contextlib.redirect_stdout(io.StringIO()) as out:main(['calendar','--scenario','drifted'])
modules=sorted(k for k in sys.modules if k.startswith('agentcheck.'))
assert not set(['agentcheck.runner','agentcheck.mutations','agentcheck.metrics','agentcheck.behavior','agentcheck.calendar_experiment'])&set(modules)
from agentcheck.calendar_check import _instant
from agentcheck._calendar.rules import _instant as new_instant
assert _instant is new_instant
print(json.dumps({'verdict':json.loads(out.getvalue())['result']['verdict'],'loaded_modules':modules,'instant_compatibility_alias':True}))
"""
p=subprocess.run([str(root/'.venv-repository-check/bin/python'),'-I','-c',code],cwd='/tmp',text=True,capture_output=True,check=True)
result={'help_checks':rows,'lazy_calendar':json.loads(p.stdout),'note':'Help wording/order intentionally changed; command flags and behavior preserved. Dispatch checks use explicit mocks, not benchmark/model execution.'}
(out/'cli_checks.json').write_text(json.dumps(result,indent=2)+'\n');print('11 subcommand helps opened for both builds; exits and lazy boundary verified')
