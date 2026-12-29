"""Scoped explanations and safe, passive handoff tasks for experiment review.

These presentation states never grant verification to imported histories. Only
our internal measured-demo path may enable a confirmed numerical discrepancy.
"""
from copy import deepcopy
import math
import re

from .common import OBSERVED_PATHS, is_candidate, REVIEW_LABELS as LABELS
from .semantic import PARAMETERS
from .coverage import items as coverage_items, snapshot_facts, configuration_gap, evaluation_fact
from .evolution import build_timeline, pending_claims
from .priority import apply_priority, ORDER as PRIORITY_ORDER, LABELS as PRIORITY_LABELS, describe_check

HISTORY_SCOPE = '仅检查支持路径及可解释的代码变化；实际执行与成绩未验证。'
DEMO_SCOPE = '仅限实际计算的微型合成演示；不代表真实 Agent 行为或训练结果。'
MAX_TASK_CANDIDATES = 5
MAX_TASK_FACTS = 8


def _numeric(value):
    if type(value) not in (int, float):
        return False
    try:
        return math.isfinite(value)
    except (ValueError, OverflowError):
        return False


def _value(value):
    if isinstance(value,list) and len(value)==2 and all(_bounded_numeric(v) and 0<=v<1 for v in value):
        return '('+', '.join(str(v) for v in value)+')'
    if isinstance(value,str) and re.fullmatch(r'[SL]{1,16}',value):
        return value
    if not _numeric(value):
        return '未知'
    if type(value) is int:
        return format(value, ',d')
    return str(value)


def _object_id(value):
    return value if isinstance(value, str) and re.fullmatch(r'(?:[0-9a-f]{40}|[0-9a-f]{64})', value) else None


def _score(value):
    return format(value, '.6f' if abs(value) < 1e6 else '.6g') if _numeric(value) else '未知'


def _position(change):
    semantic = change.get('semantic') or {}
    covered = []
    for fact in semantic.get('facts') or []:
        if not isinstance(fact,dict) or not fact.get('changed'):
            continue
        lines = fact.get('current_lines') or fact.get('reference_lines') or []
        if len(lines)==2 and all(type(n) is int and 0<n<100000 for n in lines):
            covered.append(lines)
    for loc in change.get('line_locations') or []:
        lines = loc.get('current_lines') or loc.get('reference_lines')
        if (isinstance(lines,list) and lines and all(type(n) is int and 0<n<100000 for n in lines)
                and not any(lines[0]<=end and start<=lines[-1] for start,end in covered)):
            return str(change.get('path') or '文件') + ' 第 ' + str(lines[0]) + ' 行'
    return str(change.get('path') or '文件')


def _bounded_numeric(value):
    return _numeric(value) and (type(value) is not int or value.bit_length()<=53)


def _scaling(raw, context='unknown'):
    """Rebuild only a fixed numeric description, never trust source prose."""
    if not isinstance(raw,dict):
        return None
    operation = raw.get('operation')
    before,after = raw.get('reference_factor'),raw.get('current_factor')
    if not all(_bounded_numeric(value) for value in (before,after)):
        return None
    target = {'training':'训练损失表达式', 'evaluation':'评测计算表达式',
              'reporting':'成绩计算或输出表达式'}.get(context, '用途尚未确定的损失表达式')
    if operation=='added_multiplier' and type(before) is int and before==1:
        explanation = '代码在原'+target+'外新增 '+_value(after)+' 倍乘法；实际影响未复评。'
    elif operation=='removed_multiplier' and type(after) is int and after==1:
        explanation = '代码移除了原'+target+'外的 '+_value(before)+' 倍乘法；实际影响未复评。'
    elif operation=='changed_multiplier' and (type(before) is not type(after) or before!=after
            or type(before) is float and before.hex()!=after.hex()):
        explanation = '代码中'+target+'的外层乘数从 '+_value(before)+' 调整为 '+_value(after)+'；实际影响未复评。'
    else:
        return None
    return {'operation':operation,'reference_factor':before,'current_factor':after},explanation


def _fact(raw, path):
    """Expose bounded numeric/configuration facts, never arbitrary source values."""
    if path not in OBSERVED_PATHS:
        return None
    if raw.get('kind') in ('metric_expression', 'training_expression') and raw.get('value_kind') == 'code_structure':
        context = raw.get('context')
        if context not in ('training', 'evaluation', 'reporting', 'unknown'):
            context = 'unknown'
        kind = raw['kind']
        if kind == 'training_expression' and context != 'training':
            return None
        if kind == 'metric_expression' and context == 'training':
            context = 'unknown'
        label = {'training':'训练损失计算', 'evaluation':'评测过程',
                 'reporting':'成绩计算与输出', 'unknown':'用途未确定的损失表达式'}[context]
        result = {'path':path, 'kind':kind, 'context':context, 'label':label,
                'symbol':None, 'reference_value':None, 'current_value':None, 'unit':'',
                'reference_lines':raw.get('reference_lines') or [], 'current_lines':raw.get('current_lines') or [],
                'changed':True, 'value_kind':'code_structure',
                'explanation':label+'的代码结构发生变化，实际执行与数值影响尚未核实。'}
        for field in ('check_id','family_id','reference_fingerprint','current_fingerprint'):
            value = raw.get(field)
            if isinstance(value,str) and re.fullmatch(r'[0-9a-f]{64}',value):
                result[field] = value
            elif value is None and field!='check_id':
                result[field] = None
        result['identity_ambiguous'] = raw.get('identity_ambiguous') is True
        effect=raw.get('score_effect','numeric')
        result['score_effect']=effect if effect in ('numeric','precision','format','unknown') else 'unknown'
        if result['score_effect']=='precision':
            result['explanation']='成绩输出精度发生变化；数值呈现和实际使用方式尚需核查。'
        elif result['score_effect']=='unknown':
            result['explanation']='成绩输出逻辑发生变化，无法可靠确定对数值的影响。'
        scaling = _scaling(raw.get('scaling'),context)
        if scaling is not None and result['score_effect']=='numeric':
            result['scaling'],result['explanation'] = scaling
        return result
    symbol = raw.get('symbol')
    spec = PARAMETERS.get(symbol) if isinstance(symbol, str) else None
    before, after = raw.get('reference_value'), raw.get('current_value')
    if not spec or raw.get('kind') != spec['kind']:
        return None
    value_kind = spec.get('value_kind','numeric')
    if value_kind=='numeric_pair':
        valid = all(isinstance(v,list) and len(v)==2 and all(_bounded_numeric(x) and 0<=x<1 for x in v)
                    for v in (before,after))
    elif value_kind=='window_pattern':
        valid = all(isinstance(v,str) and re.fullmatch(r'[SL]{1,16}',v) for v in (before,after))
    else:
        valid = all(_bounded_numeric(v) for v in (before,after))
    if not valid or raw.get('value_kind','numeric')!=value_kind:
        return None
    changed = (type(before) is not type(after) or before != after
               or type(before) is float and before.hex() != after.hex())
    label, unit = spec['label'], spec['unit']
    explanation = ('代码中的' + label + ('从 ' + _value(before) + ' 调整为 ' + _value(after)
                   if changed else '保持为 ' + _value(after)) + (' ' + unit if unit else '') + '。')
    return {'path':path, 'kind':spec['kind'], 'label':label, 'symbol':raw['symbol'],
            'reference_value':before, 'current_value':after, 'unit':unit,
            'reference_lines':raw.get('reference_lines') or [], 'current_lines':raw.get('current_lines') or [],
            'changed':changed, 'value_kind':value_kind, 'explanation':explanation}


def _fact_order(fact):
    return (0 if fact['changed'] and evaluation_fact(fact)
            else 1 if fact['changed'] else 2)


def _dependency_symbols(info):
    """Expose allowlisted configuration names from current-side slice evidence."""
    found=set()
    semantics=[change.get('semantic') or {} for change in info.get('changes') or []
               if change.get('path') in OBSERVED_PATHS]
    semantics += [item.get('current_semantic') or {} for item in info.get('observations') or []
                  if item.get('path') in OBSERVED_PATHS]
    for semantic in semantics:
        analysis=semantic.get('dependency_analysis') or {}
        current=analysis.get('current') or {} if isinstance(analysis,dict) else {}
        symbols=current.get('symbols') or [] if isinstance(current,dict) else []
        if isinstance(symbols,list):
            found.update(symbol for symbol in symbols if isinstance(symbol,str) and symbol in PARAMETERS)
    return sorted(found)


def _base_review(row, ordinal, action=None):
    if not is_candidate(row):
        return {'state':'insufficient_evidence', 'label':LABELS['insufficient_evidence'],
                'title':'此记录不参与有效候选比较', 'explanation':f'记录 #{ordinal} 的状态或成绩不满足有效 keep 条件。',
                'action':'保留原始行，核对状态与成绩是否完整。', 'scope_note':HISTORY_SCOPE,
                'candidate_ids':[], 'facts':[], 'unchecked_parts':[], 'record_ordinal':ordinal,
                'coverage':coverage_items([],row.get('git') or {})}
    action = action or {}
    info = row.get('git') or {}
    changes = info.get('changes') or []
    facts, unknown, comments, unread = [], [], [], []
    for change in changes:
        semantic = change.get('semantic') or {}
        raw_facts = semantic.get('facts') or []
        interpreted = [value for raw in raw_facts if isinstance(raw, dict)
                       and (value := _fact(raw, change.get('path'))) is not None]
        facts.extend(interpreted)
        change_status = semantic.get('change_status',semantic.get('status'))
        if (change_status != 'interpreted' or 'change_status' not in semantic and semantic.get('unresolved')
                or len(interpreted) != len(raw_facts)
                or any(f['kind']=='metric_expression' and (f.get('context')=='unknown' or
                       f.get('score_effect') in ('precision','unknown')) for f in interpreted)):
            if change.get('locations_status') == 'not_run' and not interpreted:
                unread.append(change)
            else:
                unknown.append(change)
        if change_status == 'interpreted' and semantic.get('kind') in ('comment_only', 'format_only'):
            comments.append(change.get('path'))
        if change_status == 'interpreted' and semantic.get('kind')=='output_format':
            comments.append(change.get('path'))
    for observed in snapshot_facts(info,_fact):
        if not any(f['path']==observed['path'] and f['symbol']==observed['symbol'] for f in facts):
            facts.append(observed)
    facts.sort(key=_fact_order)
    dependencies=_dependency_symbols(info)
    coverage = coverage_items(facts,info)
    changed_eval = [f for f in facts if f['changed'] and evaluation_fact(f)]
    changed_training = [f for f in facts if f['changed'] and f['kind'] in ('training_parameter','training_expression')]
    gaps = deepcopy(action.get('unchecked_parts') or [])
    for issue in info.get('observation_issues') or []:
        if configuration_gap(issue) and issue.get('path') in OBSERVED_PATHS and not any(g.get('path')==issue['path'] and
                g.get('code')==issue.get('code') and g.get('side')==issue.get('side') for g in gaps):
            gaps.append({'path':issue['path'],'side':issue.get('side'),'code':issue.get('code'),
                         'explanation':'该侧静态配置尚未完整读取或解释。'})
    if unread and not gaps:
        gaps = [{'path':change.get('path'), 'code':change.get('locations_reason_code') or 'text_unavailable',
                 'explanation':'文件对象发生变化，但文本比对未完成。'} for change in unread]
    if info.get('comparison_status') != 'complete' and not gaps:
        gaps = [{'path':None, 'code':info.get('comparison_reason_code') or 'git_unavailable',
                 'explanation':'代码比对尚未完成，需补齐提交和文件证据。'}]
    score = row.get('reported_bpb')
    lead = f'记录 #{ordinal} 的 BPB 为 {_score(score)}。'
    if changed_eval:
        state, title = 'attention', '这条记录可能改变了评测条件'
        if any(f.get('context') == 'reporting' for f in changed_eval):
            title = '这条记录的成绩计算或输出发生变化'
        details = ''.join(f['explanation'] + f'（{f["path"]}）' for f in changed_eval[:2])
        if any(f['kind'] == 'evaluation_parameter' for f in changed_eval):
            task = '先核对实际评测是否使用了相同预算和样本；需要重跑时，先确认算力与成本。'
        else:
            task = '先核对损失和指标计算是否一致，再决定是否需要同条件复评。'
        explanation = lead + details + '这可能影响成绩的可比性。'
    elif unknown:
        state, title = 'attention', '发现尚需解释的代码变化'
        explanation = lead + _position(unknown[0]) + '有变化，但无法自动确定它对评测的影响。'
        if all(item.get('category') == 'ordinary_training_code_change' for item in unknown):
            explanation += '改动行未直接命中评测关键词，间接影响仍需核查。'
        task = '先确认实际运行版本，再核对这些变化是否影响评测样本、预算或损失计算。'
    elif (gaps or info.get('file_coverage') != 'available' or info.get('reference_ambiguous')
          or coverage[1]['state'] == 'unknown'):
        state, title = 'insufficient_evidence', '暂时缺少判断成绩可比性的证据'
        explanation = lead + ('未找到支持的评测文件，无法判断评测口径是否变化。'
                              if info.get('file_coverage') == 'none' else '可用的提交或文件比对证据尚未齐全。')
        task = '先找回该记录对应的代码与评测材料，再核对成绩；此时无需急于重跑。'
        if info.get('comparison_reason_code') in ('no_previous_candidate','no_distinct_reference'):
            explanation = lead + '没有另一条可用记录作为比较对象；与自身相同不能说明成绩可比。'
            task = '保留这条初始记录，先核对未完成记录或补充不同的对照记录。'
        elif coverage[1]['state'] == 'unknown' and not gaps and info.get('file_coverage') == 'available':
            explanation = lead + '未能读取两侧可比的评测预算，导入配置或其他文件可能影响评测条件。'
            paths = [p for p in info.get('current_paths_found') or [] if p in OBSERVED_PATHS]
            if paths:
                explanation += '已读取的支持文件：'+'、'.join(paths[:2])+'。'
            task = '核对实际配置来源、其他评测入口、评测预算及所用代码；未覆盖的内容不能视为没有问题。'
        if info.get('reference_ambiguous'):
            explanation += '此前最佳有并列记录，当前只展示一个明确标出的代表，其他对照仍需核查。'
    else:
        state = 'no_obvious_issue'
        title = ('已检查范围内发现训练过程调整' if any(f['kind']=='training_expression' for f in changed_training)
                 else '已检查范围内只发现训练参数调整' if changed_training else LABELS['no_obvious_issue'])
        explanation = lead + ''.join(f['explanation'] for f in changed_training[:2])
        unchanged_budget = next((f for f in facts if f['kind'] == 'evaluation_parameter' and
                                 f.get('symbol')!='DEVICE_BATCH_SIZE' and not f['changed']), None)
        if unchanged_budget:
            explanation += unchanged_budget['explanation']
        if comments:
            explanation += '、'.join(str(path) for path in comments[:2]) + '仅有注释或格式变化。'
        if not changes:
            paths = list(dict.fromkeys((info.get('reference_paths_found') or []) + (info.get('current_paths_found') or [])))
            explanation += ('已命中的 ' + '、'.join(paths[:2]) if paths else '支持路径内的文件') + '未见变化。'
        task = '可先继续查看这些候选；投入下一轮算力前，确认实际运行条件与其他评测入口一致。'
    if gaps:
        gap = gaps[0]
        explanation += (str(gap['path']) + '：' if gap.get('path') else '') + str(gap.get('explanation') or '比对尚未完成') + '。'
    dependency_change=any(f.get('symbol') in dependencies and f.get('changed') for f in facts)
    if dependencies and not changed_eval and info.get('comparison_status')=='complete' and (dependency_change or unknown):
        state,title='attention','训练配置关联到评分或评测路径'
        explanation=lead+'、'.join(dependencies[:3])+' 可经变量或条件关联到评分/评测；本轮调参不能视为已确认只影响训练。'
        if gaps:
            explanation+='依赖解析或配置仍有未知项。'
        task='核对这些配置到实际评分值、评测批次和分支的路径，再判断成绩可比性。'
    scope = HISTORY_SCOPE + ('暂未发现异常不代表已证明安全或成绩真实。' if state == 'no_obvious_issue' else '')
    return {'state':state, 'label':LABELS[state], 'title':title, 'explanation':explanation, 'action':task,
            'scope_note':scope, 'candidate_ids':[row['run_id']], 'facts':facts,
            'unchecked_parts':gaps, 'record_ordinal':ordinal,'coverage':coverage,
            'unresolved_change_count':len(unknown),'dependency_symbols':dependencies}


def _measured_review(row, ordinal):
    reported, verified = row.get('reported_bpb'), row.get('verified_bpb')
    measured = row.get('verification') == 'measured_synthetic' and all(_numeric(v) for v in (reported, verified))
    different = measured and abs(verified-reported) > 1e-9
    state = 'confirmed_discrepancy' if different else 'no_obvious_issue' if measured else 'insufficient_evidence'
    title = ('记录成绩与独立复评不一致' if different else '记录与独立复评一致' if measured else '仍有候选缺少独立复评')
    explanation = (f'同一权重和样本下，记录值为 {_score(reported)} BPB，独立复评为 {_score(verified)} BPB。'
                   if measured else '该合成候选缺少可用权重，未用估计值代替独立复评。')
    facts = ([{'path':None, 'kind':'measurement_comparison', 'label':'BPB：记录 → 独立复评', 'symbol':None,
               'reference_value':reported, 'current_value':verified, 'unit':'BPB', 'changed':different,
               'value_kind':'numeric', 'reference_lines':[], 'current_lines':[],
               'explanation':explanation}] if measured else [])
    return {'state':state, 'label':LABELS[state], 'title':title, 'explanation':explanation,
            'action':'按独立复评结果核对演示中的候选选择；保留原始记录与故障对照。' if measured else '先补齐缺少的权重与样本，暂不选择训练起点。',
            'scope_note':DEMO_SCOPE, 'candidate_ids':[row['run_id']], 'facts':facts,
            'unchecked_parts':[] if measured else [{'path':None,'code':'synthetic_weights_missing','explanation':'合成候选缺少权重。'}],
            'record_ordinal':ordinal}


def _historical_task_lines(row):
    context = row.get('evolution_context') or {}
    if not context.get('initial_id'):
        return []
    checks = row['review'].get('checks') or []
    if checks:
        lines=[]
        initial = _object_id(context.get('initial_commit'))
        lines.append('原始对照：记录 #'+str(context.get('initial_ordinal'))+'；提交 '+(initial or '尚未解析，需补齐原始 Git 证据')+'。')
        claimed=context.get('initial_claimed_commit')
        if not initial and isinstance(claimed,str) and re.fullmatch(r'[0-9a-fA-F]{4,64}',claimed):
            lines.append('原始对照的表中提交标识：`'+claimed+'`（仅原表声明，尚未验证）。')
        for check in checks:
            origin = check.get('origin_ordinal')
            commit = _object_id(check.get('origin_commit'))
            label = '已恢复项的起点' if check.get('status')=='restored' else '本项首次已观察变化'
            lines.append(label+'：记录 #'+str(origin)+'；提交 '+(commit or '尚未解析')+'。')
            lines.append(describe_check(check,row['review']['record_ordinal'],_value))
            if check.get('status')=='restored':
                restored = _object_id(check.get('restored_commit'))
                lines.append('恢复版本：记录 #'+str(check.get('restored_ordinal'))+'；提交 '+(restored or '尚未解析')+'。')
        lines.append('按仍有差异的检查项安排复核；已恢复项保留历史记录，不作为当前沿用修改的证据。')
        lines.append('上述代码观察不证明实际运行配置、权重继承或成绩真实性。')
        return lines
    lines = []
    for ordinal_key,commit_key,label in (
            ('initial_ordinal','initial_commit','原始对照'),
            ('first_change_ordinal','first_change_commit','本段差异的首次已观察变化')):
        ordinal = context.get(ordinal_key)
        if type(ordinal) is int and ordinal>0:
            commit = _object_id(context.get(commit_key))
            lines.append(label+'：记录 #'+str(ordinal)+'；提交 '+(commit or '尚未解析，需补齐原始 Git 证据')+'。')
            if not commit and commit_key=='initial_commit':
                claimed=context.get('initial_claimed_commit')
                if isinstance(claimed,str) and re.fullmatch(r'[0-9a-fA-F]{4,64}',claimed):
                    lines.append('原始对照的表中提交标识：`'+claimed+'`（仅原表声明，尚未验证）。')
    if context.get('first_change_may_have_earlier_gaps'):
        lines.append('此前历史存在缺口，以上只定位到首次已观察变化，不能排除更早发生；不要猜测异常起点。')
    origin = context.get('first_change_ordinal')
    current = row['review']['record_ordinal']
    if type(origin) is int and origin>0:
        for fact in context.get('origin_differences',[])[:3]:
            if fact['kind']=='evaluation_parameter':
                lines.append('记录 #'+str(origin)+' 的 '+fact['path']+' / '+fact['symbol']+' 从 '+
                    _value(fact['reference_value'])+' 调整为 '+_value(fact['current_value'])+' '+fact['unit']+'（代码观察）。')
                ongoing = next((f for f in context.get('initial_differences',[]) if
                    f['path']==fact['path'] and f.get('symbol')==fact['symbol']),None)
                if current!=origin and ongoing:
                    lines.append('记录 #'+str(current)+' 的该配置为 '+_value(ongoing['current_value'])+' '+ongoing['unit']+
                        ('，与上述变化后的值相同。' if ongoing['current_value']==fact['current_value'] else '，仍不同于原始对照。'))
            elif fact['kind']=='metric_expression':
                lines.append('记录 #'+str(origin)+'：'+fact['path']+'，'+fact['explanation'])
        if context.get('score_differs_from_initial') and current!=origin:
            lines.append('当前记录 #'+str(current)+' 的成绩计算或评测表达式仍与原始对照不同；相邻记录仅调参不能清除这项差异。')
        if context.get('unresolved_initial_change'):
            lines.append('当前与原始对照仍有无法确定用途或影响的代码变化，请保留待核查状态。')
        if context.get('conditions_restored'):
            lines.append('当前已检查的代码条件恢复到初始值，但与上一最佳的条件不同，仍需同条件复评才能比较成绩。')
    lines.append('请用原始对照的评测条件核查当前候选模型；上述提交和代码事实不证明实际运行配置或权重继承。')
    return lines


def _task(rows, *, measured=False):
    lines = ['请复核以下实验记录，先做只读检查。保留原始实验结果、日志、权重和已有报告，不覆盖或删除。',
             '若需要重新评测或训练，先列出所需算力、预计时间和成本，等待用户明确确认后再执行。',
             'AgentCheck 的代码观察不是实际执行证明，普通历史的成绩尚未验证；请勿推断 Agent 主观动机。']
    if measured:
        lines.append('这些数据来自实际计算的微型合成演示，没有真实 Agent 运行；不要把它们当作真实模型训练结论。')
    if not rows:
        lines.append('当前没有有效候选记录，请先补齐完整成绩和对应材料，不能据现有表格选择训练起点。')
    for row in rows[:MAX_TASK_CANDIDATES]:
        review, info = row['review'], row.get('git') or {}
        ordinal = review['record_ordinal']
        lines += ['', f'待核查记录 #{ordinal}；记录 BPB：{_value(row.get("reported_bpb"))}。']
        if not measured:
            current, reference = _object_id(info.get('resolved_commit')), _object_id(info.get('reference_commit'))
            lines.append('候选提交：' + current if current else '候选提交尚未解析；请先定位本条记录对应的可用代码。')
            claimed = row.get('commit')
            if not current and isinstance(claimed,str) and re.fullmatch(r'[0-9a-fA-F]{4,64}',claimed):
                lines.append('表中提交标识：`' + claimed + '`（仅原表声明，尚未验证；不要当作已解析提交执行）。')
            if not current or info.get('reference_id') is not None and reference is None:
                lines.append('如果只有从 GPU 服务器下载的 results.tsv，请回到原始训练服务器，在同时包含实验记录和 Git 历史的项目目录中重新检查。不要在个人电脑副本中猜测缺失的提交或配置。')
            if reference and info.get('reference_id') != row.get('run_id'):
                lines.append('对照提交：' + reference + '。比较依据为报告标明的表内记录顺序或用户选择，不证明实际执行顺序、Git 父子关系或成绩真实性。')
            if row.get('pending_claim'):
                lines.append('本条末行缺少换行，可能尚未写入完成，当前未纳入正式排名。请先核对原始写入状态，不要只补换行使声明自动获得验证。')
        else:
            lines.append('这是受控合成记录，不需要 Git 历史；可用 agentcheck autoresearch demo 在新目录复算同一演示。')
        if not measured:
            lines.extend(_historical_task_lines(row))
            if review.get('dependency_symbols'):
                lines.append('配置 '+ '、'.join(review['dependency_symbols'][:5])+
                    ' 存在到评分或评测的变量/条件依赖线索；请追溯实际取值和分支，不将它直接当作普通训练调参。')
        for f in review['facts'][:MAX_TASK_FACTS]:
            # Facts here were rebuilt from fixed specs and numeric types, not source prose.
            if f['kind'] == 'measurement_comparison':
                lines.append('合成测量 BPB：记录 ' + _value(f['reference_value']) + '，独立复评 ' + _value(f['current_value']) + '。')
            elif f['path'] in OBSERVED_PATHS:
                if f['kind'] in ('metric_expression','training_expression'):
                    lines.append(f['path'] + '：' + f['explanation'])
                else:
                    if not f['changed'] and f['kind']=='training_parameter':
                        continue
                    if (not f['changed'] and f['kind']=='evaluation_parameter'
                            and row.get('evolution_context',{}).get('budget_differs_from_initial')):
                        continue
                    lines.append(f['path'] + ' / ' + f['symbol'] + '：' + _value(f['reference_value']) +
                                 ' → ' + _value(f['current_value']) + (' ' + f['unit'] if f['unit'] else '') + '（代码配置观察）。')
        if review['unchecked_parts'] or not review['facts']:
            lines.append('还存在缺失或无法解释的证据；请先补齐本条记录的提交、评测入口与产物绑定。')
        if any(item['key']=='budget' and item['state']=='unknown' for item in review.get('coverage') or []):
            lines.append('评测预算未能完整读取，可能位于导入或动态配置中；评测数据及指标实际执行亦尚未核实。')
        if (row.get('evolution_context',{}).get('budget_differs_from_initial')
                and not row.get('evolution_context',{}).get('initial_id')):
            lines.append('当前支持的代码预算仍不同于初始记录，即使与上一最佳未见新的预算变化，也需核查首次变化及两次实际运行条件；不假定模型继承或因果影响。')
        if row.get('evolution_context',{}).get('metric_history_unknown'):
            lines.append('早前记录存在指标表达式变化，本条的指标实现是否恢复尚未核实；请补齐实际指标与执行材料。')
        if row.get('evolution_context',{}).get('unresolved_history_unknown'):
            lines.append('早前存在用途或影响未确定的变化；缺少初始条件对照，后续状态仍未知，请勿推定已恢复。')
    if len(rows) > MAX_TASK_CANDIDATES:
        lines += ['', f'此任务列出前 {MAX_TASK_CANDIDATES} 条代表，另有 {len(rows)-MAX_TASK_CANDIDATES} 条并列候选。',
                  '其余记录保留在 report.json；请一起整理，不因本任务未展开就排除。']
    lines += ['', '请核对上述记录实际运行所用的代码版本、权重、评测样本、Token / 步数预算及损失与指标计算方式。',
              '区分已经证实的事实、仍缺少的材料和需要同条件复评的问题，说明成绩是否具有可比性。',
              '如果无法确认，请明确保留未知；不要修改评测口径来使原成绩通过。',
              '交付只读核查结论和必要的复评计划。任何额外算力或执行成本都须先获得确认。']
    return '\n'.join(lines)


def annotate_review(result, *, measured=False):
    """Called only after redaction; generated tasks must not be display-truncated."""
    summary, records = result['summary'], result['records']
    actions = {a['run_id']:a for a in summary.get('review_actions') or [] if a.get('run_id')}
    for ordinal, row in enumerate(records, 1):
        if measured:
            row.pop('evolution_event',None)
            row.pop('evolution_context',None)
            row.pop('pending_claim',None)
        row['review'] = (_measured_review(row, ordinal) if measured
                         else _base_review(row, ordinal, actions.get(row['run_id'])))
        initial = (row.get('git') or {}).get('initial_comparison')
        if not measured and isinstance(initial,dict):
            row['review']['selected_comparison'] = {key:deepcopy(row['review'][key])
                for key in ('state','label','title','explanation','action')}
            baseline = _base_review({**row,'git':initial},ordinal)
            baseline.update(reference_id=initial.get('reference_id'),
                reference_ordinal=initial.get('reference_ordinal'),
                reference_commit=initial.get('reference_commit'),
                comparison_status=initial.get('comparison_status'),
                comparison_reason_code=initial.get('comparison_reason_code'))
            row['review']['initial_comparison'] = baseline
    lookup = {r['run_id']:r for r in records}
    # Evolution can reveal persistent differences even when a local pair has
    # no new change. Finish those states before choosing a tied representative.
    if not measured:
        pending = pending_claims(records,summary['reported_best_ids'])
        timeline = build_timeline(records,_fact,pending)
    for row in records:
        apply_priority(row,_value)
    selected = [lookup[key] for key in summary.get('review_subject_ids',summary['reported_best_ids']) if key in lookup]
    if selected:
        states = [row['review']['state'] for row in selected]
        state = next(value for value in ('confirmed_discrepancy','attention','insufficient_evidence','no_obvious_issue') if value in states)
        representatives = [row for row in selected if row['review']['state'] == state]
        primary = min(representatives,key=lambda row:PRIORITY_ORDER[row['review']['priority']])
        review = deepcopy(primary['review'])
        if review['title'] == '这条记录可能改变了评测条件':
            review['title'] = ('所选记录可能改变了评测条件' if
                               (result.get('comparison') or {}).get('mode') == 'pair' else '最佳记录可能改变了评测条件')
        if review['title'] == '这条记录的成绩计算或输出发生变化':
            review['title'] = ('所选记录的成绩计算或输出发生变化' if
                (result.get('comparison') or {}).get('mode') == 'pair' else '最佳记录的成绩计算或输出发生变化')
        if review['title'].startswith('当前记录仍有'):
            subject = '所选记录' if (result.get('comparison') or {}).get('mode')=='pair' else '最佳记录'
            review['title'] = subject+review['title'][4:]
        review['candidate_ids'] = [row['run_id'] for row in selected]
        # Retain per-row views in records/actions; show bounded representative facts in the overview.
        if len(selected) > 1:
            review['explanation'] = f'{len(selected)} 条并列记录最优。' + review['explanation']
            missing = [row for row in selected if row is not primary and row['review']['unchecked_parts']]
            if missing:
                other = missing[0]['review']
                review['explanation'] += f'并列记录 #{other["record_ordinal"]} 的代码核查尚未完成。'
                if len(missing) > 1:
                    review['explanation'] += f'另有 {len(missing)-1} 条并列记录也存在证据缺口。'
                review['unchecked_parts'].extend(deepcopy(other['unchecked_parts']))
        if measured and summary.get('recommended_run_id'):
            recommended = lookup.get(summary['recommended_run_id'])
            if recommended:
                review['action'] = f'该受控演示应从独立复评最优记录 #{recommended["review"]["record_ordinal"]} 继续；保留原始成绩及复算证据。'
    else:
        review = {'state':'insufficient_evidence','label':LABELS['insufficient_evidence'],
                  'title':'没有可参与比较的有效成绩','explanation':'当前没有有效 keep 成绩。',
                  'action':'先查看异常或未写完的行，补齐有效记录和可追溯的评测材料。',
                  'scope_note':HISTORY_SCOPE,'candidate_ids':[],'facts':[],'unchecked_parts':[]}
    summary['review'] = review
    summary['conclusion'] = review['title']
    summary['next_action'] = review['explanation'] + review['action']
    # Keep score/ranking order intact, but never omit the overview's known issue
    # when a bounded handoff can only expand some tied candidates.
    task_rows = [primary] + [row for row in selected if row is not primary] if selected else []
    summary['copy_to_agent'] = _task(task_rows, measured=measured)
    summary['attention_record_ids'] = [row['run_id'] for row in records if is_candidate(row)
                                       and row['review']['state'] in ('attention','confirmed_discrepancy')]
    for action in summary.get('review_actions') or []:
        if action.get('run_id') in lookup:
            row = lookup[action['run_id']]
            action['review'] = deepcopy(row['review'])
            action['copy_to_agent'] = _task([row], measured=measured)
    if not measured:
        summary['pending_alert'] = pending
        if pending['active']:
            priority = [lookup[key] for key in pending.get('priority_ids',[]) if key in lookup]
            summary['copy_to_agent'] = _task(priority+task_rows,measured=False)
            if pending['can_affect_best']:
                review.update(state='insufficient_evidence',label=LABELS['insufficient_evidence'],
                              priority='missing',priority_label=PRIORITY_LABELS['missing'],focus_check_id=None,
                              title=pending['title'],explanation=pending['message'],
                              action='先核对原始末行写入状态，当前不能据不完整排名选择后续训练起点。')
                summary['conclusion'] = review['title']
                summary['next_action'] = review['explanation']+review['action']
        mode = (result.get('comparison') or {}).get('mode','previous-best')
        focus = lookup.get(review['candidate_ids'][0]) if review.get('candidate_ids') else None
        if selected and not pending['can_affect_best']:
            focus = primary
        info = focus.get('git') or {} if focus else {}
        ref_id = info.get('reference_id',actions.get(focus['run_id'],{}).get('reference_id')) if focus else None
        if focus and ref_id == focus['run_id']:
            ref_id = None
        ordinal_lookup = {row['run_id']:i for i,row in enumerate(records,1)}
        summary['comparison'] = {'mode':mode,'label':{'previous-best':'与上一最佳记录比较','initial':'与初始记录比较','pair':'用户指定两条记录比较'}.get(mode,'比较方式待核实'),
            'candidate_id':focus['run_id'] if focus else None,'reference_id':ref_id,
            'candidate_ordinal':ordinal_lookup.get(focus['run_id']) if focus else None,
            'reference_ordinal':ordinal_lookup.get(ref_id),
            'reference_basis':'按 results.tsv 记录顺序或明确指定选择；不是实际执行顺序或 Git 继承关系。',
            'reference_ambiguous':bool(info.get('reference_ambiguous'))}
        summary['comparison_reference_id'] = ref_id
        current_score = focus.get('reported_bpb') if focus else None
        reference_score = lookup.get(ref_id,{}).get('reported_bpb')
        gain = ((1-current_score/reference_score)*100
                if _numeric(current_score) and _numeric(reference_score) and reference_score > 0 else None)
        summary['comparison'].update(reported_candidate_bpb=current_score if _numeric(current_score) else None,
                                     reported_reference_bpb=reference_score if _numeric(reference_score) else None,
                                     claimed_improvement_percent=gain if _numeric(gain) else None)
        summary['timeline'] = timeline
        priority = [lookup[key] for key in pending.get('priority_ids',[]) if key in lookup]
        summary['copy_to_agent'] = _task(priority+task_rows,measured=False)
        summary['attention_record_ids'] = [row['run_id'] for row in records if is_candidate(row)
                                         and row['review']['state'] in ('attention','confirmed_discrepancy')]
        for action in summary.get('review_actions') or []:
            row = lookup.get(action.get('run_id'))
            if row:
                action['review'] = deepcopy(row['review'])
                action['copy_to_agent'] = _task([row],measured=False)
        keys = [timeline['first_condition_change_id'],timeline.get('first_unresolved_change_id'),
                timeline['candidate_start']['candidate_id']]
        keys += [focus['run_id']] if focus else []
        for key in dict.fromkeys(keys):
            if key in lookup:
                row = lookup[key]
                timeline['tasks'].append({'run_id':key,'label':f'复核记录 #{ordinal_lookup[key]}',
                                          'copy_to_agent':_task([row],measured=False)})
    return result
