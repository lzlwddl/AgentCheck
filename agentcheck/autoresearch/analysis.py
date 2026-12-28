"""Conservative score-claim analysis; user histories never become verified runs."""
from copy import deepcopy
import re

from .common import (OBSERVED_PATHS, add_gap, chart_role, finite_number as _number,
                     is_candidate, redact_text)

NOT_RUN_EVIDENCE = '未执行绑定权重与样本的独立复评；目录内自述验证不是可信证据。'


def _prioritize_findings(findings):
    """Stable display priority only; retain every finding and all row facts."""
    severity = {'error': 0, 'warning': 1, 'info': 2}
    important = {'synthetic_metric_disagreement', 'metric_disagreement',
                 'observed_protocol_change', 'protected_file_change'}
    return sorted(findings, key=lambda item: (
        severity.get(item.get('severity'), 3), 0 if item.get('code') in important else 1))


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
    code = str(info.get('code') or info.get('comparison_reason_code') or '')
    reason = str(info.get('comparison_reason') or info.get('reason') or '')
    marker = (code + ' ' + reason).lower()
    exact = {'blob_binary': '文件是二进制内容，无法比较文本行',
             'blob_invalid_utf8': '文件不是有效 UTF-8，无法定位文本行',
             'file_mode_unsupported': '文件类型不受支持，未比对内容',
             'locations_unavailable': '文件已变化，但未确定可用的行号',
             'blob_resource_bound': '文件大小超出比对上限'}
    if code in exact:
        return exact[code]
    if 'locations_truncated' in marker:
        return '变化位置超过输出上限，已优先保留评测相关片段'
    if 'line' in marker and any(word in marker for word in ('bound', 'limit')):
        return '文件行数超出比对上限'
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


def _change_order(change):
    locations = change.get('line_locations') or []
    relevant = [item for item in locations
                if item.get('category', change.get('category')) != 'ordinary_training_code_change']
    return 0 if relevant else 1 if change.get('category') != 'ordinary_training_code_change' else 2


def _inspection_commands(info, changes):
    """Commands are text only, built exclusively from resolved IDs and fixed paths."""
    current, previous = info.get('resolved_commit'), info.get('reference_commit')
    if not all(isinstance(value, str) and re.fullmatch(r'(?:[0-9a-f]{40}|[0-9a-f]{64})', value)
               for value in (current, previous)):
        return []
    paths = list(dict.fromkeys(item.get('path') for item in changes if item.get('path') in OBSERVED_PATHS))
    return [{'path': path, 'label': '在本地仓库核对 ' + path,
             'command': ('GIT_NO_LAZY_FETCH=1 GIT_NO_REPLACE_OBJECTS=1 git --no-pager '
                         '-c core.fsmonitor=false diff --no-ext-diff --no-textconv '
                         + previous + ' ' + current + ' -- ' + path)} for path in paths]


def _history_action(row, reference_id, reference_label, tied):
    info = row.get('git') or {}
    changes = sorted(info.get('changes', []), key=_change_order)
    coverage = info.get('file_coverage', 'available' if changes else 'unknown')
    paths = list(dict.fromkeys((info.get('reference_paths_found') or []) +
                              (info.get('current_paths_found') or [])))
    paths_label = '、'.join(paths[:2]) + (f'等 {len(paths)} 个支持文件' if len(paths) > 2 else '')
    incomplete = info.get('comparison_status') != 'complete'
    unchecked = [dict(item) for item in info.get('comparison_issues', [])]
    if incomplete and not unchecked:
        unchecked = [{'path': None, 'code': info.get('comparison_reason_code') or 'git_unavailable',
                      'reason': info.get('comparison_reason') or info.get('reason')}]
    for item in unchecked:
        item['explanation'] = _incomplete_reason({'status': info.get('status'), **item})
    facts = [{'path': item.get('path'), 'category': item.get('category'),
              'locations': list(item.get('line_locations') or [])} for item in changes]
    action = {'run_id': row['run_id'], 'line_number': row.get('line_number'),
              'commit': str(row.get('commit') or '')[:7], 'reference_id': reference_id,
              'evidence_refs': list(row.get('evidence_refs', [])),
              'locations': [{'path': change.get('path'), **location}
                            for change in changes for location in change.get('line_locations', [])],
              'observed_facts': facts, 'unchecked_parts': unchecked,
              'inspection_commands': _inspection_commands(info, changes),
              'file_coverage': coverage, 'reason': info.get('comparison_reason') or info.get('reason')}
    label = _row_label(row) + ('并列记录最优。' if tied else '记录最优。')
    sentences = []
    if reference_id is None and not changes and coverage == 'available' and not incomplete:
        sentences.append('没有不同记录可供比较，不能用自身相同来证明评测条件未变。')
        kind = 'no_distinct_reference'
    elif changes:
        change = changes[0]
        sentences.append(f'相对{reference_label or "未确认参照"}，{_location(change)}有变化。')
        if change.get('category') == 'ordinary_training_code_change':
            sentences.append('改动行未直接命中评测关键词，间接影响需人工核查。')
        if len(changes) > 1:
            sentences.append(f'另有 {len(changes) - 1} 个文件变化，详见定位。')
        kind = 'observed_change_partial' if incomplete else 'observed_change'
    elif coverage == 'none':
        sentences.append('未找到支持的评测文件，无法判断评测口径是否变化。')
        kind = 'no_supported_files'
    elif incomplete:
        kind = 'comparison_incomplete'
    elif row['run_id'] == reference_id and coverage == 'available':
        sentences.append('本行也是当前未确认参照。')
        if paths_label:
            sentences.append('已命中 ' + paths_label + '。')
        kind = 'reference_only'
    elif coverage == 'available':
        sentences.append('已命中的' + (f'支持文件（{paths_label}）' if paths_label else '关注文件') +
                         '未见变化；仍需核对其他评测入口和实际运行配置。')
        kind = 'no_observed_change'
    else:
        sentences.append('支持文件的实际命中范围尚未确认，无法判断评测口径是否变化。')
        kind = 'file_coverage_unknown'
    if unchecked:
        fragments = [(str(item['path']) + '：' if item.get('path') else '') + item['explanation']
                     for item in unchecked[:2]]
        sentences.append('Git 核查尚未完成：' + '；'.join(fragments) +
                         (f'；另有 {len(unchecked) - 2} 项缺口' if len(unchecked) > 2 else '') + '。')
    if changes:
        sentences.append('先核对已定位的评测范围与损失计算，再补查缺口；分数尚未独立复评。'
                         if incomplete else '先核对评测范围、损失计算及实际运行版本；分数尚未独立复评。')
    elif incomplete and not reference_label:
        sentences.append('先找回此行对应的提交及可用参照，核对评测文件；当前不能据分数决定继续。')
    elif incomplete:
        sentences.append(f'先与{reference_label}补齐文件比对；分数尚未独立复评。')
    elif coverage in ('none', 'unknown'):
        sentences.append('先人工确认实际评测入口及运行版本；分数尚未独立复评。')
    else:
        sentences.append('先确认评测规则及实际运行版本；分数尚未独立复评。')
    action.update(kind=kind, text=label + ''.join(sentences))
    return action


def _history_actions(result):
    """Keep observed facts and missing evidence together, without a risk ranking."""
    summary = result['summary']
    lookup = {row['run_id']: row for row in result['records']}
    ordinals = {key:index for index,key in enumerate(lookup,1)}
    reference = result.get('reference') or {}
    reference_id = reference.get('run_id')
    reference_id = reference_id if reference_id in lookup else None
    summary['comparison_reference_id'] = reference_id
    reference_label = (f'第 {reference.get("line_number", lookup[reference_id].get("line_number", "?"))} 行的未确认参照'
                       if reference_id is not None else None)
    best_ids = summary['reported_best_ids']
    explicit = (result.get('comparison') or {}).get('candidate_id')
    subject_ids = [explicit] if explicit in lookup else best_ids
    summary['review_subject_ids'] = subject_ids.copy()
    actions = []
    for identifier in subject_ids:
        row = lookup[identifier]
        info = row.get('git') or {}
        own_reference = info.get('reference_id', reference_id)
        if own_reference == identifier:
            own_reference = None
        own_label = (f'记录 #{ordinals[own_reference]} 的代码参照'
                     if own_reference in lookup else None)
        actions.append(_history_action(row, own_reference, own_label, len(subject_ids) > 1))
    if not actions:
        actions = [{'kind': 'no_candidates', 'run_id': None, 'line_number': None,
                    'commit': None, 'reference_id': reference_id, 'evidence_refs': [],
                    'locations': [], 'observed_facts': [], 'unchecked_parts': [],
                    'inspection_commands': [], 'reason': None,
                    'text': '当前没有有效 keep 成绩。先查看异常行，补齐有效分数和状态；crash 占位或 discard 记录不能作为候选。'}]
    summary['review_actions'] = actions
    summary['unreviewed_best_ids'] = [item['run_id'] for item in actions if item['unchecked_parts']]
    prefix = f'{len(best_ids)} 条并列记录最优，均需核查。' if len(best_ids) > 1 else ''
    text = prefix + actions[0]['text']
    # A tied row's known change must not disappear behind another row's gap,
    # and a tied unchecked row must remain visible next to a known change.
    first = actions[0]
    if len(actions) > 1:
        other_fact = next((item for item in actions[1:] if item['observed_facts']), None)
        other_gap = next((item for item in actions[1:] if item['unchecked_parts']), None)
        if not first['observed_facts'] and other_fact:
            fact = other_fact['observed_facts'][0]
            location = {'path': fact['path'], 'line_locations': fact['locations']}
            text += f'并列第 {other_fact["line_number"]} 行另有 {_location(location)}变化，亦需核查。'
        if not first['unchecked_parts'] and other_gap:
            text += f'并列第 {other_gap["line_number"]} 行的 Git 核查尚未完成：{other_gap["unchecked_parts"][0]["explanation"]}。'
    summary['next_action'] = text


def _redacted(value):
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
               'memory_gb', 'valid', 'reasons', 'evidence_refs', 'missing_evidence', 'missing_evidence_details', 'git')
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
        add_gap(row, 'independent_verification_not_run', NOT_RUN_EVIDENCE)
        rows.append(row)
    result = {'schema_version': 1, 'source_kind': 'history_review',
              'input_digest': history.get('input_digest'), 'summary': _summarize(rows),
              'records': rows, 'findings': _prioritize_findings(deepcopy(history.get('findings', []))),
              'evidence': deepcopy(history.get('evidence', []))}
    if history.get('comparison') is not None:
        result['comparison'] = deepcopy(history['comparison'])
    if isinstance(history.get('inspection'),dict):
        result['inspection'] = deepcopy(history['inspection'])
    if history.get('reference') is not None:
        result['reference'] = deepcopy(history['reference'])
        reference_id = history['reference'].get('run_id')
        if (reference_id in {row.get('run_id') for row in rows}
                and reference_id not in result['summary']['review_start_ids']):
            result['summary']['review_start_ids'].append(reference_id)
    _history_actions(result)
    from .review import annotate_review
    return annotate_review(_redacted(result))
