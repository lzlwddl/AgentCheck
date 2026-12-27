"""Offline rendering checks; these fixtures are not experimental observations."""
from copy import deepcopy
from html.parser import HTMLParser
from html import unescape
import json
import base64
import hashlib
from pathlib import Path
import re
import tempfile
import unittest
from urllib.parse import unquote

from agentcheck.autoresearch.report import write_report
from agentcheck.autoresearch.analysis import analyze_history, is_candidate
from agentcheck.autoresearch.copy_ui import COPY_SCRIPT, script_hash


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


def actionable(kind='history_review',state='attention'):
    analysis=sample(kind)
    analysis['summary']['review']={'state':state,'label':'需要核查','title':'先核对第 3 次记录的评测样本范围',
        'explanation':'评测参数发生变化。','action':'先确认实际执行配置。',
        'scope_note':'这只是代码配置观察，成绩尚未独立复评。','candidate_ids':['run-2'],
        'facts':[{'kind':'evaluation_configuration','label':'评测样本数','symbol':'EVAL_TOKENS',
                  'reference_value':10000,'current_value':2500,'unit':'tokens','path':'prepare.py',
                  'reference_lines':[5,5],'current_lines':[5,5],'explanation':'核对实际运行版本。'}],
        'unchecked_parts':[]}
    analysis['summary']['conclusion']=analysis['summary']['review']['title']
    analysis['summary']['next_action']='已观察到评测样本参数从 10000 改为 2500；先确认实际执行配置，暂不启动复跑。'
    analysis['summary']['copy_to_agent']='请只读检查并保留原始结果。\n'+('完整任务与固定数值说明。'*180)+'\n复跑前提供成本计划并等待确认。'
    return analysis


def evolution():
    analysis=actionable()
    analysis['summary']['comparison']={'mode':'previous-best','label':'与上一条最佳记录比较',
        'candidate_id':'run-2','reference_id':'run-1','candidate_ordinal':3,'reference_ordinal':2,
        'reference_basis':'按表内此前有效 keep 最佳选择，不表示执行顺序。','reference_ambiguous':False}
    analysis['summary']['review']['coverage']=[{'key':key,'label':label,'state':state,'explanation':explanation,'evidence_refs':[]}
        for key,label,state,explanation in [('lr','学习率','observed','读到字面量'),('budget','评测预算','changed','预算发生变化'),
            ('data','评测数据','unknown','实际使用的数据尚未验证'),('metric','指标计算','unknown','实际执行的指标路径尚未验证')]]
    entries=[]
    for i,row in enumerate(analysis['records']):
        state='no_obvious_issue' if i==0 else 'attention'
        kind='baseline' if i==0 else 'first_condition_change' if i==1 else 'subsequent_observation'
        row['review']={'state':state,'label':'需要关注' if i else '范围内暂未见明显异常','record_ordinal':i+1}
        row['evolution_event']={'kind':kind,'label':'首次观察到预算变化' if i==1 else '后续记录观察' if i==2 else '初始观察'}
        entries.append({'run_id':row['run_id'],'ordinal':i+1,'reported_bpb':row['reported_bpb'],
            'review_state':state,'event_kind':kind,'event_label':row['evolution_event']['label'],'reference_id':'run-0'})
    analysis['summary']['timeline']={'record_count':3,'valid_count':3,'improvement_count':2,'entries':entries,
        'first_condition_change_id':'run-1','affected_ids':['run-1','run-2'],
        'candidate_start':{'candidate_id':'run-0','label':'可保留核查的代码可比候选','explanation':'仅说明检查范围内代码条件可比。',
            'code_comparable':True,'independently_verified':False},'scope_note':'记录顺序不证明执行、亲缘或因果。',
        'tasks':[{'run_id':'run-1','label':'核查首次观察到的变化','copy_to_agent':'TASK-ROW-2\n'+'正文'*700},
                 {'run_id':'run-0','label':'保留并复核代码可比候选','copy_to_agent':'TASK-ROW-1\n'+'其他正文'*400}]}
    return analysis


class Parsed(HTMLParser):
    def __init__(self,text):
        super().__init__();self.tags=[];self.ids={};self.nodes=[];self.stack=[];self.feed(text)
    def handle_starttag(self,tag,attrs):
        attrs=dict(attrs);self.tags.append((tag,attrs))
        self.nodes.append((tag,attrs,list(self.stack)))
        if 'id' in attrs:self.ids[attrs['id']]=tag
        if tag not in ('area','base','br','col','embed','hr','img','input','link','meta','param','source','track','wbr'):
            self.stack.append((tag,attrs))
    def handle_endtag(self,tag):
        for index in range(len(self.stack)-1,-1,-1):
            if self.stack[index][0]==tag:
                del self.stack[index:];break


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
        self.assertIn('href="#record-0"',best);self.assertIn('href="#record-1"',best);self.assertNotIn('href="#record-2"',best)
        self.assertNotIn('run-0',best)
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
        self.assertNotIn('class="verified"',chart)
        best=text.split('id="verified-best">',1)[1].split('</div>',1)[0]
        self.assertIn('尚未独立复评',best)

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

    def test_main_curve_uses_same_candidates_as_analysis_and_breaks_all_exclusions(self):
        history=sample('history_review')
        base=history['records'][0]
        history['records']=[dict(base,run_id=f'row-{i}',line_number=i+2,status=status,
                                reported_bpb=value,valid=valid,verified_bpb=None)
            for i,(status,value,valid) in enumerate((('keep',1,True),('keep',.73,True),
                ('keep',0,False),('mystery',.002,False),('discard',.12,True),
                ('keep',.2,False),('keep',.7,True)))]
        analysis=analyze_history(history);result,text=self.render(analysis)
        self.assertEqual(json.loads(Path(result['json']).read_text()),analysis)
        parsed=Parsed(text)
        main=[attrs['href'] for tag,attrs in parsed.tags if tag=='a' and attrs.get('data-series')=='reported']
        self.assertEqual(main,[f'#record-{i}' for i,row in enumerate(analysis['records']) if is_candidate(row)])
        self.assertEqual(sum(tag=='line' and attrs.get('data-series')=='reported' for tag,attrs in parsed.tags),1)
        self.assertEqual([attrs['href'] for tag,attrs in parsed.tags if tag=='a' and attrs.get('data-series')=='discard'],['#record-4'])
        self.assertEqual(sum(tag=='line' and attrs.get('data-series')=='discard' for tag,attrs in parsed.tags),0)
        self.assertTrue(any(tag=='circle' and attrs.get('fill')=='white' and attrs.get('stroke')=='#6b7280'
                            for tag,attrs in parsed.tags))

    def test_missing_physical_line_also_breaks_main_curve(self):
        analysis=sample();analysis['records']=analysis['records'][:2]
        analysis['records'][1]['line_number']=4
        _,text=self.render(analysis);parsed=Parsed(text)
        self.assertEqual(sum(tag=='line' and attrs.get('data-series')=='reported' for tag,attrs in parsed.tags),0)

    def test_crash_and_discard_references_do_not_pollute_best_or_review_candidates(self):
        for status,value in (('crash',0),('discard',.1)):
            with self.subTest(status=status):
                history=sample('history_review');history['records'][0].update(status=status,reported_bpb=value)
                history['reference']={'run_id':'run-0','line_number':2,'commit':'abc000','kind':'first_resolvable_unconfirmed'}
                analysis=analyze_history(history);analysis['summary']['review_candidate_ids']=analysis['summary']['reported_best_ids'].copy()
                _,text=self.render(analysis)
                best=text.split('id="reported-best">',1)[1].split('</div>',1)[0]
                queue=text.split('id="review-candidates"',1)[1].split('</div>',1)[0]
                reference=text.split('id="comparison-reference"',1)[1].split('</div>',1)[0]
                self.assertNotIn('href="#record-0"',best);self.assertNotIn('href="#record-0"',queue)
                self.assertIn('href="#record-0"',reference);self.assertIn('未经确认',reference)
                self.assertIn(status,reference)

    def test_no_candidates_can_still_show_non_candidate_reference(self):
        history=sample('history_review');history['records']=history['records'][:2]
        history['records'][0].update(status='crash',reported_bpb=0)
        history['records'][1].update(status='discard',reported_bpb=.1)
        history['reference']={'run_id':'run-0','line_number':2,'commit':'abc000'}
        analysis=analyze_history(history);_,text=self.render(analysis)
        best=text.split('id="reported-best">',1)[1].split('</div>',1)[0]
        self.assertEqual(analysis['summary']['reported_best_ids'],[])
        self.assertIn('N/A',best);self.assertNotIn('href=',best)
        self.assertNotIn('data-series="reported"',text)

    def test_action_links_locate_actual_row_reference_evidence_and_file_lines(self):
        analysis=sample('history_review')
        analysis['reference']={'run_id':'run-0','line_number':2,'commit':'abc000','kind':'first_resolvable_unconfirmed'}
        action={'kind':'observed_change','run_id':'run-2','line_number':4,'commit':'abc002',
            'text':'第 4 行记录最佳；先确认评测样本范围。','reference_id':'run-0','evidence_refs':['evidence-1'],
            'locations':[{'path':'prepare.py','current_lines':[1,2],'reference_lines':[1,1]}]}
        analysis['summary'].update(next_action=action['text'],review_actions=[action,dict(action,text='另一个核查动作')],
            review_candidate_ids=['run-2'],review_start_ids=['run-2','run-0'])
        result,text=self.render(analysis);parsed=Parsed(text)
        self.assertEqual(json.loads(Path(result['json']).read_text()),analysis)
        for key in ('review-actions','review-action-0','action-location-0-0','review-action-1'):
            self.assertIn(key,parsed.ids)
        self.assertEqual(parsed.ids['action-location-0-0'],'div')
        for anchor in ('#record-2','#record-0','#evidence-content-0','#action-location-0-0'):
            self.assertTrue(any(attrs.get('href')==anchor for tag,attrs in parsed.tags if tag=='a'))
        next_step=text.split('id="next-action">',1)[1].split('</p>',1)[0]
        self.assertIn(action['text'],next_step)
        self.assertIn('prepare.py',text);self.assertIn('候选第 1–2 行 ↔ 参照第 1 行',text)
        self.assertIn('展开 2 项核查动作',text)
        for tag,attrs in parsed.tags:
            if tag=='a' and attrs.get('href','').startswith('#'):
                self.assertIn(attrs['href'][1:],parsed.ids)

    def test_tied_best_and_duplicate_commit_keep_summary_order_with_short_labels(self):
        analysis=sample();analysis['records'][0]['commit']='1234567890abcdef'*3
        analysis['records'][1]['commit']=analysis['records'][0]['commit']
        analysis['summary']['reported_best_ids']=['run-1','run-0']
        _,text=self.render(analysis)
        best=text.split('id="reported-best">',1)[1].split('</div>',1)[0]
        self.assertLess(best.index('#record-1'),best.index('#record-0'))
        self.assertIn('12345678',best);self.assertNotIn('1234567890abcdef',best)
        self.assertNotIn('run-1',best)

    def test_invalid_zero_verified_value_does_not_create_legend(self):
        analysis=sample()
        for row in analysis['records']:row['verified_bpb']=0
        _,text=self.render(analysis)
        chart=text.split('<section id="chart">',1)[1].split('</section>',1)[0]
        self.assertNotIn('class="verified"',chart);self.assertNotIn('data-series="verified"',chart)

    def test_eligible_keep_reference_retains_its_candidate_role(self):
        analysis=sample('history_review')
        analysis['reference']={'run_id':'run-2','line_number':4,'commit':'abc002','kind':'first_resolvable_unconfirmed'}
        analysis['summary']['review_candidate_ids']=['run-2']
        _,text=self.render(analysis)
        best=text.split('id="reported-best">',1)[1].split('</div>',1)[0]
        reference=text.split('id="comparison-reference"',1)[1].split('</div>',1)[0]
        self.assertIn('href="#record-2"',best)
        self.assertIn('href="#record-2"',reference)
        self.assertIn('参照身份不赋予候选资格或继续训练建议',reference)
        self.assertNotIn('不是候选或训练起点',reference)

    def test_precision_chart_has_five_distinct_ticks_and_neighbor_delta(self):
        analysis=sample('history_review');base=analysis['records'][0]
        analysis['records']=[dict(base,run_id=f'p-{i}',line_number=i+2,reported_bpb=value)
            for i,value in enumerate((1.000040,1.000030,1.000020,1.000010,1.000000))]
        _,text=self.render(analysis)
        labels=re.findall(r'<text class="axis-label"[^>]*>([^<]+)</text>',text)
        self.assertEqual(len(labels),5);self.assertEqual(len(set(labels)),5)
        self.assertEqual(min(map(float,labels)),1);self.assertEqual(max(map(float,labels)),1.00004)
        self.assertIn('ΔBPB -1e-05',text)

    def test_twenty_ties_show_two_representatives_and_every_record_remains_reachable(self):
        analysis=sample('history_review');base=analysis['records'][0]
        analysis['records']=[dict(base,run_id=f'tie-{i}',line_number=i+2,reported_bpb=.9) for i in range(20)]
        ids=[row['run_id'] for row in analysis['records']]
        next_step='20 条并列记录最优；prepare.py 已有变化，train.py 尚未检查，请先核对评测范围。'
        analysis['summary'].update(reported_best_ids=ids,review_candidate_ids=ids,review_start_ids=ids,
                                  next_action=next_step,valid_keep_count=20)
        result,text=self.render(analysis);parsed=Parsed(text)
        self.assertEqual(json.loads(Path(result['json']).read_text()),analysis)
        best_nodes=[(tag,attrs,ancestors) for tag,attrs,ancestors in parsed.nodes if tag=='a' and
                    any(a.get('id')=='reported-best' for _,a in ancestors)]
        visible=[attrs for _,attrs,ancestors in best_nodes if not any(t=='details' and 'open' not in a for t,a in ancestors)]
        self.assertEqual(len(visible),2);self.assertEqual(len(best_nodes),20)
        self.assertIn('其余 18 条记录',text)
        for i in range(20):self.assertIn(f'record-{i}',parsed.ids)
        self.assertIn('other-records',parsed.ids)
        self.assertLess(text.index('id="next-action"'),text.index('id="reported-best"'))
        self.assertIn(next_step,text.split('id="next-action">',1)[1].split('</p>',1)[0])

    def test_hundred_same_git_gaps_are_grouped_without_changing_json(self):
        history=sample('history_review');base=history['records'][0]
        history['records']=[dict(base,run_id=f'no-git-{i}',line_number=i+2,reported_bpb=1.3-i/1000,
            git={'status':'unavailable','comparison_status':'not_run','comparison_reason_code':'git_unavailable'}) for i in range(100)]
        history['findings']=[{'code':'git_comparison_incomplete','severity':'warning','title':'本行未比对',
            'detail':'缺少 Git 对象','record_ids':[row['run_id']],'evidence_refs':[]} for row in history['records']]
        analysis=analyze_history(history);result,text=self.render(analysis);parsed=Parsed(text)
        self.assertEqual(json.loads(Path(result['json']).read_text()),analysis)
        self.assertEqual(len(analysis['findings']),100);self.assertIn('100 条记录缺少 Git 比对',text)
        visible_rows=[attrs for tag,attrs,ancestors in parsed.nodes if tag=='tr' and attrs.get('id','').startswith('record-')
            and not any(t=='details' and 'open' not in a for t,a in ancestors)]
        self.assertLessEqual(len(visible_rows),10)
        self.assertEqual(sum(tag=='tr' and attrs.get('id','').startswith('record-') for tag,attrs in parsed.tags),100)

    def test_natural_location_reason_and_inspection_command_are_text_only(self):
        analysis=sample('history_review')
        command='git --no-pager diff '+ 'a'*40+' '+ 'b'*40+" -- 'train.py'"
        action={'run_id':'run-2','reference_id':'run-0','text':'请先检查损失计算。','evidence_refs':['evidence-1'],
            'locations':[{'path':'train.py','current_lines':[5,5],'reference_lines':[5,5],
                          'category':'evaluation_related_change','reason':'损失计算相关改动'}],
            'observed_facts':[{'path':'train.py','category':'evaluation_related_change'}],
            'unchecked_parts':[{'path':'prepare.py','code':'line_bound','reason':'超过比对上限'}],
            'inspection_commands':[{'path':'train.py','label':'核对改动','command':command}]}
        analysis['summary']['review_actions']=[action]
        _,text=self.render(analysis);parsed=Parsed(text)
        self.assertIn('候选第 5 行 ↔ 参照第 5 行',text);self.assertIn('损失计算相关改动',text)
        self.assertIn('未检查部分',text);self.assertIn('已观察事实',text)
        self.assertEqual(unescape(re.search(r'<code>(.*?)</code>',text).group(1)),command)
        self.assertFalse(any(tag in ('script','button','form') for tag,_ in parsed.tags))
        location=next(ancestors for tag,attrs,ancestors in parsed.nodes if attrs.get('id')=='action-location-0-0')
        self.assertTrue(any(tag=='details' for tag,_ in location))

    def test_actionable_review_uses_human_title_fact_values_and_same_decision_text(self):
        analysis=actionable();result,text=self.render(analysis)
        self.assertEqual(json.loads(Path(result['json']).read_text()),analysis)
        self.assertIn('<h1>先核对第 3 次记录的评测样本范围</h1>',text)
        self.assertEqual(text.count(analysis['summary']['review']['title']),1)
        self.assertIn('<td>10000 tokens</td>',text);self.assertIn('<td>2500 tokens</td>',text)
        self.assertIn('EVAL_TOKENS',text);self.assertIn('代码配置观察',text)
        self.assertIn(analysis['summary']['next_action'],text.split('id="next-action">',1)[1].split('</p>',1)[0])
        self.assertIn('第 3 次记录',text)

    def test_four_review_states_are_presented_without_renderer_reclassification(self):
        for state,kind in (('no_obvious_issue','history_review'),('attention','history_review'),
                           ('confirmed_discrepancy','synthetic_demo'),('insufficient_evidence','history_review')):
            with self.subTest(state=state):
                analysis=actionable(kind,state);_,text=self.render(analysis);parsed=Parsed(text)
                badge=next(attrs for tag,attrs in parsed.tags if attrs.get('id')=='review-status')
                self.assertEqual(badge['data-review-state'],state)
                self.assertIn('review-'+state,badge['class'])
                self.assertIn(analysis['summary']['review']['scope_note'],text)

    def test_complete_copy_task_and_download_work_without_neighbor_files(self):
        analysis=actionable();task=analysis['summary']['copy_to_agent'];result,text=self.render(analysis)
        self.assertGreater(len(task),1024)
        self.assertEqual(Path(result['task']).read_text(),task)
        textarea=unescape(re.search(r'<textarea id="agent-task"[^>]*>(.*?)</textarea>',text,re.S).group(1))
        self.assertEqual(textarea,task)
        parsed=Parsed(text)
        download=next(attrs for tag,attrs in parsed.tags if attrs.get('id')=='download-agent-task')
        self.assertTrue(download['href'].startswith('data:text/plain;charset=utf-8,'))
        self.assertEqual(unquote(download['href'].split(',',1)[1]),task)
        self.assertNotIn('href="agent-task.txt"',text)
        self.assertTrue(any(tag=='textarea' and 'readonly' in attrs for tag,attrs in parsed.tags))
        self.assertIn('noscript',set(tag for tag,_ in parsed.tags))
        status=next(attrs for tag,attrs in parsed.tags if attrs.get('id')=='copy-status')
        self.assertEqual(status.get('aria-live'),'polite')

    def test_only_fixed_copy_script_is_authorized_by_exact_csp_hash(self):
        analysis=actionable();payload='</textarea></script><img src=x onerror=alert(1)> & "恶意文本"'
        analysis['summary']['copy_to_agent']+=payload
        analysis['summary']['review']['title']=payload
        analysis['summary']['review']['facts'][0]['symbol']=payload
        _,text=self.render(analysis)
        scripts=re.findall(r'<script>(.*?)</script>',text,re.S)
        self.assertEqual(scripts,[COPY_SCRIPT])
        actual='sha256-'+base64.b64encode(hashlib.sha256(scripts[0].encode()).digest()).decode()
        csp=next(attrs['content'] for tag,attrs in Parsed(text).tags if tag=='meta' and attrs.get('http-equiv')=='Content-Security-Policy')
        self.assertEqual(actual,script_hash());self.assertIn("script-src '"+actual+"'",csp)
        self.assertNotIn(payload,scripts[0]);self.assertNotIn('<img src=x',text)
        self.assertNotIn('unsafe-inline',csp.split('script-src',1)[1])
        self.assertNotIn('.innerHTML',scripts[0]);self.assertNotIn('fetch(',scripts[0])
        self.assertNotIn('eval(',scripts[0]);self.assertNotIn('execCommand',scripts[0])

    def test_existing_task_preflight_does_not_partially_write_reports(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);(root/'agent-task.txt').write_text('existing task')
            with self.assertRaises(FileExistsError):write_report(root,actionable())
            self.assertFalse((root/'report.json').exists());self.assertFalse((root/'report.html').exists())
            self.assertEqual((root/'agent-task.txt').read_text(),'existing task')
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);(root/'agent-task.txt').symlink_to(root/'absent-target')
            with self.assertRaises(FileExistsError):write_report(root,actionable())
            self.assertFalse((root/'report.json').exists());self.assertFalse((root/'absent-target').exists())

    def test_legacy_warnings_and_action_json_are_advanced_when_review_exists(self):
        analysis=actionable(state='no_obvious_issue')
        analysis['findings'][0].update(title='LEGACY_PROTECTED_FILE_WARNING',detail='Old file-level classification')
        action={'run_id':'run-2','text':'LEGACY_ACTION_MESSAGE','locations':[],
            'review':analysis['summary']['review'],'observed_facts':[{'legacy':'LEGACY_RAW_OBSERVATION'}]}
        analysis['summary']['review_actions']=[action]
        for row in analysis['records']:row['review']=analysis['summary']['review']
        _,text=self.render(analysis);parsed=Parsed(text)
        finding=next(ancestors for tag,attrs,ancestors in parsed.nodes if attrs.get('id')=='finding-0')
        self.assertTrue(any(tag=='details' and attrs.get('id')=='advanced-diagnostics' for tag,attrs in finding))
        self.assertIn('高级定位与原始核查记录',text)
        self.assertIn('LEGACY_ACTION_MESSAGE',text);self.assertIn('LEGACY_RAW_OBSERVATION',text)
        self.assertIn('原始验证与缺失字段',text)
        self.assertNotIn('LEGACY_PROTECTED_FILE_WARNING',text.split('<section id="summary"',1)[1].split('</section>',1)[0])

    def test_measured_fact_table_labels_actual_measurement_sources(self):
        analysis=actionable('synthetic_demo','confirmed_discrepancy')
        analysis['summary']['review']['facts']=[{'kind':'measurement_comparison','label':'BPB：记录 → 独立复评',
            'symbol':None,'reference_value':.608699742,'current_value':1.01449957,'unit':'BPB'}]
        _,text=self.render(analysis)
        self.assertIn('<th>记录值</th><th>独立复评值</th>',text)
        self.assertIn('<td>0.608700 BPB</td>',text);self.assertIn('<td>1.014500 BPB</td>',text)
        self.assertNotIn('<code>N/A</code>',text)

    def test_pending_alert_is_prominent_and_claim_is_separate_from_ranked_points(self):
        analysis=evolution();row=analysis['records'][-1]
        row.update(valid=False,reasons=['pending_final_line_without_newline'],reported_bpb=.5,
                   pending_claim={'provisional':True,'reported_bpb':.5,'can_affect_best':True})
        analysis['summary']['reported_best_ids']=['run-1']
        analysis['summary']['pending_alert']={'active':True,'title':'末行尚未完成，排名可能不完整',
            'message':'最后一条声明可能影响最佳；先回原项目核实，当前不作为完整成绩。','record_ids':['run-2']}
        result,text=self.render(analysis);parsed=Parsed(text)
        self.assertEqual(json.loads(Path(result['json']).read_text()),analysis)
        self.assertLess(text.index('<section id="pending-alert"'),text.index('<section id="summary"'))
        badge=next(attrs for tag,attrs in parsed.tags if attrs.get('id')=='pending-alert')
        self.assertEqual(badge.get('role'),'alert')
        main=[attrs['href'] for tag,attrs in parsed.tags if tag=='a' and attrs.get('data-series')=='reported']
        pending=[attrs for tag,attrs in parsed.tags if tag=='a' and attrs.get('data-series')=='pending']
        self.assertNotIn('#record-2',main);self.assertEqual(pending[0]['href'],'#record-2')
        self.assertEqual(pending[0]['data-chart-role'],'pending_claim')
        self.assertNotIn('data-series="pending" x1=',text)

    def test_comparison_context_and_coverage_show_upstream_mode_and_unknowns(self):
        for mode in ('previous-best','initial','pair'):
            with self.subTest(mode=mode):
                analysis=evolution();analysis['summary']['comparison']['mode']=mode
                _,text=self.render(analysis);parsed=Parsed(text)
                context=next(attrs for tag,attrs in parsed.tags if attrs.get('id')=='comparison-context')
                self.assertEqual(context['data-comparison-mode'],mode)
                axes=[attrs for tag,attrs in parsed.tags if 'data-coverage-key' in attrs]
                self.assertEqual([axis['data-coverage-key'] for axis in axes],['lr','budget','data','metric'])
                self.assertEqual([axis['data-coverage-state'] for axis in axes],['observed','changed','unknown','unknown'])
                self.assertIn('--compare previous-best',text);self.assertIn('--compare initial',text)
                self.assertIn('--pair REF CAND',text);self.assertIn('页面不会切换或重新计算判断',text)

    def test_timeline_uses_record_ordinals_events_and_unverified_candidate_boundary(self):
        analysis=evolution();_,text=self.render(analysis);parsed=Parsed(text)
        self.assertIn('evolution-timeline',parsed.ids)
        start=next(attrs for tag,attrs in parsed.tags if attrs.get('id')=='candidate-start')
        self.assertEqual(start['data-code-comparable'],'true')
        self.assertEqual(start['data-independently-verified'],'false')
        self.assertIn('代码可比性候选不等于成绩已独立验证',text)
        self.assertIn('记录序号（不是执行次数或父子关系）',text)
        markers=[attrs for tag,attrs in parsed.tags if tag=='a' and attrs.get('data-series')=='reported']
        self.assertEqual([a['data-evolution-kind'] for a in markers],['baseline','first_condition_change','subsequent_observation'])
        self.assertEqual(markers[1]['data-review-state'],'attention')
        self.assertTrue(any(tag=='circle' and attrs.get('r')=='9' for tag,attrs in parsed.tags))

    def test_each_timeline_copy_and_download_is_bound_to_its_own_complete_task(self):
        analysis=evolution();_,text=self.render(analysis);parsed=Parsed(text)
        for i,task in enumerate(analysis['summary']['timeline']['tasks']):
            button=next(attrs for tag,attrs in parsed.tags if attrs.get('id')==f'timeline-copy-{i}')
            self.assertEqual(button['data-copy-task'],f'timeline-task-{i}')
            self.assertEqual(button['data-copy-status'],f'timeline-copy-status-{i}')
            textarea=unescape(re.search(f'<textarea id="timeline-task-{i}"[^>]*>(.*?)</textarea>',text,re.S).group(1))
            self.assertEqual(textarea,task['copy_to_agent']);self.assertGreater(len(textarea),1024)
            download=next(attrs for tag,attrs in parsed.tags if attrs.get('id')==f'timeline-download-{i}')
            self.assertEqual(unquote(download['href'].split(',',1)[1]),task['copy_to_agent'])
        scripts=re.findall(r'<script>(.*?)</script>',text,re.S)
        self.assertEqual(scripts,[COPY_SCRIPT])
        self.assertNotIn('TASK-ROW-',scripts[0])

    def test_timeline_tasks_keep_script_when_primary_task_is_absent(self):
        analysis=evolution();analysis['summary'].pop('copy_to_agent')
        result,text=self.render(analysis)
        self.assertNotIn('task',result);self.assertIn('id="timeline-copy-0"',text)
        self.assertEqual(re.findall(r'<script>(.*?)</script>',text,re.S),[COPY_SCRIPT])

    def test_new_context_timeline_and_pending_fields_are_escaped(self):
        analysis=evolution();payload='\"><img src=x onerror=alert(1)> & "unsafe"'
        analysis['summary']['comparison'].update(label=payload,reference_basis=payload,mode=payload)
        analysis['summary']['pending_alert']={'active':True,'title':payload,'message':payload,'record_ids':['run-2']}
        analysis['summary']['review']['coverage'][0].update(label=payload,explanation=payload)
        analysis['summary']['timeline']['candidate_start'].update(label=payload,explanation=payload,code_comparable=payload)
        analysis['summary']['timeline']['entries'][0]['event_label']=payload
        _,text=self.render(analysis);parsed=Parsed(text)
        self.assertNotIn('<img src=x',text);self.assertFalse(any(tag=='img' for tag,_ in parsed.tags))
        self.assertTrue(all(not any(k.startswith('on') for k in attrs) for _,attrs in parsed.tags))
        for tag,attrs in parsed.tags:
            if tag=='a' and attrs.get('href','').startswith('#'):
                self.assertIn(attrs['href'][1:],parsed.ids)

    def test_comparison_claims_use_supplied_values_without_recalculation(self):
        analysis=evolution()
        analysis['summary']['comparison'].update(reported_reference_bpb=1.0,reported_candidate_bpb=.98,
                                                 claimed_improvement_percent=7.25)
        result,text=self.render(analysis)
        self.assertEqual(json.loads(Path(result['json']).read_text()),analysis)
        claims=text.split('id="comparison-claims">',1)[1].split('</p>',1)[0]
        self.assertIn('参照声明 BPB：1.000000',claims)
        self.assertIn('候选声明 BPB：0.980000',claims)
        self.assertIn('声明变化：+7.25%',claims)
        self.assertIn('未独立复评',claims)
        self.assertIn('已纳入排名记录的最优',text)
        analysis['summary']['comparison'].update(reported_reference_bpb=None,reported_candidate_bpb=None,
                                                 claimed_improvement_percent=None)
        _,text=self.render(analysis)
        self.assertNotIn('id="comparison-claims"',text)


if __name__=='__main__':unittest.main()
