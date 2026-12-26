from pathlib import Path
import subprocess,sys,tempfile,shutil,json,hashlib,time
root=Path('/home/lzlwddl/AOS_research/AgentCheck');out=root/'reviews/repository_install_20261226';out.mkdir(exist_ok=False)
venv=root/'.venv-repository-check';assert not venv.exists()
commands=[];start=time.monotonic()
def run(argv,cwd):
 p=subprocess.run(list(map(str,argv)),cwd=cwd,capture_output=True,text=True)
 row={'argv':list(map(str,argv)),'cwd':str(cwd),'exit':p.returncode,'stdout':p.stdout,'stderr':p.stderr};commands.append(row)
 (out/'commands.json').write_text(json.dumps(commands,ensure_ascii=False,indent=2)+'\n')
 if p.returncode:raise RuntimeError(p.stderr[-2000:])
 return p.stdout
with tempfile.TemporaryDirectory(prefix='p1d-install-') as temp:
 temp=Path(temp);source=temp/'source';source.mkdir()
 shutil.copytree(root/'agentcheck',source/'agentcheck',ignore=shutil.ignore_patterns('__pycache__'))
 for name in ['pyproject.toml','README.md','LICENSE']:shutil.copyfile(root/name,source/name)
 run([sys.executable,'-m','pip','wheel','--no-build-isolation','--no-index','--no-deps','--wheel-dir',temp/'wheels',source],temp)
 run([root/'.venv-common/bin/python','-m','venv','--without-pip',venv],temp)
 wheel=next((temp/'wheels').glob('*.whl'));wheel_hash=hashlib.sha256(wheel.read_bytes()).hexdigest()
 run([sys.executable,'-m','pip','--python',venv/'bin/python','install','--no-index','--no-deps',wheel],temp)
 runtime=json.loads(run([venv/'bin/python','-I','-c',"import agentcheck,importlib.metadata as m,importlib.util as u,json;print(json.dumps({'path':agentcheck.__file__,'version':m.version('agentcheck'),'absent':{x:u.find_spec(x) is None for x in ['agentdojo','tau2','litellm','pydantic','playwright']}}))"],temp))
 assert runtime['version']=='0.2.0a4' and all(runtime['absent'].values())
 independent=venv/'independent_host';shutil.copytree(root/'examples/appointment_assistant',independent,ignore=shutil.ignore_patterns('__pycache__'))
 log=run([venv/'bin/python','-m','unittest','discover','-s','tests','-v'],independent)
 # unittest writes to stderr: keep the exact raw stream separately.
 (out/'independent_tests.log').write_text(commands[-1]['stdout']+commands[-1]['stderr'])
 run([venv/'bin/python',independent/'integration_example.py'],temp)
 source_hashes={str(p.relative_to(root)):hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted((root/'agentcheck').rglob('*')) if p.is_file() and '__pycache__' not in p.parts}
 source_hashes['pyproject.toml']=hashlib.sha256((root/'pyproject.toml').read_bytes()).hexdigest()
 result={'passed':True,'runtime':runtime,'wheel_sha256':wheel_hash,'source_sha256':source_hashes,'independent_host_copy':str(independent),'independent_tests':18,'automatic_install_seconds':time.monotonic()-start,'human_integration_seconds':None,'new_model_calls':0,'real_writes':0,'scope':'Automated offline installation and authored independent-host checks, not third-party adoption.'}
 (out/'installation.json').write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n')
 print(json.dumps({'passed':True,'runtime':runtime,'independent_tests':18}))
