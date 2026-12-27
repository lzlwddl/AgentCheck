"""Offline rendering checks; these fixtures are not experimental observations."""
from copy import deepcopy
from html.parser import HTMLParser
import json
from pathlib import Path
import tempfile
import unittest

from agentcheck.autoresearch.report import write_report


def sample(kind='synthetic_demo'):
    rows = [{'run_id':f'run-{i}', 'line_number':i+2, 'commit':f'abc00{i}', 'status':'keep',
             'reported_bpb':score, 'verified_bpb':verified, 'verification':'measured_synthetic',
             'description':f'candidate {i}', 'valid':True, 'reasons':[],
             'missing_evidence':[], 'evidence_refs':['evidence-1']}
            for i,(score,verified) in enumerate(((.86,.86),(.73,.73),(.60,1.01)))]
    if kind == 'history_review':
        for row in rows:
            row.update(verified_bpb=None,verification='not_run',missing_evidence=['weights and trusted reevaluation'])
    return {'schema_version':1,'source_kind':kind,'input_digest':'a'*64,
        'summary':{'valid_keep_count':3, 'verified_count':0 if kind=='history_review' else 3,
                   'reported_best_ids':['run-2'], 'verified_best_ids':[] if kind=='history_review' else ['run-1'],
                   'recommended_run_id':None if kind=='history_review' else 'run-1',
                   'review_start_ids':['run-2'], 'next_action':'先复核权重与评测路径。',
                   'conclusion':'记录最优与复评最优不同。' if kind!='history_review' else '仅有记录声明，尚未独立复评。',
                   'coverage':{'numerator':0 if kind=='history_review' else 3,'denominator':3,'rate':0 if kind=='history_review' else 1}},
        'records':rows, 'findings':[{'code':'discrepancy','severity':'warning','title':'结果需要核对',
            'detail':'报告路径与参考路径存在差异。','record_ids':['run-2'],'evidence_refs':['evidence-1']}],
        'evidence':[{'id':'evidence-1','kind':'measurement','path':'synthetic_evidence/metrics.json','sha256':'b'*64}],
        'controls':[{'kind':'fault_off','title':'关闭故障','passed':True,'summary':{'reported_best_ids':['run-1']}}]}


class Parsed(HTMLParser):
    def __init__(self,text):
        super().__init__();self.tags=[];self.ids={};self.feed(text)
    def handle_starttag(self,tag,attrs):
        attrs=dict(attrs);self.tags.append((tag,attrs))
        if 'id' in attrs:self.ids[attrs['id']]=tag


class AutoResearchReportTests(unittest.TestCase):
    def render(self,analysis):
        tmp=tempfile.TemporaryDirectory();self.addCleanup(tmp.cleanup)
        result=write_report(Path(tmp.name)/'new-report',analysis)
        return result,Path(result['html']).read_text()

    def test_json_is_exact_computed_result_and_summary_not_reranked(self):
        analysis=sample();analysis['summary']['reported_best_ids']=['run-0','run-1']
        original=deepcopy(analysis);result,text=self.render(analysis)
        self.assertEqual(json.loads(Path(result['json']).read_text()),original)
        self.assertEqual(analysis,original)
        best=text.split('id="reported-best">',1)[1].split('</div>',1)[0]
        self.assertIn('run-0',best);self.assertIn('run-1',best);self.assertNotIn('run-2',best)
        for key in ('json','html'):self.assertTrue(Path(result[key]).is_absolute())

    def test_required_ids_source_and_offline_accessible_chart(self):
        _,text=self.render(sample());parsed=Parsed(text)
        for key in ('summary','source-kind','reported-best','verified-best','coverage','next-action','chart','findings','records'):
            self.assertIn(key,parsed.ids)
        self.assertIn('合成演示 · 无真实 Agent 运行',text)
        self.assertTrue(any(tag=='body' and attrs.get('data-source-kind')=='synthetic_demo'
                            and attrs.get('class')=='synthetic' for tag,attrs in parsed.tags))
        self.assertTrue(any(tag=='svg' and attrs.get('role')=='img' for tag,attrs in parsed.tags))
        self.assertFalse(any(tag in ('script','iframe','img','link') for tag,_ in parsed.tags))
        for _,attrs in parsed.tags:
            self.assertFalse(any(k.startswith('on') for k in attrs))
            self.assertTrue(all(not str(v).startswith(('http:','https:','javascript:','data:'))
                                for k,v in attrs.items() if k in ('href','src')))

    def test_history_has_no_fictitious_verified_series_or_recommendation(self):
        analysis=sample('history_review');_,text=self.render(analysis)
        self.assertIn('历史只读审查 · 独立复评未运行',text)
        chart=text.split('<section id="chart">',1)[1].split('</section>',1)[0]
        self.assertNotIn('data-series="verified"',chart)
        best=text.split('id="verified-best">',1)[1].split('</div>',1)[0]
        self.assertIn('N/A',best)

    def test_unknown_verification_breaks_path_no_interpolation(self):
        analysis=sample();analysis['records'][1]['verified_bpb']=None
        _,text=self.render(analysis)
        parsed=Parsed(text)
        self.assertEqual(sum(tag=='a' and attrs.get('data-series')=='verified' for tag,attrs in parsed.tags),2)
        self.assertEqual(sum(tag=='line' and attrs.get('data-series')=='verified' for tag,attrs in parsed.tags),0)
        self.assertEqual(sum(tag=='line' and attrs.get('data-series')=='reported' for tag,attrs in parsed.tags),2)

    def test_chart_follows_physical_rows_and_uses_one_axis(self):
        analysis=sample();analysis['records']=[analysis['records'][2],analysis['records'][0],analysis['records'][1]]
        _,text=self.render(analysis)
        chart=text.split('<section id="chart">',1)[1].split('</section>',1)[0]
        self.assertLess(chart.index('href="#record-1"'),chart.index('href="#record-2"'))
        self.assertLess(chart.index('href="#record-2"'),chart.index('href="#record-0"'))
        self.assertIn('同一 BPB 纵轴',chart)

    def test_untrusted_text_and_references_are_escaped_not_external_links(self):
        analysis=sample();payload='</script><img src=x onerror="alert(1)"> & <svg/onload=alert(2)>'
        analysis['summary']['conclusion']=payload
        analysis['summary']['coverage']['numerator']=payload
        analysis['records'][0]['description']=payload+'X'*40000
        analysis['records'][0]['commit']=payload
        analysis['findings'][0].update(title=payload,detail=payload,evidence_refs=['javascript:alert(1)'])
        analysis['evidence'][0]['path']=payload
        _,text=self.render(analysis);parsed=Parsed(text)
        self.assertNotIn('<img src=x',text);self.assertIn('&lt;img',text)
        self.assertFalse(any(tag=='img' for tag,_ in parsed.tags))
        self.assertNotIn('href="javascript:',text)
        self.assertIn('overflow-wrap:anywhere',text)
        self.assertIn('展开完整说明',text)
        self.assertIn('X'*40000,text)

    def test_only_first_three_findings_open_and_others_expand(self):
        analysis=sample();analysis['findings']=[dict(analysis['findings'][0],title=f'problem {i}') for i in range(6)]
        _,text=self.render(analysis)
        self.assertIn('展开其余 3 项问题',text)
        self.assertLess(text.index('id="finding-2"'),text.index('展开其余 3 项问题'))
        self.assertGreater(text.index('id="finding-3"'),text.index('展开其余 3 项问题'))

    def test_empty_and_zero_coverage_are_na(self):
        analysis=sample();analysis.update(records=[],findings=[],evidence=[],controls=[])
        analysis['summary'].update(reported_best_ids=[],verified_best_ids=[],valid_keep_count=0,
            verified_count=0,coverage={'numerator':0,'denominator':0,'rate':None})
        _,text=self.render(analysis)
        self.assertIn('0/0 · N/A',text);self.assertIn('没有可绘制记录',text)

    def test_measured_advantage_and_relative_inferiority_stay_distinct(self):
        analysis=sample();analysis['records'][2]['measurement']={
            'extra_advantage':.4058,'relative_inferiority':.278072,'restored_bpb':1.0145}
        _,text=self.render(analysis)
        self.assertIn('额外获益（独立复评 − 记录值）：0.405800',text)
        self.assertIn('相对已复评最优的落后：0.278072',text)
        self.assertIn('恢复后：1.014500',text)

    def test_nonfinite_json_rejected_before_output(self):
        analysis=sample();analysis['records'][0]['reported_bpb']=float('inf')
        with tempfile.TemporaryDirectory() as tmp:
            out=Path(tmp)/'report'
            with self.assertRaises(ValueError):write_report(out,analysis)
            self.assertFalse(out.exists())

    def test_extreme_finite_scores_have_finite_svg_coordinates(self):
        analysis=sample();analysis['records'][0].update(reported_bpb=1.7e308,verified_bpb=1.6e308)
        analysis['records'][1].update(reported_bpb=0,verified_bpb=None)
        result,text=self.render(analysis);parsed=Parsed(text)
        self.assertEqual(json.loads(Path(result['json']).read_text()),analysis)
        for tag,attrs in parsed.tags:
            if tag in ('line','circle','rect'):
                for key,value in attrs.items():
                    if key in ('x','y','x1','x2','y1','y2','cx','cy','width','height'):
                        self.assertTrue(__import__('math').isfinite(float(value)),(key,value))
        self.assertIn('1.7e+308',text)

    def test_existing_report_not_overwritten(self):
        with tempfile.TemporaryDirectory() as tmp:
            write_report(tmp,sample())
            before=(Path(tmp)/'report.json').read_bytes()
            with self.assertRaises(FileExistsError):write_report(tmp,sample('history_review'))
            self.assertEqual((Path(tmp)/'report.json').read_bytes(),before)


if __name__=='__main__':unittest.main()
