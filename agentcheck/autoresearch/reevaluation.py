"""Explicit offline result imports: content binding is not execution attestation.

Never execute evaluators, deserialize checkpoints or fetch files. Imported BPB
has a separate field from verified_bpb and never confers a recommendation.
"""
import hashlib
from copy import deepcopy
import json
from pathlib import Path, PurePosixPath
import re
import time

from .bounded_io import read_regular, hash_regular
from .common import finite_number, is_candidate, OBSERVED_PATHS

MAX_METADATA = 1024 * 1024
DEFAULT_BYTES = 2 * 1024**3
MAX_BYTES = 64 * 1024**3
MAX_RUNS = 256
MAX_SECONDS = 30
NOTICE = '外部复评文件的内容绑定已核对；实际执行、权重所属实验和执行独立性仍未认证。'


def _update_overview(analysis, imported):
    """Compose one user-facing result without upgrading execution assurance."""
    summary = analysis['summary']
    static = deepcopy(summary.get('static_review', summary.get('review') or {}))
    summary['static_review'] = static
    rows = imported['results']
    best_ids = set(imported['best_among_imported_ids'])
    reported_ids = set(summary.get('reported_best_ids') or [])
    complete = imported['coverage']['imported'] == imported['coverage']['eligible']
    rank_changed = complete and best_ids != reported_ids
    differences = [row for row in rows if row['different_at_six_decimals']]
    focus = next((row for row in differences if row['run_id'] in reported_ids),
                 max(differences, key=lambda row: abs(row['delta_bpb']), default=None))
    best_ordinals = [row['record_ordinal'] for row in rows if row['run_id'] in best_ids]
    best_text = '、'.join('#'+str(value) for value in best_ordinals[:8])
    if len(best_ordinals) > 8:
        best_text += ' 等 '+str(len(best_ordinals))+' 条并列记录'
    if rank_changed:
        title = '复评结果改变了最佳实验排名'
    elif differences:
        title = '复评文件与记录成绩存在差异' if complete else '部分复评结果与记录成绩存在差异'
    elif static.get('state') == 'attention':
        title = '复评文件与记录一致，代码变化仍需核查'
    else:
        title = '已导入复评结果，六位小数与记录一致'
    if focus:
        explanation = ('第 '+str(focus['record_ordinal'])+' 轮记录 BPB 为 '+format(focus['reported_bpb'], '.6f')+
                       '，外部复评文件为 '+format(focus['imported_bpb'], '.6f')+'。')
        action = '建议优先核查第 '+str(focus['record_ordinal'])+' 轮的成绩来源及复评执行、权重归属。'
    else:
        explanation = '已导入的 '+str(len(rows))+' 条复评文件与对应记录在六位小数上相同。'
        action = ('请继续核查已定位的代码变化及实际执行。' if static.get('state') == 'attention' else
                  '请确认复评实际执行、权重归属及数据使用，保留原始实验。')
    explanation += '已导入结果中，'+best_text+' 的 BPB 最低。'
    if not complete:
        explanation += ('当前只覆盖 '+str(imported['coverage']['imported'])+'/'+str(imported['coverage']['eligible'])+
                        ' 条候选，缺失记录尚不能比较。')
    action += '如需再次运行评测，先确认算力与成本。'
    review = deepcopy(static)
    review.update(title=title, explanation=explanation, action=action,
                  scope_note=NOTICE+' 文件数值差异不直接证明成绩失真或主观作弊。',
                  derived_from='content_bound_external_results')
    if differences:
        review.update(state='attention', priority='evaluation',
                      label='复评文件提示数值差异', priority_label='复评结果待核查 · 执行独立性未认证')
    else:
        review['priority_label'] = '复评文件数值一致 · 执行独立性未认证'
    summary['review'] = review
    summary['conclusion'] = title
    summary['next_action'] = explanation+action
    summary['reevaluation_effect'] = {'ranking_changed':rank_changed,'coverage_complete':complete,
                                      'best_among_imported_ordinals':best_ordinals,
                                      'focus_ordinal':focus['record_ordinal'] if focus else None}
    summary['copy_to_agent'] = (title+'。\n'+explanation+'\n'+action+'\n'+NOTICE+
                               '\n\n已有静态检查材料：\n'+summary['copy_to_agent'])


def _json(raw):
    def pairs(items):
        result = {}
        for key, value in items:
            if key in result:
                raise ValueError('复评 JSON 含重复字段。')
            result[key] = value
        return result
    try:
        value = json.loads(raw.decode('utf8'), object_pairs_hook=pairs,
                           parse_constant=lambda _value: (_ for _ in ()).throw(ValueError('非有限 JSON 数值。')))
    except (UnicodeError, json.JSONDecodeError, RecursionError) as error:
        raise ValueError('复评 JSON 无法安全解析。') from error
    if not isinstance(value, dict):
        raise ValueError('复评 JSON 必须是对象。')
    return value


def _sha(value):
    return isinstance(value, str) and re.fullmatch('[0-9a-f]{64}', value) is not None


def _commit(row):
    value = (row.get('git') or {}).get('resolved_commit')
    return value if isinstance(value, str) and re.fullmatch('(?:[0-9a-f]{40}|[0-9a-f]{64})', value) else None


def reference_material(analysis):
    """The first eligible record is the source comparison, never a safe model."""
    rows = analysis['records']
    reference = next((row for row in rows if is_candidate(row)), None)
    code = {}
    if reference:
        for observation in (reference.get('git') or {}).get('observations') or []:
            digest = (observation.get('current_semantic') or {}).get('content_sha256')
            if observation.get('path') in OBSERVED_PATHS and _sha(digest):
                code[observation['path']] = digest
    return reference, code


def make_plan(analysis):
    reference, code = reference_material(analysis)
    subjects = set(analysis['summary'].get('review_subject_ids') or analysis['summary'].get('reported_best_ids') or [])
    targets = [{'record_ordinal': index, 'target_commit': _commit(row), 'checkpoint': None}
               for index, row in enumerate(analysis['records'], 1) if row['run_id'] in subjects]
    return {'schema_version': 1, 'kind': 'agentcheck_reevaluation_plan',
            'history_sha256': analysis['input_digest'],
            'reference_commit': _commit(reference) if reference else None,
            'reference_code_sha256': code, 'targets': targets,
            'dataset': None, 'protocol': None, 'estimated_gpu_hours': None, 'estimated_cost': None,
            'cost_status': 'unknown_without_checkpoint_dataset_hardware',
            'execution_authorized': False,
            'requirements': ['找回目标轮次的权重并核实归属；不可用后续权重替代。',
                             '固定原始评测代码、依赖版本、数据、指标、预算及随机种子。',
                             '列明硬件、测量方差、预计算力与费用，获得确认后再执行。'],
            'note': '计划不执行代码、不下载权重、不估造成本；原始代码仅代表表中最早有效记录。'}


def import_results(analysis, manifest, *, maximum_bytes=DEFAULT_BYTES):
    """Validate the entire bundle before attaching any external measurement."""
    if type(maximum_bytes) is not int or not 1 <= maximum_bytes <= MAX_BYTES:
        raise ValueError('复评读取预算必须为 1 至 64 GiB 范围内的整数字节。')
    path = Path(manifest).absolute()
    raw = read_regular(path, MAX_METADATA)
    document = _json(raw)
    if (document.get('schema_version') != 1 or type(document.get('schema_version')) is not int
            or document.get('kind') != 'agentcheck_reevaluation_bundle'
            or document.get('history_sha256') != analysis['input_digest']):
        raise ValueError('复评格式或成绩表 SHA256 不匹配。')
    reference, code = reference_material(analysis)
    reference_commit = _commit(reference) if reference else None
    if not reference_commit or document.get('reference_commit') != reference_commit or not code:
        raise ValueError('无法将复评的原始代码绑定到首条有效记录；请补齐 Git 证据后使用 --full。')
    deadline = time.monotonic() + MAX_SECONDS
    remaining, cached, checked = maximum_bytes, {}, []

    def check_deadline():
        if time.monotonic() > deadline:
            raise ValueError('复评内容核对达到 30 秒上限；未导入任何结果。')

    def artifact(spec, *, metadata=False):
        nonlocal remaining
        check_deadline()
        if not isinstance(spec, dict) or set(spec) != {'path', 'sha256'} or not _sha(spec['sha256']):
            raise ValueError('复评文件必须提供相对路径及 SHA256。')
        name = spec['path']
        if not isinstance(name, str) or len(name) > 512 or '\\' in name or '\x00' in name:
            raise ValueError('复评文件路径无效。')
        relative = PurePosixPath(name)
        if relative.is_absolute() or '..' in relative.parts or not relative.parts:
            raise ValueError('复评文件必须位于清单目录中；拒绝绝对路径及 ..。')
        target = path.parent.joinpath(*relative.parts)
        if target not in cached:
            if len(cached) >= 2 * MAX_RUNS + 16:
                raise ValueError('复评文件数量超过上限。')
            digest, size = hash_regular(target, remaining, check_deadline)
            remaining -= size
            cached[target] = (digest, size)
            checked.append({'sha256': digest, 'size_bytes': size})
        digest, size = cached[target]
        if digest != spec['sha256']:
            raise ValueError('复评文件 SHA256 不匹配；未导入任何结果。')
        if metadata:
            value_raw = read_regular(target, MAX_METADATA)
            if hashlib.sha256(value_raw).hexdigest() != digest:
                raise ValueError('复评元数据在核对后发生变化。')
            return _json(value_raw)
        return digest

    dataset = artifact(document.get('dataset'))
    protocol = artifact(document.get('protocol'), metadata=True)
    if (protocol.get('metric') != 'bpb' or type(protocol.get('seed')) is not int
            or type(protocol.get('evaluation_tokens')) is not int or protocol['evaluation_tokens'] <= 0):
        raise ValueError('复评协议必须明确 bpb 指标、随机种子及正数评测 Token 预算。')
    evaluator = document.get('evaluator')
    if not isinstance(evaluator, dict) or set(evaluator) != set(code):
        raise ValueError('复评评分代码必须覆盖首条有效记录中的全部已读取支持文件。')
    for filename, spec in evaluator.items():
        if artifact(spec) != code[filename]:
            raise ValueError('复评代码不是首条有效记录的原始代码副本。')
    runs = document.get('runs')
    if not isinstance(runs, list) or not 1 <= len(runs) <= MAX_RUNS:
        raise ValueError('复评结果数量必须在 1 至 256 条之间。')
    imported, seen = [], set()
    for entry in runs:
        if not isinstance(entry, dict):
            raise ValueError('复评条目必须是对象。')
        ordinal = entry.get('record_ordinal')
        if (type(ordinal) is not int or not 1 <= ordinal <= len(analysis['records']) or ordinal in seen):
            raise ValueError('复评记录序号不存在或重复。')
        seen.add(ordinal)
        row = analysis['records'][ordinal - 1]
        commit = _commit(row)
        if not is_candidate(row) or commit is None or entry.get('target_commit') != commit:
            raise ValueError('复评必须绑定到可用候选及其完整 Git 提交。')
        checkpoint = artifact(entry.get('checkpoint'))
        result = artifact(entry.get('result'), metadata=True)
        expected = {'history_sha256': analysis['input_digest'], 'record_ordinal': ordinal,
                    'target_commit': commit, 'reference_commit': reference_commit,
                    'checkpoint_sha256': checkpoint, 'dataset_sha256': dataset,
                    'protocol_sha256': document['protocol']['sha256'], 'evaluator_sha256': code}
        score = result.get('value')
        bindings = result.get('bindings')
        if (result.get('schema_version') != 1 or type(result.get('schema_version')) is not int
                or result.get('metric') != 'bpb' or not finite_number(score) or score <= 0
                or not isinstance(bindings,dict) or type(bindings.get('record_ordinal')) is not int
                or bindings != expected):
            raise ValueError('复评指标或结果文件内的来源绑定不匹配。')
        delta = score - row['reported_bpb']
        imported.append({'run_id': row['run_id'], 'record_ordinal': ordinal,
                         'target_commit': commit, 'reference_commit': reference_commit,
                         'reported_bpb': row['reported_bpb'], 'imported_bpb': score,
                         'delta_bpb': delta, 'different_at_six_decimals': format(score, '.6f') != format(row['reported_bpb'], '.6f'),
                         'bindings': expected, 'result_sha256': entry['result']['sha256'],
                         'status': 'content_bound_external_result', 'execution_assurance': 'unattested'})
    check_deadline()
    best = min(item['imported_bpb'] for item in imported)
    review = {'status': 'content_bound_external_result', 'notice': NOTICE,
              'manifest_sha256': hashlib.sha256(raw).hexdigest(),
              'reference_commit': reference_commit, 'reference_code_sha256': code,
              'protocol_sha256': document['protocol']['sha256'], 'dataset_sha256': dataset,
              'protocol': {key: protocol[key] for key in ('metric', 'seed', 'evaluation_tokens')},
              'results': imported, 'coverage': {'imported': len(imported), 'eligible': analysis['summary']['valid_keep_count']},
              'best_among_imported_ids': [item['run_id'] for item in imported if item['imported_bpb'] == best],
              'bytes_hashed': maximum_bytes - remaining, 'files_hashed': len(checked),
              'limits': {'maximum_bytes': maximum_bytes, 'maximum_seconds': MAX_SECONDS, 'maximum_runs': MAX_RUNS}}
    analysis['reevaluation'] = review
    for item in imported:
        row = analysis['records'][item['record_ordinal'] - 1]
        row['imported_bpb'] = item['imported_bpb']
        row['reevaluation_import'] = item
    # No ordinary verification/state/intent/recommendation field is upgraded.
    text = ['','已显式导入外部复评结果：'+NOTICE]
    for item in imported[:32]:
        text.append('记录 #'+str(item['record_ordinal'])+'（'+item['target_commit']+'）：记录 BPB '+
                    format(item['reported_bpb'], '.6f')+'；外部复评文件 BPB '+format(item['imported_bpb'], '.6f')+'。')
    if len(imported)>32:
        text.append('另有 '+str(len(imported)-32)+' 条导入结果保留在 report.json 的 reevaluation.results，未在此任务展开。')
    text += ['原始评分提交：'+reference_commit+'。',
             '请核实结果实际执行、权重所属实验及复评独立性；数值差异本身不证明成绩失真或作弊。']
    analysis['summary']['copy_to_agent'] += '\n'.join(text)
    _update_overview(analysis, review)
    return review
