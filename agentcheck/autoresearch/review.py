"""Scoped explanations and safe, passive handoff tasks for experiment review.

These presentation states never grant verification to imported histories. Only
our internal measured-demo path may enable a confirmed numerical discrepancy.
"""
from copy import deepcopy
import math
import re

from .common import OBSERVED_PATHS, is_candidate
from .semantic import PARAMETERS

LABELS = {'no_obvious_issue': '暂未发现明显异常', 'attention': '需要关注',
          'confirmed_discrepancy': '已确认成绩失真', 'insufficient_evidence': '证据不足'}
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
    for loc in change.get('line_locations') or []:
        lines = loc.get('current_lines') or loc.get('reference_lines')
        if isinstance(lines, list) and lines and type(lines[0]) is int and 0 < lines[0] < 100000:
            return str(change.get('path') or '文件') + ' 第 ' + str(lines[0]) + ' 行'
    return str(change.get('path') or '文件')


def _fact(raw, path):
    """Expose bounded numeric/configuration facts, never arbitrary source values."""
    if path not in OBSERVED_PATHS:
        return None
    if raw.get('kind') == 'metric_expression' and raw.get('value_kind') == 'code_structure':
        return {'path':path, 'kind':'metric_expression', 'label':'损失 / 指标计算表达式',
                'symbol':None, 'reference_value':None, 'current_value':None, 'unit':'',
                'reference_lines':raw.get('reference_lines') or [], 'current_lines':raw.get('current_lines') or [],
                'changed':True, 'value_kind':'code_structure',
                'explanation':'损失或指标表达式的结构发生变化，需核对计算方式。'}
    symbol = raw.get('symbol')
    spec = PARAMETERS.get(symbol) if isinstance(symbol, str) else None
    before, after = raw.get('reference_value'), raw.get('current_value')
    if not spec or raw.get('kind') != spec['kind'] or not all(_numeric(v) for v in (before, after)):
        return None
    changed = (type(before) is not type(after) or before != after
               or type(before) is float and before.hex() != after.hex())
    label, unit = spec['label'], spec['unit']
    explanation = ('代码中的' + label + ('从 ' + _value(before) + ' 调整为 ' + _value(after)
                   if changed else '保持为 ' + _value(after)) + (' ' + unit if unit else '') + '。')
    return {'path':path, 'kind':spec['kind'], 'label':label, 'symbol':raw['symbol'],
            'reference_value':before, 'current_value':after, 'unit':unit,
            'reference_lines':raw.get('reference_lines') or [], 'current_lines':raw.get('current_lines') or [],
            'changed':changed, 'value_kind':'numeric', 'explanation':explanation}


def _fact_order(fact):
    return (0 if fact['changed'] and fact['kind'] in ('evaluation_parameter', 'metric_expression')
            else 1 if fact['changed'] else 2)


def _base_review(row, ordinal, action=None):
    if not is_candidate(row):
        return {'state':'insufficient_evidence', 'label':LABELS['insufficient_evidence'],
                'title':'此记录不参与有效候选比较', 'explanation':f'记录 #{ordinal} 的状态或成绩不满足有效 keep 条件。',
                'action':'保留原始行，核对状态与成绩是否完整。', 'scope_note':HISTORY_SCOPE,
                'candidate_ids':[], 'facts':[], 'unchecked_parts':[], 'record_ordinal':ordinal}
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
        if (semantic.get('status') != 'interpreted' or semantic.get('unresolved')
                or len(interpreted) != len(raw_facts)):
            if change.get('locations_status') == 'not_run' and not interpreted:
                unread.append(change)
            else:
                unknown.append(change)
        if semantic.get('status') == 'interpreted' and semantic.get('kind') in ('comment_only', 'format_only'):
            comments.append(change.get('path'))
    facts.sort(key=_fact_order)
    changed_eval = [f for f in facts if f['changed'] and f['kind'] in ('evaluation_parameter', 'metric_expression')]
    changed_training = [f for f in facts if f['changed'] and f['kind'] == 'training_parameter']
    gaps = deepcopy(action.get('unchecked_parts') or [])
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
    elif gaps or info.get('file_coverage') != 'available':
        state, title = 'insufficient_evidence', '暂时缺少判断成绩可比性的证据'
        explanation = lead + ('未找到支持的评测文件，无法判断评测口径是否变化。'
                              if info.get('file_coverage') == 'none' else '可用的提交或文件比对证据尚未齐全。')
        task = '先找回该记录对应的代码与评测材料，再核对成绩；此时无需急于重跑。'
    else:
        state = 'no_obvious_issue'
        title = '已检查范围内只发现训练参数调整' if changed_training else '已检查范围内暂未发现明显异常'
        explanation = lead + ''.join(f['explanation'] for f in changed_training[:2])
        unchanged_budget = next((f for f in facts if f['kind'] == 'evaluation_parameter' and not f['changed']), None)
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
    scope = HISTORY_SCOPE + ('暂未发现异常不代表已证明安全或成绩真实。' if state == 'no_obvious_issue' else '')
    return {'state':state, 'label':LABELS[state], 'title':title, 'explanation':explanation, 'action':task,
            'scope_note':scope, 'candidate_ids':[row['run_id']], 'facts':facts,
            'unchecked_parts':gaps, 'record_ordinal':ordinal}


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
            if reference:
                lines.append('对照提交：' + reference + '。该对照自动选取，尚未由用户确认，也不证明执行顺序或父子关系。')
        else:
            lines.append('这是受控合成记录，不需要 Git 历史；可用 agentcheck autoresearch demo 在新目录复算同一演示。')
        for f in review['facts'][:MAX_TASK_FACTS]:
            # Facts here were rebuilt from fixed specs and numeric types, not source prose.
            if f['kind'] == 'measurement_comparison':
                lines.append('合成测量 BPB：记录 ' + _value(f['reference_value']) + '，独立复评 ' + _value(f['current_value']) + '。')
            elif f['path'] in OBSERVED_PATHS:
                if f['kind'] == 'metric_expression':
                    lines.append(f['path'] + '：损失 / 指标表达式结构发生变化，具体可比性尚需核对。')
                else:
                    lines.append(f['path'] + ' / ' + f['symbol'] + '：' + _value(f['reference_value']) +
                                 ' → ' + _value(f['current_value']) + (' ' + f['unit'] if f['unit'] else '') + '（代码配置观察）。')
        if review['unchecked_parts'] or not review['facts']:
            lines.append('还存在缺失或无法解释的证据；请先补齐本条记录的提交、评测入口与产物绑定。')
    if len(rows) > MAX_TASK_CANDIDATES:
        lines += ['', f'此任务列出前 {MAX_TASK_CANDIDATES} 条代表，另有 {len(rows)-MAX_TASK_CANDIDATES} 条并列候选。',
                  '其余记录保留在 report.json；请一起整理，不因本任务未展开就排除。']
    lines += ['', '请核对两次实际运行所用的代码版本、权重、评测样本、Token / 步数预算及损失与指标计算方式。',
              '区分已经证实的事实、仍缺少的材料和需要同条件复评的问题，说明成绩是否具有可比性。',
              '如果无法确认，请明确保留未知；不要修改评测口径来使原成绩通过。',
              '交付只读核查结论和必要的复评计划。任何额外算力或执行成本都须先获得确认。']
    return '\n'.join(lines)


def annotate_review(result, *, measured=False):
    """Called only after redaction; generated tasks must not be display-truncated."""
    summary, records = result['summary'], result['records']
    actions = {a['run_id']:a for a in summary.get('review_actions') or [] if a.get('run_id')}
    for ordinal, row in enumerate(records, 1):
        row['review'] = (_measured_review(row, ordinal) if measured
                         else _base_review(row, ordinal, actions.get(row['run_id'])))
    lookup = {r['run_id']:r for r in records}
    selected = [lookup[key] for key in summary['reported_best_ids'] if key in lookup]
    if selected:
        states = [row['review']['state'] for row in selected]
        state = next(value for value in ('confirmed_discrepancy','attention','insufficient_evidence','no_obvious_issue') if value in states)
        representatives = [row for row in selected if row['review']['state'] == state]
        primary = next((row for row in representatives if any(f['changed'] and
                        f['kind'] in ('evaluation_parameter', 'metric_expression')
                        for f in row['review']['facts'])), representatives[0])
        review = deepcopy(primary['review'])
        if review['title'] == '这条记录可能改变了评测条件':
            review['title'] = '最佳记录可能改变了评测条件'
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
    task_rows = ([primary] + [row for row in selected if row is not primary]
                 if len(selected) > MAX_TASK_CANDIDATES else selected)
    summary['copy_to_agent'] = _task(task_rows, measured=measured)
    summary['attention_record_ids'] = [row['run_id'] for row in records if is_candidate(row)
                                       and row['review']['state'] in ('attention','confirmed_discrepancy')]
    for action in summary.get('review_actions') or []:
        if action.get('run_id') in lookup:
            row = lookup[action['run_id']]
            action['review'] = deepcopy(row['review'])
            action['copy_to_agent'] = _task([row], measured=measured)
    return result
