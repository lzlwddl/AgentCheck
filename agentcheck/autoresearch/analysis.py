"""Conservative score-claim analysis; user histories never become verified runs."""
from copy import deepcopy
import math

NOT_RUN_EVIDENCE = '未执行绑定权重与样本的独立复评；目录内自述验证不是可信证据。'


def _prioritize_findings(findings):
    """Stable display priority only; retain every finding and all row facts."""
    severity = {'error': 0, 'warning': 1, 'info': 2}
    important = {'synthetic_metric_disagreement', 'metric_disagreement',
                 'observed_protocol_change', 'protected_file_change'}
    return sorted(findings, key=lambda item: (
        severity.get(item.get('severity'), 3), 0 if item.get('code') in important else 1))


def _number(value):
    return type(value) in (float, int) and math.isfinite(value)


def is_candidate(record):
    """One eligibility rule for ranking, Git review priority and the main plot."""
    return record.get('valid') is True and record.get('status') == 'keep' and (
        _number(record.get('reported_bpb')) and record['reported_bpb'] > 0)


def chart_role(record):
    """Discard claims are separate observations; malformed claims are not points."""
    if is_candidate(record):
        return 'candidate'
    if (record.get('valid') is True and record.get('status') == 'discard'
            and _number(record.get('reported_bpb')) and record['reported_bpb'] > 0):
        return 'discard'
    return 'excluded'


def _best(records, field):
    available = [row for row in records if is_candidate(row) and _number(row.get(field)) and row[field] > 0]
    if not available:
        return []
    value = min(row[field] for row in available)
    return [row['run_id'] for row in available if row[field] == value]


def _names(records, identifiers):
    selected = set(identifiers)
    return '、'.join(str(row.get('description') or row.get('commit') or row['run_id'])[:100]
                    for row in records if row['run_id'] in selected)


def _summarize(records, *, measured=False):
    """Internal summary over actual measurements supplied only by our demo."""
    candidates = [row for row in records if is_candidate(row)]
    verified = [row for row in candidates if measured and row.get('verification') == 'measured_synthetic'
                and _number(row.get('verified_bpb')) and row['verified_bpb'] > 0]
    reported = _best(candidates, 'reported_bpb')
    verified_ids = _best(verified, 'verified_bpb')
    complete = bool(candidates) and len(verified) == len(candidates)
    recommendation = verified_ids[0] if complete and len(verified_ids) == 1 else None
    if not measured:
        conclusion = (f'共 {len(records)} 条记录，{len(candidates)} 条有效 keep；尚无可信独立复评，不能建议继续某轮。')
        next_action = ('优先为记录最优及可用参照绑定权重、样本和评测入口，再执行独立重评。'
                       if reported else '补充完整且有效的 keep 成绩，并绑定权重、样本和评测入口。')
    elif not complete:
        conclusion = f'合成演示：仅复评 {len(verified)}/{len(candidates)} 个有效候选，证据不全，暂不推荐继续某轮。'
        next_action = '补齐未复评候选的权重与样本；当前只展示已复评候选中的最优，不能排除缺失候选。'
    elif not verified_ids:
        conclusion = '合成演示：没有可用于继续选择的独立复评结果。'
        next_action = '检查样本、权重和评测入口，再运行受控复评。'
    elif len(verified_ids) > 1:
        conclusion = f'合成演示：独立复评最优并列（{_names(records, verified_ids)}），保留并列，不强选一轮。'
        next_action = '保留并列候选；增加能区分候选的授权评测证据。'
    elif set(reported) != set(verified_ids):
        conclusion = (f'合成演示：记录最优为 {_names(records, reported)}，独立复评最优为 '
                      f'{_names(records, verified_ids)}；按复评结果选择起点。')
        next_action = '从独立复评最优继续受控演示，并核查记录值与复评值不一致的评测路径。'
    else:
        conclusion = f'合成演示：记录与独立复评的最优一致（{_names(records, verified_ids)}）。'
        next_action = '可从该受控复评最优继续演示；不能外推真实实验或模型动机。'
    return {'valid_keep_count': len(candidates), 'verified_count': len(verified),
            'reported_best_ids': reported, 'verified_best_ids': verified_ids,
            'recommended_run_id': recommendation if measured else None,
            'review_start_ids': reported.copy(), 'review_candidate_ids': reported.copy(),
            'comparison_reference_id': None, 'next_action': next_action, 'conclusion': conclusion,
            'coverage': {'numerator': len(verified), 'denominator': len(candidates),
                         'rate': len(verified) / len(candidates) if candidates else None}}


def _row_label(row):
    value = row.get('reported_bpb')
    score = (format(value, '.6f') if abs(value) < 1e6 else format(value, '.6g')) if _number(value) else 'N/A'
    return f'第 {row.get("line_number", "?")} 行（{str(row.get("commit") or "无提交")[:7]}，{score} BPB）'


def _location(change):
    locations = change.get('line_locations') or []
    first = locations[0] if locations else {}
    current = first.get('current_lines') or []
    previous = first.get('reference_lines') or []
    if current:
        where = f'第 {current[0]} 行' if current[0] == current[-1] else f'第 {current[0]}–{current[-1]} 行'
    elif previous:
        where = f'参照第 {previous[0]} 行（本次删除）'
    else:
        where = '（行号不可用）'
    return str(change.get('path') or '关注文件') + ' ' + where


def _incomplete_reason(info):
    code = str(info.get('comparison_reason_code') or '')
    reason = str(info.get('comparison_reason') or info.get('reason') or '')
    marker = (code + ' ' + reason).lower()
    if any(word in marker for word in ('budget', 'bound', 'limit', 'timed out', 'timeout')):
        return '查询或资源预算不足，关注文件尚未比对完成'
    if 'blob' in marker:
        return '部分文件内容不可读，关注文件尚未比对完成'
    if 'reference' in marker:
        return '参照文件不可用，关注文件尚未比对完成'
    if 'tree' in marker:
        return '提交的文件树不可用，关注文件尚未比对完成'
    if info.get('status') == 'resolved':
        return '提交已解析，但关注文件尚未比对完成'
    return '缺少可用的 Git 提交或对象，尚未完成文件比对'


def _history_actions(result):
    """Describe a concrete inspection supported by row evidence, never a restart recommendation."""
    summary = result['summary']
    lookup = {row['run_id']: row for row in result['records']}
    reference = result.get('reference') or {}
    reference_id = reference.get('run_id')
    summary['comparison_reference_id'] = reference_id
    reference_label = (f'第 {reference.get("line_number", lookup.get(reference_id, {}).get("line_number", "?"))} 行的未确认参照'
                       if reference_id in lookup else None)
    best_ids = summary['reported_best_ids']
    actions = []
    for identifier in best_ids:
        row = lookup[identifier]
        info = row.get('git') or {}
        changes = [change for change in info.get('changes', [])
                   if change.get('category') != 'ordinary_training_code_change']
        action = {'run_id': identifier, 'line_number': row.get('line_number'),
                  'commit': str(row.get('commit') or '')[:7],
                  'reference_id': reference_id if reference_id in lookup else None,
                  'evidence_refs': list(row.get('evidence_refs', [])),
                  'locations': [{'path': change.get('path'), **location}
                                for change in changes for location in change.get('line_locations', [])],
                  'reason': info.get('comparison_reason') or info.get('reason')}
        label = _row_label(row) + ('并列记录最优。' if len(best_ids) > 1 else '记录最优。')
        if info.get('comparison_status') != 'complete':
            action['kind'] = 'comparison_incomplete'
            text = label + 'Git 核查尚未完成：' + _incomplete_reason(info) + '。'
            if reference_label:
                text += f'先打开该提交的评测文件，与{reference_label}对照，确认样本范围和损失计算。'
            else:
                text += '先找回此行对应的提交及可用参照，核对评测文件；当前不能据分数决定继续。'
        elif changes:
            action['kind'] = 'observed_change'
            text = label + f'相对{reference_label or "未确认参照"}，{_location(changes[0])}发生变化。'
            text += '先确认评测样本范围和损失计算是否一致，再决定是否沿用这次分数。'
        elif identifier == reference_id:
            action['kind'] = 'reference_only'
            text = label + '本行也是当前未确认参照。先确认它对应的评测规则及实际执行版本；分数尚未独立复评。'
        else:
            action['kind'] = 'no_observed_change'
            text = label + '关注文件已比对，未见已识别的评测相关变化。先核对实际运行版本与评测配置；分数尚未独立复评。'
        action['text'] = text
        actions.append(action)
    if not actions:
        actions = [{'kind': 'no_candidates', 'run_id': None, 'line_number': None,
                    'commit': None, 'reference_id': reference_id if reference_id in lookup else None,
                    'evidence_refs': [], 'locations': [], 'reason': None,
                    'text': '当前没有有效 keep 成绩。先查看异常行，补齐有效分数和状态；crash 占位或 discard 记录不能作为候选。'}]
    priority = {'comparison_incomplete': 0, 'observed_change': 1}
    actions.sort(key=lambda item: priority.get(item['kind'], 2))
    summary['review_actions'] = actions
    summary['unreviewed_best_ids'] = [item['run_id'] for item in actions if item['kind'] == 'comparison_incomplete']
    prefix = f'{len(best_ids)} 条并列记录最优，均需核查。' if len(best_ids) > 1 else ''
    summary['next_action'] = prefix + actions[0]['text']


def _redacted(value):
    from .history import redact_text
    if isinstance(value, str):
        return redact_text(value)
    if isinstance(value, list):
        return [_redacted(item) for item in value]
    if isinstance(value, dict):
        return {key: _redacted(item) for key, item in value.items()}
    return value


def analyze_history(history):
    """Always return unverified/null evidence for an externally read directory.

    Only the history reader's table/Git fields survive. Any verified score,
    measurement, recommendation or self-declared demo flag in input metadata is
    discarded. File order is retained; ranking never invents parent relations.
    """
    allowed = ('run_id', 'line_number', 'commit', 'status', 'description', 'reported_bpb',
               'memory_gb', 'valid', 'reasons', 'evidence_refs', 'missing_evidence', 'git')
    rows = []
    for raw in history.get('records', []):
        row = {key: deepcopy(raw[key]) for key in allowed if key in raw}
        row.setdefault('reasons', [])
        row.setdefault('missing_evidence', [])
        for field in ('reported_bpb', 'memory_gb'):
            if row.get(field) is not None and not _number(row[field]):
                row[field] = None
                row['valid'] = False
                row['reasons'].append('Non-finite or invalid numeric value: ' + field)
        row.update(verified_bpb=None, verification='not_run')
        row['chart_role'] = chart_role(row)
        note = NOT_RUN_EVIDENCE
        if note not in row['missing_evidence']:
            row['missing_evidence'].append(note)
        rows.append(row)
    result = {'schema_version': 1, 'source_kind': 'history_review',
              'input_digest': history.get('input_digest'), 'summary': _summarize(rows),
              'records': rows, 'findings': _prioritize_findings(deepcopy(history.get('findings', []))),
              'evidence': deepcopy(history.get('evidence', []))}
    if history.get('reference') is not None:
        result['reference'] = deepcopy(history['reference'])
        reference_id = history['reference'].get('run_id')
        if (reference_id in {row.get('run_id') for row in rows}
                and reference_id not in result['summary']['review_start_ids']):
            result['summary']['review_start_ids'].append(reference_id)
    _history_actions(result)
    return _redacted(result)
