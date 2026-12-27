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


def _eligible(record):
    return record.get('valid') is True and record.get('status') == 'keep' and (
        _number(record.get('reported_bpb')) and record['reported_bpb'] > 0)


def _best(records, field):
    available = [row for row in records if _eligible(row) and _number(row.get(field)) and row[field] > 0]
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
    candidates = [row for row in records if _eligible(row)]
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
            'review_start_ids': reported.copy(), 'next_action': next_action, 'conclusion': conclusion,
            'coverage': {'numerator': len(verified), 'denominator': len(candidates),
                         'rate': len(verified) / len(candidates) if candidates else None}}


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
    return _redacted(result)
