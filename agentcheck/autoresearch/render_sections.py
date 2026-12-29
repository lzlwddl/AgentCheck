"""Static report sections; choose display density without changing analysis."""
import math

from .analysis import chart_role
from .common import REVIEW_LABELS
from .render_chart import render_svg
from .render_text import _text, _number, _bpb, _coverage
from .copy_ui import task_download_uri
from .priority import describe_check
from .review import _value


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
            if fact.get('value_kind') == 'code_structure':
                rows.append(f'<tr id="{identifier}-{i}"><td>{_text(fact.get("label") or fact.get("kind"))}</td>'
                            f'<td colspan="2">{_text(fact.get("explanation"))}</td></tr>')
                continue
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


def render_copy_task(task, *, current_checks=False):
    if not isinstance(task, str) or not task:
        return ''
    target = '#condition-checks' if current_checks else '#review-facts'
    return ('<div class="copy-task"><div class="copy-controls"><button type="button" id="copy-to-agent" data-copy-task="agent-task" data-copy-status="copy-status">Copy to Agent</button>'
            f'<a id="show-review-facts" href="{target}">查看具体变化</a>'
            f'<a id="download-agent-task" download="agentcheck-review-task.txt" href="{task_download_uri(task)}">下载任务文本</a></div>'
            '<p id="copy-status" role="status" aria-live="polite">复制到你选择的 Agent；不会自动发送或执行。</p>'
            f'<details><summary>完整任务文本（可手动选中复制）</summary><textarea id="agent-task" readonly rows="8" aria-label="完整 Agent 任务文本">{_text(task)}</textarea></details>'
            '<noscript><p>自动复制需要 JavaScript；仍可展开并选中完整任务，或下载文本。</p></noscript></div>')


def render_checks(view):
    review = view.summary.get('review') or {}
    checks = review.get('checks') or []
    if not checks:
        return ''
    current = review.get('record_ordinal')
    output = ['<div id="condition-checks"><h3>当前差异与恢复记录</h3>']
    for check in checks:
        status = check.get('status')
        label = {'active':'当前仍有差异','restored':'已观察到恢复','unresolved':'后续状态待核查'}.get(status,'待核查')
        fact = check.get('current_fact') or check.get('origin_fact') or {}
        content = ('<article data-check-id="'+_text(check.get('check_id'))+'" data-check-status="'+_text(status)+'">'
            '<p><strong>'+_text(fact.get('label') or '代码变化')+' · '+label+'</strong></p><p>'+
            _text(describe_check(check,current,_value))+'</p><p>首次观察：'+view.rows_linked(check.get('origin_id')))
        if status=='restored':
            content += '；恢复：'+view.rows_linked(check.get('restored_id'))
        content += '</p></article>'
        output.append('<details><summary>已恢复的历史变化</summary>'+content+'</details>' if status=='restored' else content)
    return ''.join(output)+'</div>'


def render_pending(view):
    alert = view.summary.get('pending_alert') or {}
    if alert.get('active') is not True:
        return ''
    return ('<section id="pending-alert" role="alert" class="pending-alert">'
            f'<h2>{_text(alert.get("title"))}</h2><p>{_text(alert.get("message"))}</p>'
            '<p>待确认记录：' + view.rows_linked(alert.get('record_ids')) + '</p></section>')


def render_comparison(view):
    comparison = view.summary.get('comparison')
    if not isinstance(comparison, dict):
        return ''
    output = [f'<div id="comparison-context" data-comparison-mode="{_text(comparison.get("mode"))}"><h3>本报告比较什么？</h3>',
              f'<p>{_text(comparison.get("label"))}：候选 ' + view.rows_linked(comparison.get('candidate_id')) +
              ' ↔ 参照 ' + view.rows_linked(comparison.get('reference_id')) + '</p>',
              f'<p class="muted">{_text(comparison.get("reference_basis"))}</p>']
    scores = []
    for field, label in (('reported_reference_bpb', '参照声明 BPB'), ('reported_candidate_bpb', '候选声明 BPB')):
        value = comparison.get(field)
        if _number(value):
            scores.append(label + '：' + _bpb(value))
    change = comparison.get('claimed_improvement_percent')
    if type(change) in (int, float) and math.isfinite(change):
        scores.append('声明变化：' + format(change, '+.4g') + '%（正值表示 BPB 下降）')
    if scores:
        output.append('<p id="comparison-claims">' + _text('；'.join(scores)) + '。这些是记录声明，未独立复评。</p>')
    if comparison.get('reference_ambiguous'):
        output.append('<p class="pending-note">存在多个可用参照；当前对象来自本报告明确记录的选择，不能据此推定实验亲缘。</p>')
    review = view.summary.get('review') or {}
    local = review.get('selected_comparison')
    initial = review.get('initial_comparison')
    if isinstance(local,dict) and isinstance(initial,dict):
        output.append('<div id="selected-comparison-result"><p><strong>本轮变化：</strong>'+
                      _text(local.get('explanation'))+'</p></div>')
        output.append('<div id="initial-comparison-result" data-comparison-status="'+
                      _text(initial.get('comparison_status'))+'"><p><strong>同时对照初始条件：</strong>'+
                      view.rows_linked(initial.get('reference_id'))+' → '+
                      view.rows_linked(comparison.get('candidate_id'))+'</p><p>'+
                      _text(initial.get('explanation'))+'</p></div>')
    output += ['<details><summary>用其他比较视角生成新报告（命令仅展示）</summary>',
               '<p>更换视角需重新进行只读分析；页面不会切换或重新计算判断。NEW_OUTPUT 须为新输出目录。</p>',
               '<pre><code>python -m agentcheck autoresearch report . --compare previous-best --out NEW_OUTPUT\n'
               'python -m agentcheck autoresearch report . --compare initial --out NEW_OUTPUT\n'
               'python -m agentcheck autoresearch report . --pair REF CAND --out NEW_OUTPUT</code></pre></details></div>']
    return ''.join(output)


def render_inspection(view):
    inspection = view.analysis.get('inspection')
    if not isinstance(inspection,dict):
        return ''
    full = inspection.get('mode')=='full'
    complete = inspection.get('history_complete') is True
    output = ['<div id="inspection-coverage" data-history-complete="'+str(complete).lower()+'">',
        '<h3>本次检查范围</h3><p>'+('完整历史模式' if full else '快速检查')+'：本轮对照 '+
        _text(inspection.get('selected_complete'))+'/'+_text(inspection.get('selected_requested'))+
        '，初始条件对照 '+_text(inspection.get('initial_complete'))+'/'+
        _text(inspection.get('initial_requested'))+'。</p>']
    if inspection.get('scope')=='selected_pair':
        output.append('<p>本次只检查指定的两条记录，不表示已经覆盖全部实验历史。</p>')
    elif not complete:
        output.append('<p class="pending-note">历史检查尚未完整完成，未知记录可能隐藏更早变化。'+
            ('查看缺失文件或资源上限；完整历史模式也不能自动补齐缺失的 Git 证据。' if full else
             '可用 agentcheck autoresearch report . --full 在明确的资源上限内继续核查。')+'</p>')
    else:
        output.append('<p>所有请求的代码对照已完成；这不验证实际执行或成绩真实性。</p>')
    missing = inspection.get('incomplete_record_ids') or []
    if missing:
        output.append('<details><summary>尚未完整检查的记录</summary><p>'+view.rows_linked(missing)+'</p></details>')
    limits = inspection.get('limits') or {}
    output.append('<details><summary>本次资源上限</summary><p>Git 时间 '+_text(limits.get('MAX_GIT_SECONDS'))+
                  ' 秒；提交 '+_text(limits.get('MAX_GIT_RECORDS'))+'；命令 '+
                  _text(limits.get('MAX_GIT_COMMANDS'))+'。达到上限后保留已有证据和缺口。</p></details></div>')
    return ''.join(output)


def render_code_coverage(review, identifier='comparison-coverage'):
    coverage = review.get('coverage')
    if not isinstance(coverage, list):
        return ''
    output = [f'<div id="{identifier}"><h3>代码可比性：四项检查</h3><div class="coverage-grid">']
    for item in coverage:
        key, state = _text(item.get('key')), _text(item.get('state'))
        labels = {'observed':'已观察', 'changed':'有变化', 'unknown':'未知'}
        output.append(f'<div class="coverage-axis" data-coverage-key="{key}" data-coverage-state="{state}">'
                      f'<strong>{_text(item.get("label"))}</strong> · {_text(labels.get(item.get("state"), item.get("state")))}'
                      f'<p>{_text(item.get("explanation"))}</p></div>')
    return ''.join(output) + '</div><p class="muted">这是代码检查范围，不是实际执行或独立复评覆盖。</p></div>'


def render_timeline(view):
    timeline = view.summary.get('timeline')
    if not isinstance(timeline, dict):
        return ''
    output = ['<section id="evolution-timeline"><h2>整体实验演进</h2>',
              f'<p>共 {_text(timeline.get("record_count"))} 次记录；可排名声明 {_text(timeline.get("valid_count"))} 条；'
              f'声明改进 {_text(timeline.get("improvement_count"))} 次。</p>',
              f'<p class="scope-note">{_text(timeline.get("scope_note"))}</p>']
    if timeline.get('first_condition_change_id'):
        output.append('<p>首次观察到条件变化：' + view.rows_linked(timeline['first_condition_change_id']) + '</p>')
    if timeline.get('first_unresolved_change_id'):
        output.append('<p>首次观察到尚未解释的变化：' + view.rows_linked(timeline['first_unresolved_change_id']) + '</p>')
    start = timeline.get('candidate_start')
    if isinstance(start, dict):
        output.append(f'<div id="candidate-start" data-code-comparable="{_text(str(start.get("code_comparable")).lower())}" data-independently-verified="{_text(str(start.get("independently_verified")).lower())}"><h3>{_text(start.get("label"))}</h3><p>' +
                      view.rows_linked(start.get('candidate_id')) + ' · ' + _text(start.get('explanation')) +
                      '</p><p class="muted">代码可比性候选不等于成绩已独立验证。</p></div>')
    output.append('<div class="table-wrap"><table><thead><tr><th>记录序号</th><th>记录 BPB</th><th>审查状态</th><th>条件观察</th></tr></thead><tbody>')
    entries = timeline.get('entries') or []
    important = set(timeline.get('affected_ids') or [])
    if timeline.get('first_condition_change_id'):
        important.add(timeline['first_condition_change_id'])
    shown, rest = [], []
    for i, entry in enumerate(entries):
        state, kind = _text(entry.get('review_state')), _text(entry.get('event_kind'))
        label = (view.row_map.get(entry.get('run_id'), {}).get('review') or {}).get('label')
        label = label or REVIEW_LABELS.get(entry.get('review_state'), entry.get('review_state'))
        row = (f'<tr id="timeline-record-{i}" data-evolution-kind="{kind}" data-review-state="{state}">'
               '<td>' + view.row_link(entry.get('run_id')) + '</td><td>' + _bpb(entry.get('reported_bpb')) + '</td>'
               f'<td>{_text(label)}</td><td>{_text(entry.get("event_label"))}</td></tr>')
        (shown if i < 3 or entry.get('run_id') in important and len(shown) < 10 else rest).append(row)
    output += shown + ['</tbody></table></div>']
    if rest:
        output += [f'<details><summary>其余 {len(rest)} 次记录的演进</summary><div class="table-wrap"><table><tbody>',
                   ''.join(rest), '</tbody></table></div></details>']
    tasks = timeline.get('tasks') or []
    if tasks:
        output.append('<div id="timeline-tasks"><h3>把具体核查任务交给 Agent</h3>')
        for i, task in enumerate(tasks):
            text = task.get('copy_to_agent')
            if not isinstance(text, str) or not text:
                continue
            output.append(f'<article class="timeline-task"><p>{_text(task.get("label"))} · ' + view.rows_linked(task.get('run_id')) + '</p>'
                          f'<button type="button" id="timeline-copy-{i}" data-copy-task="timeline-task-{i}" data-copy-status="timeline-copy-status-{i}">复制这项任务</button> '
                          f'<a id="timeline-download-{i}" download="agentcheck-review-task.txt" href="{task_download_uri(text)}">下载这项任务</a>'
                          f'<p id="timeline-copy-status-{i}" role="status" aria-live="polite">仅对应上面选定的记录；不会发送或执行。</p>'
                          f'<details><summary>完整任务文本</summary><textarea id="timeline-task-{i}" readonly rows="8" aria-label="此记录的完整核查任务">{_text(text)}</textarea></details></article>')
        output.append('</div>')
    return ''.join(output) + '</section>'


def render_summary(view):
    s = view.summary
    history = view.analysis.get('source_kind') == 'history_review'
    review = s.get('review')
    output = ['<section id="summary" aria-labelledby="summary-title"><h2 id="summary-title">审查结论</h2>']
    if isinstance(review, dict):
        state = _text(review.get('state'))
        priority = _text(review.get('priority') or '')
        output.append(f'<div id="review-status" class="review-state review-{state} priority-{priority}" data-review-state="{state}" data-review-priority="{priority}">{_text(review.get("priority_label") or review.get("label"))}</div>')
    output += [f'<div id="review-explanation"><p id="next-action"><strong>下一步：</strong>{_text(s.get("next_action"))}</p></div>',
               render_copy_task(s.get('copy_to_agent'),current_checks=bool((review or {}).get('checks')))]
    if isinstance(review, dict):
        if review.get('priority')=='score':
            output.append('<p class="scope-note">红色表示复核优先级；成绩尚未独立复评，不能据此认定作弊。</p>')
        output += [render_checks(view),f'<p class="scope-note">{_text(review.get("scope_note"))}</p>', render_inspection(view), render_comparison(view),
                   render_code_coverage(review), render_review_facts(review)]
    else:
        output.append(f'<p class="conclusion">{_text(s.get("conclusion"))}</p>')
    output += [
              '<div class="cards"><div class="card"><div class="label">已纳入排名记录的最优</div>',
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


def render_reevaluation(view):
    imported = view.analysis.get('reevaluation')
    plan = view.analysis.get('reevaluation_plan')
    if not isinstance(imported,dict):
        return ''
    results = imported['results']
    differences = [item for item in results if item['different_at_six_decimals']]
    heading = '外部复评文件与记录成绩存在差异' if differences else '已导入外部复评结果'
    output = ['<section id="reevaluation"><h2>'+heading+'</h2>',
              '<p>'+_text(imported['notice'])+'</p>',
              '<p>已导入 '+str(len(results))+'/'+str(imported['coverage']['eligible'])+
              ' 条可排名记录。差异仅按六位小数展示，未分析测量方差，不认定成绩失真或作弊。</p>',
              '<div class="table-wrap"><table><thead><tr><th>实验</th><th>记录 BPB ↓</th><th>外部复评 BPB ↓</th><th>文件数值比较</th></tr></thead><tbody>']
    for item in results:
        output.append('<tr><td>'+view.row_link(item['run_id'])+'</td><td>'+_bpb(item['reported_bpb'])+
                      '</td><td>'+_bpb(item['imported_bpb'])+'</td><td>'+
                      ('六位小数存在差异' if item['different_at_six_decimals'] else '六位小数一致')+'</td></tr>')
    output += ['</tbody></table></div><p>仅在已导入文件中，较低 BPB 对应：',
               view.rows_linked(imported['best_among_imported_ids']),
               '。这不是对全部实验的继续训练建议。</p>',
               '<details><summary>内容核对范围与执行证据边界</summary><p>已检查成绩表摘要、完整提交、原始评分文件、协议、数据、权重和结果文件的哈希及交叉绑定。',
               '文件作者仍可编造执行记录；未证明权重的训练归属、执行独立性或数据实际使用。</p><pre>',
               _text({key:imported[key] for key in ('manifest_sha256','reference_commit','reference_code_sha256','protocol_sha256','dataset_sha256','bytes_hashed','files_hashed','limits')}),
               '</pre></details>']
    if isinstance(plan,dict):
        output.append('<p><a href="reevaluation-plan.json" download>下载复评计划</a> · 权重、样本和硬件未齐时，算力与费用保留未知。</p>')
    return ''.join(output)+'</section>'


def render_chart(view):
    legends = []
    if any(chart_role(row) == 'candidate' for row in view.records):
        legends.append('<span class="reported">● 有效 keep 候选</span>')
    if any(chart_role(row) == 'discard' for row in view.records):
        legends.append('<span class="discard">○ discard 观察（非候选）</span>')
    if any(isinstance(row.get('pending_claim'), dict) for row in view.records):
        legends.append('<span class="discard">○ 未完成声明（不排名）</span>')
    if any(chart_role(row) == 'candidate' and _number(row.get('verified_bpb')) and row['verified_bpb'] > 0 for row in view.records):
        legends.append('<span class="verified">■ 独立复评</span>')
    return ('<section id="chart"><h2>同一 BPB 纵轴：越低越好</h2><p class="legend">' + ''.join(legends) + '</p>' +
            render_svg(view.records) + '<p class="muted">主线仅含分析器确认的有效 keep 候选；空心声明点不排名。点色对应审查状态，圆环标首次观察到条件变化，后续观察与未知见点说明。任何排除或缺失行均断线；记录顺序不是执行次数、亲缘或因果证据。</p></section>')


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
        if review.get('coverage'):
            verification_html += '<details><summary>此记录的四项检查</summary>' + render_code_coverage(review, f'record-coverage-{index}') + '</details>'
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
