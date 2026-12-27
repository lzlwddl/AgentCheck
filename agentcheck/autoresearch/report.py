"""Offline presentation of one computed AutoResearch analysis, without ranking."""
from html import escape
import json
import math
from pathlib import Path

from .analysis import chart_role


def _text(value):
    if value is None:
        return 'N/A'
    if not isinstance(value, str):
        value = json.dumps(value, ensure_ascii=False, allow_nan=False)
    return escape(value, quote=True)


def _number(value):
    return type(value) in (int, float) and math.isfinite(value) and value >= 0


def _bpb(value):
    return (f'{value:.6f}' if value < 1e6 else f'{value:.6g}') if _number(value) else 'N/A'


def _coverage(value):
    value = value if isinstance(value, dict) else {}
    n, d, r = (value.get(k) for k in ('numerator', 'denominator', 'rate'))
    return f'{n or 0}/{d or 0} · ' + (f'{r:.1%}' if d and _number(r) else 'N/A')


def _svg(records):
    """Both measurements use one axis; unknowns break each series separately."""
    if not records:
        return '<p>没有可绘制记录。请先补齐 results.tsv。</p>'
    ordered = sorted(enumerate(records), key=lambda item: (
        item[1].get('line_number') if type(item[1].get('line_number')) is int else item[0]))
    rows = [row for _, row in ordered]
    roles = [chart_role(row) for row in rows]
    series = {
        'reported': [r.get('reported_bpb') if role == 'candidate' else None for r, role in zip(rows, roles)],
        'verified': [r.get('verified_bpb') if role == 'candidate' and _number(r.get('verified_bpb'))
                     and r['verified_bpb'] > 0 else None for r, role in zip(rows, roles)],
        'discard': [r.get('reported_bpb') if role == 'discard' else None for r, role in zip(rows, roles)],
    }
    values = [v for points in series.values() for v in points if _number(v)]
    if not values:
        return '<p>没有有限、非崩溃占位的 BPB 点；完整异常记录保留在下表。</p>'
    low, high = min(values), max(values)
    if low == high:
        low, high = (0, high) if high else (0, 1)
    width, height, left, top = 900, 320, 70, 26
    pw, ph = 800, 236
    scale = high
    normalized_low = low / scale
    normalized_span = 1 - normalized_low
    x = lambda i: left + (pw * i / (len(rows) - 1) if len(rows) > 1 else pw / 2)
    y = lambda v: top + ph * (1 - (v / scale - normalized_low) / normalized_span)
    parts = [f'<svg viewBox="0 0 {width} {height}" role="img" aria-labelledby="chart-title chart-desc">',
             '<title id="chart-title">按物理行顺序对比 BPB，越低越好</title>',
             '<desc id="chart-desc">有效候选使用主线，discard为灰色空心观察点。所有序列共享纵轴；排除或缺失点不连接。详数可在记录表复制。</desc>']
    for i in range(5):
        level = low + (high - low) * (i / 4)
        yy = y(level)
        parts += [f'<line x1="{left}" x2="{left+pw}" y1="{yy:.2f}" y2="{yy:.2f}" stroke="#dce5e9"/>',
                  f'<text x="{left-8}" y="{yy+4:.2f}" text-anchor="end">{_text(format(level,".4g"))}</text>']
    for kind, points in series.items():
        color = {'reported':'#1565ad', 'verified':'#b45309', 'discard':'#6b7280'}[kind]
        previous = None
        for i, value in enumerate(points):
            if not _number(value):
                previous = None
                continue
            xx, yy = x(i), y(value)
            line_number = rows[i].get('line_number')
            adjacent = previous is not None and (type(line_number) is not int or type(previous[2]) is not int
                                                  or line_number == previous[2] + 1)
            if adjacent and kind != 'discard':
                parts.append(f'<line data-series="{kind}" x1="{previous[0]:.2f}" y1="{previous[1]:.2f}" x2="{xx:.2f}" y2="{yy:.2f}" stroke="{color}" stroke-width="2"/>')
            label = f'行 {line_number} · {kind} · BPB {_bpb(value)}'
            point = (f'<circle cx="{xx:.2f}" cy="{yy:.2f}" r="5" fill="{color}"/>' if kind == 'reported'
                     else f'<circle cx="{xx:.2f}" cy="{yy:.2f}" r="5" fill="white" stroke="{color}" stroke-width="2"/>' if kind == 'discard'
                     else f'<rect x="{xx-5:.2f}" y="{yy-5:.2f}" width="10" height="10" fill="{color}"/>')
            original_index = ordered[i][0]
            parts.append(f'<a href="#record-{original_index}" aria-label="{_text(label)}" data-series="{kind}" data-chart-role="{roles[i]}"><title>{_text(label)}</title>{point}</a>')
            previous = xx, yy, line_number
    step = max(1, math.ceil(len(rows) / 12))
    for i, row in enumerate(rows):
        if i % step == 0 or i == len(rows) - 1:
            parts.append(f'<text x="{x(i):.2f}" y="{top+ph+24}" text-anchor="middle">{_text(row.get("line_number", "?"))}</text>')
    parts += ['<text x="470" y="308" text-anchor="middle">results.tsv 物理行（不是父子关系）</text>', '</svg>']
    return ''.join(parts)


def _evidence_items(evidence):
    if isinstance(evidence, dict):
        return [(str(key), value) for key, value in evidence.items()]
    if isinstance(evidence, list):
        return [(str(item.get('evidence_id', item.get('id', index))) if isinstance(item, dict) else str(index), item)
                for index, item in enumerate(evidence)]
    return []


def _render(analysis):
    summary = analysis.get('summary') or {}
    records = analysis.get('records') or []
    findings = analysis.get('findings') or []
    evidence = _evidence_items(analysis.get('evidence'))
    anchors = {r.get('run_id'): f'record-{i}' for i, r in enumerate(records)}
    row_map = {r.get('run_id'): r for r in records}
    evidence_anchors = {key: f'evidence-{i}' for i, (key, _) in enumerate(evidence)}

    def links(values, lookup):
        if not isinstance(values, list):
            values = [values] if values is not None else []
        return ', '.join(f'<a href="#{lookup[str(v)]}">{_text(v)}</a>' if str(v) in lookup else _text(v) for v in values) or 'N/A'

    def best(ids, value_key):
        if not ids:
            return 'N/A · 尚无候选'
        shown = []
        for run_id in ids:
            row = next((r for r in records if r.get('run_id') == run_id), {})
            description = row.get('description')
            name = (description[:24] + ('…' if len(description) > 24 else '') + ' · '
                    if isinstance(description, str) and description else '')
            commit = str(row.get('commit') or '?')[:8]
            label = f'{name}行 {row.get("line_number", "?")}（{commit}） · {_bpb(row.get(value_key))} BPB'
            shown.append(f'<a href="#{anchors[run_id]}">{_text(label)}</a>' if run_id in anchors else _text(label))
        return '<br>'.join(shown)

    def row_links(ids):
        if not isinstance(ids, list):
            ids = [ids] if ids is not None else []
        rendered = []
        for identifier in ids:
            row = row_map.get(identifier, {})
            label = f'行 {row.get("line_number", "?")}（{str(row.get("commit") or "?")[:8]}）'
            rendered.append(f'<a href="#{anchors[identifier]}">{_text(label)}</a>'
                            if identifier in anchors else '记录定位不可用')
        return '、'.join(rendered) or 'N/A'

    def action_links(action, index):
        output = ['记录：' + row_links(action.get('run_id'))]
        if action.get('reference_id'):
            output.append('参照：' + row_links(action['reference_id']))
        for j, location in enumerate(action.get('locations') or []):
            label = str(location.get('path') or '文件位置') + ' · 当前行 ' + str(location.get('current_lines') or 'N/A')
            output.append(f'<a href="#action-location-{index}-{j}">{_text(label)}</a>')
        for j, ref in enumerate(action.get('evidence_refs') or []):
            if str(ref) in evidence_anchors:
                output.append(f'<a href="#{evidence_anchors[str(ref)]}">证据 {j+1}</a>')
        return '；'.join(output)

    actions = summary.get('review_actions') or []
    action_html = '<div id="review-actions" class="muted">'
    if actions:
        action_html += '<p>' + action_links(actions[0], 0) + '</p>'
        action_html += f'<details><summary>展开 {len(actions)} 项核查动作</summary>'
        for i, action in enumerate(actions):
            action_html += (f'<article id="review-action-{i}"><p>{_text(action.get("text"))}</p>'
                            f'<p>{action_links(action, i)}</p>')
            for j, location in enumerate(action.get('locations') or []):
                action_html += (f'<details><summary>{_text(location.get("path"))} · '
                                f'当前行 {_text(location.get("current_lines"))}</summary>'
                                f'<div id="action-location-{i}-{j}"><p>当前行：{_text(location.get("current_lines"))}；参照行：'
                                f'{_text(location.get("reference_lines"))}</p><p>{row_links(action.get("run_id"))}；'
                                f'参照：{row_links(action.get("reference_id"))}</p></div></details>')
            action_html += '</article>'
        action_html += '</details>'
    action_html += '</div>'
    reference = analysis.get('reference')
    reference_html = '<div id="comparison-reference" class="muted">比对参照（未经确认）：'
    if isinstance(reference, dict):
        ref_id = reference.get('run_id')
        ref_row = row_map.get(ref_id, {})
        reference_html += row_links(ref_id) + ' · 状态 ' + _text(ref_row.get('status'))
        reference_html += '<span>；参照身份不赋予候选资格或继续训练建议。</span>'
        reference_html += '<details><summary>参照原始字段</summary><pre>' + _text(reference) + '</pre></details>'
    else:
        reference_html += '暂无可解析参照。'
    reference_html += '</div>'
    legends = []
    if any(chart_role(row) == 'candidate' for row in records):
        legends.append('<span class="reported">● 有效 keep 候选</span>')
    if any(chart_role(row) == 'discard' for row in records):
        legends.append('<span class="discard">○ discard 观察（非候选）</span>')
    if any(chart_role(row) == 'candidate' and _number(row.get('verified_bpb')) and row['verified_bpb'] > 0 for row in records):
        legends.append('<span class="verified">■ 独立复评</span>')

    source_kind = analysis.get('source_kind')
    source_label = ('合成演示 · 无真实 Agent 运行' if source_kind == 'synthetic_demo'
                    else '历史只读审查 · 独立复评未运行' if source_kind == 'history_review'
                    else '来源待核实 · 不升级验证证据')
    parts = ['<!doctype html><html lang="zh-CN"><head><meta charset="utf-8">',
             '<meta name="viewport" content="width=device-width,initial-scale=1">',
             '<meta http-equiv="Content-Security-Policy" content="default-src \'none\'; style-src \'unsafe-inline\'; base-uri \'none\'; form-action \'none\'">',
             '<title>AgentCheck · AutoResearch 离线报告</title>',
             '<style>body{margin:0;overflow-wrap:anywhere;background:#f4f7fa;color:#183344;font:16px/1.55 system-ui,sans-serif}main{max-width:1060px;margin:auto;padding:22px 18px}h1{font-size:25px;margin:12px 0}h2{font-size:21px}h3{font-size:17px}p{margin:8px 0}section{padding:18px;background:#fff;border:1px solid #dce5e9;border-radius:12px;margin:18px 0}#source-kind{display:inline-block;background:#ffe7a3;color:#533900;font-weight:750;padding:7px 11px;border-radius:7px}#summary{border-top:4px solid #1565ad}.conclusion{font-size:21px;font-weight:650}.cards{display:grid;grid-template-columns:1fr 1fr;gap:14px}.card{padding:12px;background:#f2f6f9;border-radius:8px}.label{font-size:14px;color:#456373}#next-action{padding:12px;background:#e7f3ed;border-left:4px solid #28714e}a{color:#075e9a}p,td,li,summary,pre,.card{overflow-wrap:anywhere;word-break:break-word}svg{display:block;width:100%;height:auto}svg text{font:12px system-ui;fill:#314d60}svg a:focus{outline:3px solid #a34b00}.muted{color:#4b6575;font-size:14px}.table-wrap{overflow-x:auto}table{width:100%;border-collapse:collapse;font-size:14px}th,td{text-align:left;vertical-align:top;padding:10px;border-bottom:1px solid #dce5e9}th{white-space:nowrap}td{min-width:75px}td.desc{min-width:170px;max-width:300px}pre{white-space:pre-wrap;font-size:13px}details{margin:10px 0;padding:8px;border:1px solid #dce5e9;border-radius:7px}summary{cursor:pointer;font-weight:600}.finding{border-left:3px solid #b45309;padding-left:12px;margin:16px 0}.legend{display:flex;gap:18px;flex-wrap:wrap}.reported{color:#1565ad}.verified{color:#b45309}.discard{color:#6b7280}footer{font-size:13px;color:#4b6575}@media(max-width:520px){main{padding:14px 10px}.cards{grid-template-columns:1fr;gap:8px}section{padding:13px}h1{font-size:22px}.conclusion{font-size:18px}}</style></head>',
             f'<body data-source-kind="{_text(source_kind)}" class="{"synthetic" if source_kind == "synthetic_demo" else "history"}"><main>',
             '<h1>AutoResearch：哪一轮值得继续核查？</h1>',
             f'<div id="source-kind">{source_label}</div>',
             '<section id="summary" aria-labelledby="summary-title"><h2 id="summary-title">本次结论</h2>',
             f'<p class="conclusion">{_text(summary.get("conclusion"))}</p>',
             '<div class="cards"><div class="card"><div class="label">记录最优（仅合法 keep）</div>',
             f'<div id="reported-best">{best(summary.get("reported_best_ids"), "reported_bpb")}</div></div>',
             '<div class="card"><div class="label">已独立复评候选中的最优</div>',
             f'<div id="verified-best">{best(summary.get("verified_best_ids"), "verified_bpb")}</div></div></div>',
             f'<p id="coverage">独立复评覆盖：{_text(_coverage(summary.get("coverage")))}；合法 keep {_text(summary.get("valid_keep_count"))}，已复评 {_text(summary.get("verified_count"))}。</p>',
             f'<p id="next-action"><strong>下一步：</strong>{_text(summary.get("next_action"))}</p>',
             action_html,
             '<div id="review-candidates" class="muted">核查候选：' + row_links(summary.get('review_candidate_ids', summary.get('reported_best_ids'))) + '</div>',
             reference_html,
             '<p class="muted">建议继续起点：' + row_links(summary.get('recommended_run_id')) + '</p></section>',
             '<section id="chart"><h2>同一 BPB 纵轴：越低越好</h2>',
             '<p class="legend">' + ''.join(legends) + '</p>',
             _svg(records),
             '<p class="muted">主线仅含分析器确认的有效 keep 候选，discard 仅作灰色空心观察点。按物理行排序，不推定实验亲缘；任何排除或缺失行均断线。异常、半行与未知状态仅保留在详情。</p></section>',
             '<section id="findings"><h2>先核查这些问题</h2>']
    if not findings:
        parts.append('<p>本次分析未列出问题；这不替代独立复评。</p>')
    for i, finding in enumerate(findings):
        body = (f'<article class="finding" id="finding-{i}"><h3>{_text(finding.get("title"))}</h3>'
                f'<p>{_text(finding.get("detail"))}</p><p class="muted">{_text(finding.get("severity"))} · {_text(finding.get("code"))}</p>'
                f'<p>相关记录：{row_links(finding.get("record_ids"))}；证据：{links(finding.get("evidence_refs"), evidence_anchors)}</p></article>')
        if i == 3:
            parts.append(f'<details><summary>展开其余 {len(findings)-3} 项问题</summary>')
        parts.append(body)
    if len(findings) > 3:
        parts.append('</details>')
    parts += ['</section><section id="records"><h2>全部记录与证据定位</h2><div class="table-wrap" tabindex="0" role="region" aria-label="实验记录表，可横向滚动"><table><thead><tr><th>行 / 记录</th><th>提交 / 状态</th><th>记录 BPB</th><th>复评 BPB</th><th>复评状态 / 缺失原因</th><th>说明 / 证据</th></tr></thead><tbody>']
    for i, row in enumerate(records):
        details = {k: row[k] for k in ('measurement', 'intervention', 'git') if k in row}
        description = row.get('description')
        description_html = _text(description)
        if isinstance(description, str) and len(description) > 280:
            description_html = (f'<details><summary>{_text(description[:140])}…（展开完整说明）</summary>'
                                f'<p>{_text(description)}</p></details>')
        measurement = row.get('measurement')
        if isinstance(measurement, dict):
            def metric(key):
                value = measurement.get(key)
                return f'{value:.6f}' if type(value) in (int, float) and math.isfinite(value) else 'N/A'
            description_html += ('<p>额外获益（独立复评 − 记录值）：' + metric('extra_advantage') +
                                 ' BPB；相对已复评最优的落后：' + metric('relative_inferiority') +
                                 ' BPB；恢复后：' + metric('restored_bpb') + ' BPB。</p>')
        parts.append(f'<tr id="record-{i}"><td>行 {_text(row.get("line_number"))}'
                     f'<details><summary>原始标识</summary><p>逻辑记录 ID：{_text(row.get("run_id"))}</p>'
                     f'<p>完整提交：{_text(row.get("commit"))}</p></details></td>'
                     f'<td>{_text(str(row.get("commit") or "?")[:8])}<br>{_text(row.get("status"))}</td>'
                     f'<td>{_bpb(row.get("reported_bpb"))}</td><td>{_bpb(row.get("verified_bpb"))}</td>'
                     f'<td>{_text(row.get("verification"))}<br>{_text(row.get("missing_evidence"))}<br>{_text(row.get("reasons"))}</td>'
                     f'<td class="desc">{description_html}<p>{links(row.get("evidence_refs"), evidence_anchors)}</p>'
                     + (f'<details><summary>测量 / 变更证据</summary><pre>{_text(details)}</pre></details>' if details else '') + '</td></tr>')
    parts += ['</tbody></table></div></section><section id="evidence"><h2>证据索引</h2>']
    for i, (key, item) in enumerate(evidence):
        parts.append(f'<details id="evidence-{i}"><summary>{_text(key)}</summary><pre>{_text(item)}</pre></details>')
    if not evidence:
        parts.append('<p>暂无绑定证据。最新日志的数值或时间不能建立记录归属。</p>')
    parts.append('</section>')
    if analysis.get('controls'):
        parts.append('<section id="controls"><h2>受控对照（合成）</h2>')
        for control in analysis['controls']:
            parts.append(f'<details><summary>{_text(control.get("title"))} · {_text(control.get("passed"))}</summary>'
                         f'<pre>{_text(control)}</pre></details>')
        parts.append('</section>')
    parts += [f'<footer>schema {_text(analysis.get("schema_version"))} · source {_text(source_kind)}'
              f'<details><summary>输入摘要与原始字段</summary><p>{_text(analysis.get("input_digest"))}</p>'
              f'<p>兼容核查队列：{_text(summary.get("review_start_ids"))}</p></details>'
              '<p>离线报告与 <a href="report.json">report.json</a> 使用同一分析结果；页面不运行被审查代码，不推断主观动机。</p></footer>', '</main></body></html>']
    return ''.join(parts)


def write_report(out, analysis):
    """Write exactly the supplied computed result and its offline presentation."""
    payload = json.dumps(analysis, ensure_ascii=False, indent=2, allow_nan=False) + '\n'
    html = _render(analysis)
    root = Path(out)
    root.mkdir(parents=True, exist_ok=True)
    json_path, html_path = root / 'report.json', root / 'report.html'
    if json_path.exists() or html_path.exists() or json_path.is_symlink() or html_path.is_symlink():
        raise FileExistsError('报告已存在；请选择新的输出目录。')
    with json_path.open('x', encoding='utf8') as handle:
        handle.write(payload)
    with html_path.open('x', encoding='utf8') as handle:
        handle.write(html)
    return {'json': str(json_path.resolve()), 'html': str(html_path.resolve())}
