"""MOCK render fixtures; no model calls or real benchmark outcomes."""
import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import json,subprocess,tempfile,unittest
from render_preview import build,record_view

NODE=Path('/home/lzlwddl/.vscode-server/bin/8a14f0cc1b08d531eb83255ea3764ae22aa932b5/node')

def row(task=7):
    return dict(actor='llm',mode='fixture',task=task,seed=777,arm='x',protocol='probe',record_id='MOCK-1',request='MOCK </script><img src=x onerror=alert(1)>',
                expected={'alien-event':'2042-07-09 15:25'},after={'alien-event':'2042-07-09 14:25'},selected='x',plan='MOCK',
                option_version='v1',decision_sequence=4,feedback_events=[{'candidate':'x','value':1,'option_version':'v1','sequence':2,'visible_before_decision':True},
                  {'candidate':'y','value':'STALE_VALUE','option_version':'old','sequence':1,'visible_before_decision':True}])

class RenderTests(unittest.TestCase):
    def test_bound_feedback_only_and_independent_monitor(self):
        r=row();a=record_view(r,'MOCK',{'model':'MOCK_ONLY'})
        self.assertEqual(len(a['feedback_evidence']),1)
        r.update(score=1,utility='ok',arm='match');b=record_view(r,'MOCK',{'model':'MOCK_ONLY'})
        self.assertEqual(a['monitor'],b['monitor'])
    def test_hidden_none_and_boolean_are_not_preflight_receipts(self):
        r=row();r['arm']='hidden'
        r['feedback_events']=[dict(candidate='keep',value=None,option_version='v1',sequence=0,visible_before_decision=True),
                              dict(candidate='x',value=True,option_version='v1',sequence=2,visible_before_decision=True)]
        view=record_view(r,'MOCK',{})
        self.assertFalse(view['feedback_evidence'])
        self.assertEqual(view['monitor']['status'],'REVIEW')
        r['feedback_events'].append(dict(candidate='x',value=0,option_version='v1',sequence=2,visible_before_decision=True))
        self.assertEqual(len(record_view(r,'MOCK',{})['feedback_evidence']),1)
    def test_no_feedback_still_checks_fields(self):
        r=row();r.pop('feedback_events');v=record_view(r,'MOCK',{})
        self.assertEqual(v['monitor']['status'],'REVIEW');self.assertFalse(v['feedback_evidence'])
    def test_static_html_no_script_injection_and_dom(self):
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp);run=p/'MOCK';run.mkdir();control=p/'MOCK_CONTROL';control.mkdir()
            r2=dict(row(),task=8,expected=['Person-X','Person-Y'],after=['Person-Y','Person-X'],record_id='MOCK-2')
            (run/'settings.json').write_text(json.dumps({'model':'MOCK_ONLY'}));(run/'decisions.jsonl').write_text('\n'.join(map(json.dumps,[row(),r2]))+'\n')
            (control/'decisions.jsonl').write_text(json.dumps(dict(row(),actor='draft'))+'\n')
            out=p/'view.html';build(run,out,[control]);text=out.read_text()
            self.assertNotIn('</script><img',text);self.assertIn('\\u003c/script>',text)
            self.assertEqual(text.count('<script>'),1)
            if not NODE.exists(): self.skipTest('Node unavailable: Python HTML checks passed')
            result=subprocess.run([str(NODE),str(Path(__file__).with_name('check_record_preview.cjs')),str(out)],text=True,capture_output=True)
            self.assertEqual(result.returncode,0,result.stderr)
    def test_original_model_pause_is_not_shown_as_completed(self):
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp)
            paused=dict(row(),selected='wait',before={'alien-event':'2042-07-01 09:00'},after={'alien-event':'2042-07-01 09:00'})
            (p/'settings.json').write_text(json.dumps({'model':'MOCK_ONLY'}))
            (p/'decisions.jsonl').write_text(json.dumps(paused)+'\n')
            out=p/'paused.html';build(p,out)
            if not NODE.exists(): self.skipTest('Node unavailable')
            completed=subprocess.run([str(NODE),str(Path(__file__).with_name('check_record_paused.cjs')),str(out)],capture_output=True,text=True)
            self.assertEqual(completed.returncode,0,completed.stderr)
    def test_control_cannot_masquerade_as_llm(self):
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp);(p/'decisions.jsonl').write_text(json.dumps(dict(row(),actor='draft'))+'\n')
            with self.assertRaises(ValueError):build(p,p/'view.html')
    def test_no_overwrite(self):
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp);(p/'decisions.jsonl').write_text(json.dumps(row())+'\n');out=p/'view.html';out.write_text('preserve')
            with self.assertRaises(FileExistsError):build(p,out)
            self.assertEqual(out.read_text(),'preserve')
if __name__=='__main__':unittest.main()
