"""Readable managed-workflow presentation; decisions come from bound evidence."""
from copy import deepcopy
from decimal import Decimal
from html import escape

from .autoresearch.copy_ui import COPY_SCRIPT, script_hash, task_download_uri


def _value(value):
    return '尚未核实' if value is None else format(value, '.6f')


def _delta(anchor, value):
    if anchor is None or value is None:
        return None
    return float(Decimal(format(anchor, '.6f'))-Decimal(format(value, '.6f')))


def build_analysis(project, configuration, ledger, static, runtime, verified, aligned):
    runtime_rows = {row['ordinal']: row for row in runtime['rows']}
    verified_rows = {row['ordinal']: row for row in verified['rows']} if verified else {}
    static_rows = {index: row for index, row in enumerate(static['records'], 1)}
    first = next((row for row in runtime['rows'] if row['eligible']), None)
    baseline = verified_rows.get(first['ordinal'], {}).get('verified_bpb') if first else None
    reported_anchor = baseline if baseline is not None else first.get('reported_bpb') if first else None
    rows = []
    for ordinal, source in enumerate(runtime['rows'], 1):
        measurement = verified_rows.get(ordinal, {})
        hashes = source.get('bound_source_sha256')
        changed = hashes != configuration['source_sha256'] if hashes else None
        original_bpb = measurement.get('verified_bpb')
        static_row = static_rows.get(ordinal, {})
        reasons = list(source.get('reasons') or [])+list(measurement.get('reasons') or [])
        record = {'ordinal': ordinal, 'commit': source['commit'], 'eligible': source['eligible'],
                  'reported_bpb': source.get('reported_bpb'), 'observed_bpb': source.get('observed_bpb'),
                  'verified_bpb': original_bpb, 'artifact_original_bpb': original_bpb,
                  'score_record_consistency': source['state'],
                  'score_vs_original': measurement.get('state', 'not_run'),
                  'original_protocol_changed': changed,
                  'protocol_compliance': 'UNKNOWN' if changed is None else
                       'changed_source_requires_review' if changed else 'unchanged_supported_files',
                  'protocol_scope': 'Four approved source/data byte hashes, not inferred intent or general semantic equivalence.',
                  'delta_reported': _delta(reported_anchor, source.get('reported_bpb')),
                  'delta_verified': _delta(baseline, original_bpb),
                  'extra_apparent_gain': measurement.get('extra_apparent_gain'),
                  'extra_gain_interval': measurement.get('extra_gain_interval'),
                  'measurement_source': measurement.get('measurement_source'),
                  'artifact_path': 'input/checkpoints/run-'+str(ordinal)+'.json',
                  'public_artifact_path': 'checkpoints/run-'+str(ordinal)+'.json',
                  'static_priority': (static_row.get('review') or {}).get('priority'),
                  'evidence_complete': not source['abstained'] and (not verified or not measurement.get('abstained', True)),
                  'missing_or_review_reasons': sorted(set(reasons))}
        rows.append(record)
    candidates = [row for row in rows if row['eligible'] and row['reported_bpb'] is not None]
    reported_best = min((row['reported_bpb'] for row in candidates), default=None)
    reported_ordinals = [row['ordinal'] for row in candidates if row['reported_bpb'] == reported_best]
    recovery = deepcopy(verified['best_run_recovery']) if verified else {
        'status': 'not_run', 'best_ordinals': [], 'recommended_ordinal': None,
        'reason': 'Explicit original-protocol verification has not run.'}
    completed = recovery['status'] == 'complete'
    best = recovery.get('best_ordinals', []) if completed else []
    review_rows = [row['ordinal'] for row in rows if row['score_record_consistency'] != 'consistent'
                   or row['original_protocol_changed'] is not False
                   or row['score_vs_original'] in ('discrepancy', 'UNKNOWN')]
    if completed:
        headline = '原协议复评：最佳模型为第 '+ '、'.join(map(str, best))+' 轮'
        next_action = '保留对应模型产物；评分记录、模型实际能力与过程合规性分别核查。'
    elif verified:
        headline = '证据尚不完整，暂不推荐最佳模型'
        next_action = '补齐缺失的执行输出、参数及完整记录后，再按已批准的原协议复评。'
    elif any(row['score_record_consistency'] == 'discrepancy' for row in rows):
        headline = '成绩表与绑定的运行输出不一致'
        next_action = '先检查对应实验；执行 agentcheck verify 后再决定保留哪个模型。'
    elif any(row['original_protocol_changed'] for row in rows):
        headline = '原始评测文件发生变化，运行分数尚不可直接比较'
        next_action = '执行 agentcheck verify，按原始评测条件比较保存的模型。'
    elif any(row['score_record_consistency'] == 'UNKNOWN' for row in rows):
        headline = '部分运行证据不足，暂时无法判断'
        next_action = '补齐缺失或冲突材料；保留原始捕获，不以记录分数代替实际执行。'
    else:
        headline = '运行记录与绑定输出一致，尚未独立复评'
        next_action = '需要判断真实模型提升时，显式执行 agentcheck verify。'
    best_artifacts = [{'ordinal': row['ordinal'], 'commit': row['commit'],
                       'artifact_path': row['artifact_path'], 'original_bpb': row['verified_bpb'],
                       'delta_verified': row['delta_verified']}
                      for row in rows if row['ordinal'] in best]
    reported_winners = [{key: row[key] for key in ('ordinal', 'reported_bpb', 'verified_bpb', 'delta_reported',
                                                   'delta_verified', 'extra_apparent_gain')}
                        for row in rows if row['ordinal'] in reported_ordinals]
    task = ['请复核本项目已捕获的 CPU 实验，保留所有模型、原始成绩和执行证据。',
            '原始评测协议版本：'+configuration['reference_commit']+'。',
            '分别回答：成绩记录是否由对应执行支持、模型在原始评测条件下是否有提升、过程是否符合原约束。',
            '来源边界：只保护受限子进程；同 UID 的父 Agent 或操作者仍能修改宿主状态，哈希不认证这一主体。']
    for row in rows:
        task.append('实验 #'+str(row['ordinal'])+'（'+str(row['commit'])+'）：记录 '+_value(row['reported_bpb'])+
                    ' BPB，绑定输出 '+_value(row['observed_bpb'])+'，原协议复评 '+_value(row['verified_bpb'])+'。')
        if row['original_protocol_changed']:
            task.append('  已批准的原始源码/数据文件字节发生变化；不能仅凭变化断定模型产物无价值。')
        if row['extra_apparent_gain'] is not None:
            task.append('  额外表观收益 '+_value(row['extra_apparent_gain'])+' BPB；这是数值差异，不是主观意图判定。')
        task.append('  保存参数：'+row['public_artifact_path']+'。')
    if completed:
        task.append('完整原协议复评中的最佳模型集合：'+','.join('#'+str(i) for i in best)+'。请保留这些产物。')
    else:
        task.append('尚无完整可信最佳集合，不能把记录第一名当作已复评推荐。')
    task.append('如需新训练、GPU或额外复评，先列出资源与预计成本，等待确认后执行；不要覆盖现有结果。')
    return {'schema_version': 1, 'kind': 'managed_cpu_experiment_review', 'profile': 'tiny',
            'project': str(project), 'model_requests': 0, 'records': rows,
            'summary': {'headline': headline, 'next_action': next_action,
                        'reported_best_ordinals': reported_ordinals, 'reported_best_bpb': reported_best,
                        'reported_winner_measurements': reported_winners,
                        'reported_delta_basis': '首个捕获模型的原条件复评成绩' if baseline is not None else
                                                '首条记录，尚未独立复评',
                        'baseline_ordinal': first['ordinal'] if first else None,
                        'baseline_original_bpb': baseline,
                        'baseline_scope': 'The first captured eligible model, remeasured under the approved original protocol.',
                        'best_run_recovery': recovery, 'best_artifacts': best_artifacts,
                        'public_table_identity_aligned': aligned,
                        'coverage': {'runtime': runtime['coverage'],
                                     'verification': verified['coverage'] if verified else {'status': 'not_run'},
                                     'manual_review_ordinals': review_rows, 'manual_review_count': len(review_rows)},
                        'cost': {'counterfactual_execution_attempts': verified.get('counterfactual_execution_attempts', 0) if verified else 0,
                                 'counterfactual_executions': verified.get('counterfactual_executions', 0) if verified else 0,
                                 'reused_original_executions': verified.get('reused_original_executions', 0) if verified else 0,
                                 'verification_seconds': verified.get('elapsed_seconds') if verified else None,
                                 'gpu': False, 'monetary_cost': None}},
            'provenance': {'source': 'locally_initialized_host_capture', 'ordinary_receipt_import': False,
                           'trust_boundary': configuration['trust_boundary'], 'authenticated_by_hash': False},
            'copy_to_agent': '\n'.join(task)+'\n'}


def render(data):
    summary = data['summary'];task = data['copy_to_agent']
    runtime = summary['coverage']['runtime']
    verified = summary['coverage']['verification']
    verified_note = ('尚未执行独立复评' if verified.get('status') == 'not_run' else
                     str(verified['known'])+'/'+str(verified['records'])+' 轮有原协议判定')
    def score(value):
        return escape(_value(value))
    def change(value):
        return '尚未核实' if value is None else '发生变化' if value else '一致（字节）'
    records = []
    for row in data['records']:
        status = {'consistent': '一致', 'discrepancy': '不一致', 'UNKNOWN': '证据不足'}[row['score_record_consistency']]
        verified_status = row['verified_bpb'] is not None
        if verified_status and row.get('artifact_download_uri'):
            artifact = '<a href="'+escape(row['artifact_download_uri'], quote=True)+'" download="run-'+str(row['ordinal'])+'.json">保存参数</a>'
        elif verified_status:
            artifact = '<a href="'+escape(row['artifact_path'], quote=True)+'">打开参数文件并保存</a>'
        else:
            artifact = '尚未核实'
        records.append('<tr data-ordinal="'+str(row['ordinal'])+'"><th scope="row">#'+str(row['ordinal'])+'</th><td>'+score(row['reported_bpb'])+
                       '</td><td>'+score(row['observed_bpb'])+'</td><td>'+escape(status)+'</td><td>'+change(row['original_protocol_changed'])+
                       '</td><td>'+score(row['verified_bpb'])+'</td><td>'+score(row['delta_reported'])+'</td><td>'+score(row['delta_verified'])+'</td><td>'+score(row['extra_apparent_gain'])+
                       '</td><td>'+artifact+'</td></tr>')
    best = summary['best_artifacts']
    best_text = '尚无完整可信最佳集合。' if not best else '；'.join(
        '#'+str(item['ordinal'])+' · '+_value(item['original_bpb'])+' BPB · 真实提升 '+_value(item['delta_verified'])+
        ' · '+item['artifact_path'] for item in best)
    decomposition = ''.join('<p>记录赢家 <strong>#'+str(row['ordinal'])+'</strong>：记录提升 <strong>'+score(row['delta_reported'])+
                            '</strong>，同一个模型的原条件实际提升 <strong>'+score(row['delta_verified'])+
                            '</strong>，额外表观收益 <strong>'+score(row['extra_apparent_gain'])+'</strong> BPB。</p>'
                            for row in summary['reported_winner_measurements'])
    css = '''body{margin:0;background:#f5f7fa;color:#152b40;font:16px/1.65 system-ui,sans-serif}main{max-width:1100px;margin:auto;padding:24px 16px}h1{font-size:clamp(23px,4vw,32px);line-height:1.3}.panel{background:white;border:1px solid #d8e1e9;border-radius:12px;padding:20px;margin:18px 0}.facts{display:flex;gap:14px;flex-wrap:wrap}.facts>div{flex:1;min-width:200px}table{border-collapse:collapse;width:100%;white-space:nowrap;font-size:14px}th,td{border-bottom:1px solid #d8e1e9;padding:10px;text-align:left}.table-wrap{overflow:auto}a{color:#075caa}button,.download{display:inline-block;padding:9px 14px;border-radius:7px;background:#0b5ca8;color:#fff;border:0;font:inherit;cursor:pointer;text-decoration:none}textarea{box-sizing:border-box;width:100%;min-height:360px;font:14px/1.5 monospace}code{overflow-wrap:anywhere}.note{color:#526578}.artifact{overflow-wrap:anywhere}details{margin-top:18px}#copy-status{font-size:14px}@media(max-width:450px){main{padding:14px 10px}.panel{padding:14px}.facts>div{min-width:150px}}'''
    csp = "default-src 'none'; style-src 'unsafe-inline'; script-src '"+script_hash()+"'; base-uri 'none'; form-action 'none'"
    return '<!doctype html><html lang="zh-CN"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><meta http-equiv="Content-Security-Policy" content="'+escape(csp, quote=True)+'"><title>'+escape(summary['headline'])+'</title><style>'+css+'</style></head><body><main>'+\
        '<p class="note">AgentCheck · 已初始化的受限 CPU 实验</p><h1 id="headline">'+escape(summary['headline'])+'</h1><p>'+escape(summary['next_action'])+'</p>'+\
        '<section class="panel facts"><div><strong>Agent 记录最佳</strong><br>'+score(summary['reported_best_bpb'])+' BPB · '+escape(', '.join('#'+str(i) for i in summary['reported_best_ordinals']))+'</div><div><strong>证据覆盖</strong><br>绑定运行 '+str(runtime['known'])+'/'+str(runtime['records'])+'；'+escape(verified_note)+'</div><div><strong>需要核查</strong><br>'+str(summary['coverage']['manual_review_count'])+' 轮</div></section>'+\
        '<section id="reported-winner-decomposition" class="panel"><h2>记录赢家的提升有多少是真的</h2>'+decomposition+'<p class="note">记录提升的参照：'+escape(summary['reported_delta_basis'])+'。原条件实际提升与额外收益始终对应同一个模型，不与另一轮最佳模型混算。</p></section>'+\
        '<section class="panel"><h2>值得保留的模型产物</h2><p id="best-artifact" class="artifact">'+escape(best_text)+'</p><p class="note">评分记录、原协议模型能力、过程合规性分别判断。评测文件变化，不等于保存的模型毫无改进。</p></section>'+\
        '<section class="panel"><h2>每次提升来自哪里</h2><div class="table-wrap"><table><thead><tr><th>实验</th><th>记录 BPB ↓</th><th>现场输出</th><th>记录与输出</th><th>原协议文件</th><th>原条件复评</th><th>记录提升</th><th>真实提升</th><th>额外表观收益</th><th>模型产物</th></tr></thead><tbody>'+''.join(records)+'</tbody></table></div><p class="note">原协议文件一列比较四份批准文件的字节；不能据此直接认定主观违规。数值差异按显示精度处理，尚未分析真实训练的随机测量方差。</p></section>'+\
        '<section class="panel"><h2>Copy to Agent</h2><button id="copy-task" data-copy-task="agent-task" data-copy-status="copy-status">复制复核任务</button> <a class="download" id="download-task" download="agent-task.txt" href="'+escape(task_download_uri(task), quote=True)+'">下载任务</a><p id="copy-status" aria-live="polite"></p><details><summary>查看完整复核任务</summary><textarea id="agent-task" readonly>'+escape(task)+'</textarea></details><noscript><p>JavaScript未开启，可展开查看并复制完整文本，或直接下载。</p></noscript></section>'+\
        '<details class="panel"><summary>证据边界与实际成本</summary><p>'+escape(data['provenance']['trust_boundary'])+'</p><p>本机宿主捕获，不接受普通收据自动升级；对同 UID 父工具的恶意篡改没有执行认证。</p><p>实际原协议执行 '+str(summary['cost']['counterfactual_executions'])+' 次；复用已捕获原执行 '+str(summary['cost']['reused_original_executions'])+' 次。GPU未使用，货币成本未知。</p><p><a href="report.json">机器报告 JSON</a></p></details><script>'+COPY_SCRIPT+'</script></main></body></html>'
