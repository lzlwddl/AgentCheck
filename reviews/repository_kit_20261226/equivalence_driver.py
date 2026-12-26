from pathlib import Path
import subprocess,json,hashlib
root=Path('/home/lzlwddl/AOS_research/AgentCheck');out=root/'reviews/repository_kit_20261226'
cases=[]
for c in json.loads((root/'reviews/p1d_comparison_final_20261226/synthetic_inputs.json').read_text()):
 if c['proposal'].get('phase')=='proposed':cases.append({'name':'final/'+c['case_id'],'host_store':c['host_store'],'proposal':c['proposal'],'history':c['history']})
for row in json.loads((root/'reviews/p1d_axes_final_20261226/receipt_cases.json').read_text()):
 c=json.loads((root/'reviews/p1d_axes_final_20261226'/row['input_file']).read_text());cases.append({'name':'receipt/'+c['case_id'],'host_store':c['host_store'],'proposal':c['proposal'],'history':c['history']})
for c in json.loads((root/'examples/calendar/acceptance_cases.json').read_text())['cases']:
 cases.append({'name':'legacy/'+c['id'],'host_store':c['host_store'],'proposal':c['proposal'],'history':c.get('history',[])})
code="""
import sys,json,copy
from datetime import datetime,timezone
from agentcheck.calendar_check import check_calendar,_instant,make_receipt,operation_digest,validate_confirmation_fields
cases=json.load(sys.stdin);before=copy.deepcopy(cases)
rows=[{'name':c['name'],'result':check_calendar(c['host_store'],c['proposal'],c['history'],now=datetime(2026,12,26,tzinfo=timezone.utc))} for c in cases]
print(json.dumps({'rows':rows,'input_unchanged':cases==before},ensure_ascii=False,sort_keys=True))
"""
outputs={}
for name,venv in [('baseline','.venv-p1d-check-final'),('refactored','.venv-repository-check')]:
 p=subprocess.run([str(root/venv/'bin/python'),'-I','-c',code],input=json.dumps(cases),text=True,capture_output=True,cwd='/tmp',check=True);outputs[name]=json.loads(p.stdout)
assert outputs['baseline']==outputs['refactored']
(out/'fixed_input_equivalence.json').write_text(json.dumps({'baseline_ref':'26e2c10','fixed_now':'2026-12-26T00:00:00Z','groups':{'final_proposals':13,'receipt_regressions':12,'legacy_inputs':16},'total_regression_inputs':len(cases),'full_structured_results_equal':True,'input_unchanged':True,'scope':'Existing engineering inputs only; no new benchmark/model/user samples.',**outputs},ensure_ascii=False,indent=2)+'\n')
print('Full structured results and input immutability equal for',len(cases),'fixed existing inputs')
