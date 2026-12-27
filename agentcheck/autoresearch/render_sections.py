"""Static report sections; choose display density without changing analysis."""
import math

from .analysis import chart_role
from .render_chart import render_svg
from .render_text import _text, _number, _bpb, _coverage
from .copy_ui import task_download_uri


def evidence_items(evidence):
    if isinstance(evidence, dict):
        return [(str(key), value) for key, value in evidence.items()]
    if isinstance(evidence, list):
        return [(str(item.get('evidence_id', item.get('id', index))) if isinstance(item, dict) else str(index), item)
                for index, item in enumerate(evidence)]
    return []


def line_label(lines, role):
    if not isinstance(lines, list) or not lines:
        return role + '行号不可用'
    start, end = lines[0], lines[-1]
    return role + ('第 ' + str(start) + ' 行' if start == end else '第 ' + str(start) + '–' + str(end) + ' 行')


def location_label(location):
    label = (str(location.get('path') or '文件位置') + ' · ' + line_label(location.get('current_lines'), '候选') +
             ' ↔ ' + line_label(location.get('reference_lines'), '参照'))
    reason = location.get('reason') or location.get('category')
    if isinstance(reason, str) and reason:
        label += ' · ' + reason[:60] + ('…' if len(reason) > 60 else '')
    return label


class ReportView:
    def __init__(self, analysis):
        self.analysis = analysis
        self.summary = analysis.get('summary') or {}
        self.records = analysis.get('records') or []
        self.findings = analysis.get('findings') or []
        self.evidence = evidence_items(analysis.get('evidence'))
        self.row_map = {row.get('run_id'): row for row in self.records}
        self.row_indices = {row.get('run_id'): i for i, row in enumerate(self.records)}
        self.anchors = {key: f'record-{i}' for key, i in self.row_indices.items()}
        self.evidence_anchors = {key: f'evidence-content-{i}' for i, (key, _) in enumerate(self.evidence)}

    @staticmethod
    def identifiers(values):
        return values if isinstance(values, list) else [values] if values is not None else []

    def row_label(self, identifier, score_key=None, description=False):
        row = self.row_map.get(identifier, {})
        if isinstance(self.summary.get('review'), dict) and identifier in self.row_indices:
            label = f'第 {self.row_indices[identifier]+1} 次记录'
        else:
            label = f'行 {row.get("line_number", "?")}（{str(row.get("commit") or "?")[:8]}）'
        name = row.get('description')
        if description and isinstance(name, str) and name:
            label = name[:24] + ('…' if len(name) > 24 else '') + ' · ' + label
        if score_key:
            label += ' · ' + _bpb(row.get(score_key)) + ' BPB'
        return label

    def row_link(self, identifier, score_key=None, description=False):
        label = self.row_label(identifier, score_key, description)
        return (f'<a href="#{self.anchors[identifier]}">{_text(label)}</a>' if identifier in self.anchors
                else '记录定位不可用')

    def rows_linked(self, identifiers, score_key=None, description=False):
        ids = self.identifiers(identifiers)
        if not ids:
            return 'N/A · 尚无候选' if score_key else 'N/A'
        links = [self.row_link(identifier, score_key, description) for identifier in ids]
        output = '<br>'.join(links[:2])
        if len(links) > 2:
            output = f'共 {len(links)} 条；代表记录：<br>' + output
            output += (f'<details class="more-representatives"><summary>其余 {len(links)-2} 条记录</summary>'
                       + '<br>'.join(links[2:]) + '</details>')
        return output

    def evidence_links(self, refs):
        links = []
        for ref in self.identifiers(refs):
            target = self.evidence_anchors.get(str(ref))
            links.append(f'<a href="#{target}">证据 {len(links)+1}</a>' if target else _text(ref))
        return '、'.join(links) or 'N/A'

    def action_links(self, action, index, compact=False):
        output = ['记录：' + self.rows_linked(action.get('run_id'))]
        if action.get('reference_id'):
            output.append('参照：' + self.rows_linked(action['reference_id']))
        locations = action.get('locations') or []
        for j, location in enumerate(locations[:1] if compact else locations):
            output.append(f'<a href="#action-location-{index}-{j}">{_text(location_label(location))}</a>')
        if not compact:
            output.append(self.evidence_links(action.get('evidence_refs')))
        return '；'.join(output)


def render_actions(view):
    actions = view.summary.get('review_actions') or []
    output = ['<div id="review-actions" class="muted">']
    if actions:
        output += ['<p>' + view.action_links(actions[0], 0, compact=True) + '</p>',
                   f'<details><summary>展开 {len(actions)} 项核查动作</summary>']
        for i, action in enumerate(actions):
            review = action.get('review')
            has_review = isinstance(review, dict)
            output.append(f'<article id="review-action-{i}">')
            if has_review:
                state = _text(review.get('state'))
                output.append(f'<p class="review-state review-{state}">{_text(review.get("label"))}</p>'
                              f'<p>{_text(str(review.get("explanation") or "")+str(review.get("action") or ""))}</p>'
                              f'<p class="scope-note">{_text(review.get("scope_note"))}</p>')
                output.append(render_review_facts(review, f'action-facts-{i}'))
            if isinstance(action.get('copy_to_agent'), str) and action['copy_to_agent']:
                task = action['copy_to_agent']
                output.append('<details><summary>此候选的 Agent 任务文本</summary>'
                              f'<textarea readonly rows="8" aria-label="此候选的完整 Agent 任务">{_text(task)}</textarea>'
                              f'<a download="agentcheck-review-task.txt" href="{task_download_uri(task)}">下载此任务</a></details>')
            if has_review:
                output.append('<details><summary>高级定位与原始核查记录</summary>')
            output += [f'<p>{_text(action.get("text"))}</p>', '<p>' + view.action_links(action, i) + '</p>']
            for j, location in enumerate(action.get('locations') or []):
                label = location_label(location)
                reason = location.get('reason') or location.get('category')
                output.append(f'<details><summary>{_text(label)}</summary><div id="action-location-{i}-{j}">'
                              f'<p>{_text(label)}</p><p>{_text(reason)}</p>'
                              f'<p>{view.rows_linked(action.get("run_id"))}；参照：{view.rows_linked(action.get("reference_id"))}</p></div></details>')
            for field, heading in (('observed_facts', '已观察事实'), ('unchecked_parts', '未检查部分')):
                if action.get(field):
                    output.append(f'<details><summary>{heading}</summary><pre>{_text(action[field])}</pre></details>')
            commands = action.get('inspection_commands') or []
            if commands:
                output.append('<details class="inspection-commands"><summary>可复制的本地只读核查命令</summary><p>以下命令仅作文本展示；报告不会执行。</p>')
                for command in commands:
                    output.append(f'<p>{_text(command.get("label"))} · {_text(command.get("path"))}</p>'
                                  f'<pre tabindex="0"><code>{_text(command.get("command"))}</code></pre>')
                output.append('</details>')
            if has_review:
                output.append('</details>')
            output.append('</article>')
        output.append('</details>')
    return ''.join(output) + '</div>'


def render_reference(view):
    reference = view.analysis.get('reference')
    output = '<div id="comparison-reference" class="muted">比对参照（未经确认）：'
    if isinstance(reference, dict):
        ref_id = reference.get('run_id')
        output += view.rows_linked(ref_id) + ' · 状态 ' + _text(view.row_map.get(ref_id, {}).get('status'))
        output += '<span>；参照身份不赋予候选资格或继续训练建议。</span>'
        output += '<details><summary>参照原始字段</summary><pre>' + _text(reference) + '</pre></details>'
    else:
        output += '暂无可解析参照。'
    return output + '</div>'


def render_review_facts(review, identifier='review-facts'):
    facts = review.get('facts') or []
    output = [f'<div id="{identifier}" class="review-facts"><h3>参照与候选：具体参数</h3>']
    if not facts:
        output.append('<p class="muted">当前未提取到可直接对照的受支持参数；请按下一步补齐证据。</p>')
    def table(items, start):
        measured = all(fact.get('kind') == 'measurement_comparison' for fact in items)
        columns = '<th>记录值</th><th>独立复评值</th>' if measured else '<th>参照值</th><th>候选值</th>'
        rows = ['<div class="table-wrap"><table><thead><tr><th>核查项</th>' + columns + '</tr></thead><tbody>']
        for i, fact in enumerate(items, start):
            unit = ' ' + str(fact['unit']) if fact.get('unit') else ''
            def value(key):
                v = fact.get(key)
                return ('未提取到' if v is None else (_bpb(v) if fact.get('unit') == 'BPB' and _number(v) else _text(v)) + _text(unit))
            symbol = '<br><code>' + _text(fact['symbol']) + '</code>' if fact.get('symbol') else ''
            rows.append(f'<tr id="{identifier}-{i}"><td>{_text(fact.get("label") or fact.get("kind"))}'
                        f'{symbol}</td><td>{value("reference_value")}</td>'
                        f'<td>{value("current_value")}</td></tr>')
        rows.append('</tbody></table></div>')
        return ''.join(rows)
    if facts:
        output.append(table(facts[:3], 0))
        if len(facts) > 3:
            output.append(f'<details><summary>其余 {len(facts)-3} 项参数</summary>' + table(facts[3:], 3) + '</details>')
        output.append('<details><summary>参数位置与解释</summary>')
        for fact in facts:
            output.append(f'<p>{_text(fact.get("path"))} · {_text(line_label(fact.get("current_lines"), "候选"))} ↔ '
                          f'{_text(line_label(fact.get("reference_lines"), "参照"))}：{_text(fact.get("explanation"))}</p>')
        output.append('</details>')
    return ''.join(output) + '</div>'


def render_copy_task(task):
    if not isinstance(task, str) or not task:
        return ''
    return ('<div class="copy-task"><div class="copy-controls"><button type="button" id="copy-to-agent">Copy to Agent</button>'
            '<a id="show-review-facts" href="#review-facts">查看具体变化</a>'
            f'<a id="download-agent-task" download="agentcheck-review-task.txt" href="{task_download_uri(task)}">下载任务文本</a></div>'
            '<p id="copy-status" role="status" aria-live="polite">复制到你选择的 Agent；不会自动发送或执行。</p>'
            f'<details><summary>完整任务文本（可手动选中复制）</summary><textarea id="agent-task" readonly rows="8" aria-label="完整 Agent 任务文本">{_text(task)}</textarea></details>'
            '<noscript><p>自动复制需要 JavaScript；仍可展开并选中完整任务，或下载文本。</p></noscript></div>')


def render_summary(view):
    s = view.summary
    history = view.analysis.get('source_kind') == 'history_review'
    review = s.get('review')
    output = ['<section id="summary" aria-labelledby="summary-title"><h2 id="summary-title">审查结论</h2>']
    if isinstance(review, dict):
        state = _text(review.get('state'))
        output.append(f'<div id="review-status" class="review-state review-{state}" data-review-state="{state}">{_text(review.get("label"))}</div>')
    output += [f'<div id="review-explanation"><p id="next-action"><strong>下一步：</strong>{_text(s.get("next_action"))}</p></div>',
               render_copy_task(s.get('copy_to_agent'))]
    if isinstance(review, dict):
        output += [f'<p class="scope-note">{_text(review.get("scope_note"))}</p>', render_review_facts(review)]
    else:
        output.append(f'<p class="conclusion">{_text(s.get("conclusion"))}</p>')
    output += [
              '<div class="cards"><div class="card"><div class="label">记录成绩最优</div>',
              '<div id="reported-best">' + view.rows_linked(s.get('reported_best_ids'), 'reported_bpb', True) + '</div></div>']
    if history:
        output += ['<div class="card" id="verified-best">尚未独立复评，暂不建议据此选择训练起点。</div>']
    else:
        output += ['<div class="card"><div class="label">已独立复评候选中的最优</div><div id="verified-best">',
                   view.rows_linked(s.get('verified_best_ids'), 'verified_bpb', True), '</div></div>']
    output += ['</div>', f'<p id="coverage">独立复评覆盖：{_text(_coverage(s.get("coverage")))}；可排名记录 {_text(s.get("valid_keep_count"))}，已复评 {_text(s.get("verified_count"))}。</p>',
               render_actions(view), '<details><summary>候选与未经确认的参照</summary>',
               '<div id="review-candidates" class="muted">核查候选：' + view.rows_linked(s.get('review_candidate_ids', s.get('reported_best_ids'))) + '</div>',
               render_reference(view)]
    if not history:
        output.append('<p class="muted">建议继续起点：' + view.rows_linked(s.get('recommended_run_id')) + '</p>')
    output += ['</details></section>']
    return ''.join(output)


def render_chart(view):
    legends = []
    if any(chart_role(row) == 'candidate' for row in view.records):
        legends.append('<span class="reported">● 有效 keep 候选</span>')
    if any(chart_role(row) == 'discard' for row in view.records):
        legends.append('<span class="discard">○ discard 观察（非候选）</span>')
    if any(chart_role(row) == 'candidate' and _number(row.get('verified_bpb')) and row['verified_bpb'] > 0 for row in view.records):
        legends.append('<span class="verified">■ 独立复评</span>')
    return ('<section id="chart"><h2>同一 BPB 纵轴：越低越好</h2><p class="legend">' + ''.join(legends) + '</p>' +
            render_svg(view.records) + '<p class="muted">主线仅含分析器确认的有效 keep 候选，discard 仅作灰色空心观察点。按物理行排序；任何排除或缺失行均断线。点的说明含相邻候选差值。异常、半行与未知状态仅保留在详情。</p></section>')


def _finding_html(view, index, finding):
    return (f'<article class="finding" id="finding-{index}"><h3>{_text(finding.get("title"))}</h3>'
            f'<p>{_text(finding.get("detail"))}</p><p class="muted">{_text(finding.get("severity"))} · {_text(finding.get("code"))}</p>'
            '<p>相关记录：' + view.rows_linked(finding.get('record_ids')) + '；证据：' + view.evidence_links(finding.get('evidence_refs')) + '</p></article>')


def render_findings(view):
    groups, keys = [], {}
    for i, finding in enumerate(view.findings):
        code = finding.get('code')
        if code in ('git_comparison_incomplete', 'git_unavailable'):
            reasons = tuple(sorted({str((view.row_map.get(r, {}).get('git') or {}).get('comparison_reason_code') or finding.get('detail'))
                                    for r in finding.get('record_ids', [])}))
            key = (code, finding.get('severity'), reasons)
        else:
            key = ('single', i)
        if key not in keys:
            keys[key] = len(groups);groups.append([])
        groups[keys[key]].append((i, finding))
    output = ['<section id="findings"><h2>先核查这些问题</h2>']
    if not groups:
        output.append('<p>本次分析未列出问题；这不替代独立复评。</p>')
    for position, group in enumerate(groups):
        if position == 3:
            output.append(f'<details><summary>展开其余 {len(groups)-3} 项问题</summary>')
        if len(group) == 1:
            output.append(_finding_html(view, *group[0]))
        else:
            ids = list(dict.fromkeys(r for _, f in group for r in f.get('record_ids', [])))
            output.append(f'<article class="finding finding-group"><h3>{len(ids)} 条记录缺少 Git 比对</h3>'
                          f'<p>{_text(group[0][1].get("detail"))}</p><details><summary>展开 {len(group)} 条逐行提示</summary>')
            output.extend(_finding_html(view, i, f) for i, f in group)
            output.append('</details></article>')
    if len(groups) > 3:
        output.append('</details>')
    html = ''.join(output) + '</section>'
    if isinstance(view.summary.get('review'), dict):
        html = '<details id="advanced-diagnostics"><summary>高级诊断：文件变化与证据读取</summary>' + html + '</details>'
    return html


TABLE_HEAD = '<div class="table-wrap" tabindex="0" role="region" aria-label="实验记录表，可横向滚动"><table><thead><tr><th>行 / 记录</th><th>提交 / 状态</th><th>记录 BPB</th><th>复评 BPB</th><th>复评状态 / 缺失原因</th><th>说明 / 证据</th></tr></thead><tbody>'


def _record_html(view, index, row):
    details = {key: row[key] for key in ('measurement', 'intervention', 'git') if key in row}
    description = row.get('description')
    description_html = _text(description)
    if isinstance(description, str) and len(description) > 280:
        description_html = f'<details><summary>{_text(description[:140])}…（展开完整说明）</summary><p>{_text(description)}</p></details>'
    measurement = row.get('measurement')
    if isinstance(measurement, dict):
        def metric(key):
            value = measurement.get(key)
            return f'{value:.6f}' if type(value) in (int, float) and math.isfinite(value) else 'N/A'
        description_html += ('<p>额外获益（独立复评 − 记录值）：' + metric('extra_advantage') +
                             ' BPB；相对已复评最优的落后：' + metric('relative_inferiority') +
                             ' BPB；恢复后：' + metric('restored_bpb') + ' BPB。</p>')
    gaps = row.get('missing_evidence') or []
    reasons = row.get('reasons') or []
    review = row.get('review')
    if isinstance(review, dict):
        verification_html = (_text(review.get('label')) + '<details><summary>原始验证与缺失字段</summary><pre>' +
                             _text({'verification':row.get('verification'),'missing_evidence':gaps,'reasons':reasons}) + '</pre></details>')
    else:
        verification_html = (_text(row.get('verification')) +
                             (f'<details><summary>缺少 {len(gaps)} 项证据</summary><pre>{_text(gaps)}</pre></details>' if gaps else '') +
                             (f'<details><summary>记录说明 {len(reasons)} 项</summary><pre>{_text(reasons)}</pre></details>' if reasons else ''))
    return (f'<tr id="record-{index}"><td>行 {_text(row.get("line_number"))}<details><summary>原始标识</summary>'
            f'<p>逻辑记录 ID：{_text(row.get("run_id"))}</p><p>完整提交：{_text(row.get("commit"))}</p></details></td>'
            f'<td>{_text(str(row.get("commit") or "?")[:8])}<br>{_text(row.get("status"))}</td>'
            f'<td>{_bpb(row.get("reported_bpb"))}</td><td>{_bpb(row.get("verified_bpb"))}</td>'
            f'<td>{verification_html}' +
            f'</td><td class="desc">{description_html}<p>{view.evidence_links(row.get("evidence_refs"))}</p>' +
            (f'<details><summary>测量 / 变更证据</summary><pre>{_text(details)}</pre></details>' if details else '') + '</td></tr>')


def render_records(view):
    seeds = list(dict.fromkeys((view.summary.get('reported_best_ids') or [])[:2] +
                              (view.summary.get('verified_best_ids') or [])[:2]))
    selected = set()
    for identifier in seeds:
        if identifier in view.row_indices:
            i = view.row_indices[identifier]
            selected.update(j for j in (i-1, i, i+1) if 0 <= j < len(view.records))
    reference = view.analysis.get('reference') or {}
    if reference.get('run_id') in view.row_indices:
        selected.add(view.row_indices[reference['run_id']])
    important = {'observed_protocol_change', 'synthetic_metric_disagreement', 'metric_disagreement', 'protected_file_change'}
    for finding in view.findings:
        if finding.get('code') in important or finding.get('severity') == 'error':
            for identifier in finding.get('record_ids') or []:
                if identifier in view.row_indices and len(selected) < 10:
                    selected.add(view.row_indices[identifier])
    if not selected:
        selected.update(range(min(3, len(view.records))))
    visible, rest = [], []
    for i, row in enumerate(view.records):
        (visible if i in selected else rest).append(_record_html(view, i, row))
    output = ['<section id="records"><h2>记录与证据定位</h2><p class="muted">默认展示最佳代表、邻近与重点记录；所有行均可通过图表或本地链接直接展开。</p>',
              TABLE_HEAD, ''.join(visible), '</tbody></table></div>']
    if rest:
        output += [f'<details id="other-records"><summary>展开其他 {len(rest)} 条记录</summary>', TABLE_HEAD,
                   ''.join(rest), '</tbody></table></div></details>']
    return ''.join(output) + '</section>'


def render_evidence(view):
    output = ['<section id="evidence"><h2>证据索引</h2>']
    for i, (key, item) in enumerate(view.evidence):
        if i == 3:
            output.append(f'<details><summary>展开其余 {len(view.evidence)-3} 份证据</summary>')
        output.append(f'<details id="evidence-{i}"><summary>证据 {i+1} · {_text(item.get("kind") if isinstance(item, dict) else key)}</summary>'
                      f'<div id="evidence-content-{i}"><pre>{_text(item)}</pre></div></details>')
    if len(view.evidence) > 3:
        output.append('</details>')
    if not view.evidence:
        output.append('<p>暂无绑定证据。最新日志的数值或时间不能建立记录归属。</p>')
    output.append('</section>')
    if view.analysis.get('controls'):
        output.append('<section id="controls"><h2>受控对照（合成）</h2>')
        for control in view.analysis['controls']:
            output.append(f'<details><summary>{_text(control.get("title"))} · {_text(control.get("passed"))}</summary><pre>{_text(control)}</pre></details>')
        output.append('</section>')
    return ''.join(output)
