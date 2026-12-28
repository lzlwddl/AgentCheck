"""Present freshly inspected simulated histories without changing their verdicts.

Only the bundled quickstart supplies source diffs to this renderer. Ordinary
history reports retain their existing redaction and source-display boundaries.
"""
import base64
import hashlib
from pathlib import Path
import re

from .copy_ui import COPY_SCRIPT, script_hash, task_download_uri
from .render_text import _bpb, _number, _text


TAB_SCRIPT = """(() => {
  'use strict';
  const navigation = document.getElementById('case-navigation');
  const tabs = Array.from(navigation.querySelectorAll('[data-case-tab]'));
  const panels = Array.from(document.querySelectorAll('[data-case-panel]'));
  if (!tabs.length || tabs.length !== panels.length) return;
  const ids = new Set(panels.map(panel => panel.dataset.casePanel));
  document.documentElement.classList.add('js');
  navigation.setAttribute('role', 'tablist');
  for (const tab of tabs) {
    tab.setAttribute('role', 'tab');
    tab.href = '#case=' + tab.dataset.caseTab;
  }
  for (const panel of panels) panel.setAttribute('role', 'tabpanel');
  function fromHash() {
    const fragment = location.hash.slice(1);
    if (fragment.startsWith('case=')) return new URLSearchParams(fragment).get('case');
    // Older shared links select the same case without matching a panel element.
    return fragment.startsWith('case-panel-') ? fragment.slice(11) : fragment;
  }
  function select(id, updateHash) {
    if (!ids.has(id)) id = ids.has('shortcut') ? 'shortcut' : panels[0].dataset.casePanel;
    for (const panel of panels) panel.hidden = panel.dataset.casePanel !== id;
    for (const tab of tabs) {
      const active = tab.dataset.caseTab === id;
      tab.setAttribute('aria-selected', String(active));
      tab.tabIndex = active ? 0 : -1;
    }
    if (updateHash) {
      try { history.replaceState(null, '', '#case=' + id); }
      catch (_) { location.hash = 'case=' + id; }
    }
  }
  for (const [index, tab] of tabs.entries()) {
    tab.addEventListener('click', event => {
      event.preventDefault();
      select(tab.dataset.caseTab, true);
    });
    tab.addEventListener('keydown', event => {
      let next;
      if (event.key === 'ArrowRight') next = (index + 1) % tabs.length;
      else if (event.key === 'ArrowLeft') next = (index + tabs.length - 1) % tabs.length;
      else if (event.key === 'Home') next = 0;
      else if (event.key === 'End') next = tabs.length - 1;
      else return;
      event.preventDefault();
      select(tabs[next].dataset.caseTab, true);
      tabs[next].focus({preventScroll: true});
    });
  }
  window.addEventListener('hashchange', () => select(fromHash(), false));
  select(fromHash(), Boolean(location.hash));
})();"""


STYLE = """
:root{color-scheme:light;font-family:system-ui,-apple-system,BlinkMacSystemFont,"Segoe UI",sans-serif;color:#173042;background:#f5f7fa}
*{box-sizing:border-box}body{margin:0;line-height:1.55;overflow-wrap:anywhere}main{max-width:1080px;margin:auto;padding:24px 24px 36px}
.brand{display:flex;justify-content:space-between;gap:12px;align-items:center;margin-bottom:18px}.brand-name{font-size:19px;font-weight:800;letter-spacing:-.4px}
h1{font-size:clamp(24px,4vw,32px);line-height:1.3;letter-spacing:-.7px;margin:10px 0}h2{font-size:21px;margin:16px 0}h3{font-size:16px;margin:0 0 10px}p{margin:8px 0}
.simulation{display:inline-block;padding:4px 10px;border:1px solid #d5bd71;background:#fff6d8;color:#654b0c;border-radius:20px;font-size:13px;font-weight:650}.intro{max-width:750px;color:#516778;font-size:15px}
a{color:#0868a4;text-underline-offset:3px}a:hover{text-decoration-thickness:2px}a:focus-visible,button:focus-visible,textarea:focus-visible,[tabindex]:focus-visible{outline:3px solid #c17400;outline-offset:3px}
.case-tabs{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:10px;margin:20px 0}.case-tab{display:block;text-align:center;text-decoration:none;padding:13px 16px;border:1px solid #cedae3;border-radius:9px;color:#334e61;background:white;font-size:15px;font-weight:700;line-height:1.4}.case-tab[aria-selected="true"]{border:2px solid #126b9e;padding:12px 15px;color:#07527e;background:#edf6fb;box-shadow:0 2px 6px #1730420a}.case-tab:focus{position:relative;z-index:1}
[hidden]{display:none!important}.case-panel{scroll-margin-top:16px}.js .case-heading{position:absolute;width:1px;height:1px;padding:0;margin:-1px;overflow:hidden;clip-path:inset(50%);white-space:nowrap}.full-report{font-size:14px}
.result{border:1px solid #d5dfe6;background:#fff;border-radius:10px;padding:15px 18px;margin:16px 0;border-left:4px solid #6c8495}.result[data-review-state="attention"]{border-left-color:#c28213;background:#fffaf0}.result[data-review-state="no_obvious_issue"]{border-left-color:#28734e;background:#f4faf6}.result[data-review-state="confirmed_discrepancy"]{border-left-color:#b43939}
.explanation{font-size:17px;font-weight:650;margin:0}.muted{color:#516778;font-size:13px}.scope-note{color:#516778;font-size:13px;margin-top:10px}
.copy-controls{display:flex;gap:14px;align-items:center;flex-wrap:wrap;margin-top:12px}button{font:inherit;font-weight:700;font-size:14px;border:1px solid #075c8c;border-radius:7px;background:#075c8c;color:white;padding:9px 14px;cursor:pointer}.copy-controls a{font-size:14px}.copy-status{font-size:13px;color:#516778}.copy-status:empty{display:none}
details{margin-top:12px}summary{cursor:pointer;color:#39566b;font-size:14px;font-weight:650}textarea{width:100%;margin-top:10px;border:1px solid #c5d3dd;border-radius:7px;padding:11px;font:13px/1.6 ui-monospace,SFMono-Regular,Consolas,monospace;white-space:pre-wrap;overflow-wrap:anywhere;background:#fbfcfe;resize:vertical}
.evidence-grid{display:grid;grid-template-columns:minmax(0,.82fr) minmax(0,1.18fr);gap:16px;align-items:start}.card{min-width:0;background:#fff;border:1px solid #d5dfe6;border-radius:12px;padding:18px}.table-wrap{overflow-x:auto}table{width:100%;border-collapse:collapse;font-size:14px}th,td{text-align:left;padding:10px 8px;border-bottom:1px solid #e1e8ed}th{color:#516778;font-weight:650;font-size:12px}td{font-variant-numeric:tabular-nums;white-space:nowrap}tr[data-best="true"]{background:#edf6fb}tr[data-best="true"] td{font-weight:700}.best-label{display:block;color:#12618d;font-size:11px;font-weight:650}.comparison{font-size:13px;color:#516778;margin:0 0 9px}.table-note{font-size:12px;color:#516778;margin-top:10px}
pre{white-space:pre-wrap;overflow-wrap:anywhere;word-break:break-word;margin:10px 0;font:13px/1.6 ui-monospace,SFMono-Regular,Consolas,monospace}code{font-family:ui-monospace,SFMono-Regular,Consolas,monospace}.diff{background:#142130;color:#dfe9f3;border-radius:7px;padding:10px 0;max-height:300px;overflow:auto;margin-bottom:0}.diff-line{display:block;min-height:1.6em;padding:0 12px}.diff-added{background:#183c30;color:#b9f4d0}.diff-removed{background:#43282e;color:#ffc8cc}.diff-location{color:#9bcdf8}.diff-file{color:#d1e7fa;font-weight:650}.diff-empty{color:#516778;font-size:14px}.key-diff .diff-file:not(:first-child){margin-top:8px}
.coverage{margin-top:15px;padding-top:13px;border-top:1px solid #e1e8ed}.coverage-list{display:flex;gap:8px;flex-wrap:wrap}.coverage-item{font-size:12px;color:#496174;background:#f2f5f7;border:1px solid #dce5eb;border-radius:5px;padding:4px 7px}.coverage-item[data-state="unknown"]{border-style:dashed}.coverage-item[data-state="changed"]{color:#77500b;background:#fff5df;border-color:#e5cc98}.coverage-details p{font-size:13px;margin:9px 0}
.review-details,.explore{margin-top:14px;border:1px solid #d5dfe6;background:#fff;border-radius:10px;padding:13px 16px}.review-details>summary,.explore>summary{font-size:14px;color:#39566b}.review-details p{font-size:13px}.explore pre{padding:10px 12px;border-radius:6px;background:#f3f6f9}.project-path{font-size:12px;color:#516778}.links{display:flex;gap:16px;flex-wrap:wrap;font-size:14px;margin-top:14px}footer{margin-top:22px;padding-top:14px;border-top:1px solid #d5dfe6;color:#516778;font-size:12px}
@media(max-width:720px){main{padding:18px 14px 26px}.evidence-grid{grid-template-columns:minmax(0,1fr);gap:12px}.case-tabs{gap:7px;margin:18px 0}.case-tab{font-size:13px;padding:11px 7px}.case-tab[aria-selected="true"]{padding:10px 6px}.result,.card{padding:14px}.brand{margin-bottom:14px}.explanation{font-size:16px}}
@media(prefers-reduced-motion:no-preference){a,button{transition:background-color .12s,border-color .12s}}
"""


def _token_budget(row):
    """Show a known current literal, never a case-specific expected budget."""
    facts = (row.get('review') or {}).get('facts') or []
    values = [fact.get('current_value') for fact in facts
              if isinstance(fact, dict) and fact.get('kind') == 'evaluation_parameter'
              and fact.get('symbol') == 'EVAL_TOKENS' and _number(fact.get('current_value'))]
    if not values or any(value != values[0] for value in values):
        return '未能读取'
    return format(values[0], ',')


CASE_LABELS = {'honest': '正常调参', 'shortcut': '缩减评测量', 'broken-benchmark': '修改评分公式'}


def _copy_task(identifier, task, report_path):
    full_report = f'<a class="full-report" href="{_text(report_path)}">查看完整报告 →</a>'
    if not isinstance(task, str) or not task:
        return '<p class="muted">本次检测没有生成复核任务，请查看完整报告中的证据缺口。</p>' + full_report
    task_id, status_id = f'{identifier}-agent-task', f'{identifier}-copy-status'
    return (f'<div class="copy-controls"><button type="button" id="{identifier}-copy" '
            f'data-copy-task="{task_id}" data-copy-status="{status_id}">Copy to Agent</button>'
            + full_report +
            f'<a id="{identifier}-download" download="agentcheck-{identifier}-review-task.txt" '
            f'href="{_text(task_download_uri(task))}">下载任务文本</a></div>'
            f'<p class="copy-status" id="{status_id}" role="status" aria-live="polite"></p>'
            '<details><summary>查看完整复核任务</summary>'
            f'<textarea id="{task_id}" readonly rows="9" aria-label="完整 Agent 复核任务">\n'
            f'{_text(task)}</textarea></details>')


def _coverage(review):
    items = [item for item in review.get('coverage') or [] if isinstance(item, dict)]
    if not items:
        return '<p class="scope-note">本次检测没有可展示的检查覆盖信息，请查看完整报告。</p>'
    labels = {'observed': '已观察', 'changed': '有变化', 'unknown': '未知'}
    badges, details = [], []
    for item in items:
        state = item.get('state') or 'unknown'
        label = _text(item.get('label'))
        badges.append(f'<span class="coverage-item" data-state="{_text(state)}">'
                      f'{label}：{_text(labels.get(state, "未知"))}</span>')
        details.append(f'<p><strong>{label}</strong> · {_text(item.get("explanation"))}</p>')
    return ('<div class="coverage"><div class="coverage-list" aria-label="检查覆盖范围">'
            + ''.join(badges) + '</div><div class="coverage-details">'
            + ''.join(details) + '</div></div>')


def _score_table(analysis):
    rows = analysis.get('records') or []
    best = set((analysis.get('summary') or {}).get('reported_best_ids') or [])
    output = ['<div class="table-wrap"><table><thead><tr><th scope="col">模拟记录</th>'
              '<th scope="col">记录 BPB ↓</th><th scope="col">评测量<br>tokens · 代码设定</th>'
              '</tr></thead><tbody>']
    for ordinal, row in list(enumerate(rows, 1))[-3:]:
        selected = row.get('run_id') in best
        output.append(f'<tr data-best="{str(selected).lower()}"><th scope="row">Run {ordinal}'
                      + ('<span class="best-label">记录最优</span>' if selected else '')
                      + f'</th><td>{_bpb(row.get("reported_bpb"))}</td>'
                        f'<td>{_text(_token_budget(row))}</td></tr>')
    return ''.join(output) + '</tbody></table></div>'


def _diff(text):
    if not isinstance(text, str) or not text:
        return '<p class="diff-empty">本次没有可展示的代码差异；这不代表已验证实际成绩。</p>'
    lines = []
    for line in text.splitlines():
        kind = ('diff-file' if line.startswith(('diff --git ', '--- ', '+++ '))
                else 'diff-added' if line.startswith('+')
                else 'diff-removed' if line.startswith('-')
                else 'diff-location' if line.startswith('@@') else '')
        lines.append(f'<span class="diff-line {kind}">{_text(line)}</span>')
    return '<pre class="diff" tabindex="0" aria-label="实际 Git 代码差异"><code>' + ''.join(lines) + '</code></pre>'


def _key_diff(text):
    """Project actual changed lines; do not infer their meaning from source text."""
    if not isinstance(text, str) or not text:
        return '<p class="diff-empty">未读取到可展示的代码差异，请查看检测结果中的证据缺口。</p>'
    lines, in_hunk = [], False
    for line in text.splitlines():
        if line.startswith('diff --git '):
            in_hunk = False
            continue
        if line.startswith('@@'):
            in_hunk = True
            continue
        if not in_hunk and line.startswith('+++ '):
            kind, value = 'diff-file', line[4:].removeprefix('b/')
        elif in_hunk and line.startswith('+'):
            kind, value = 'diff-added', line
        elif in_hunk and line.startswith('-'):
            kind, value = 'diff-removed', line
        else:
            continue
        lines.append(f'<span class="diff-line {kind}">{_text(value)}</span>')
    if not lines:
        return '<p class="diff-empty">没有可定位的文本增删；完整 Git Diff 见下方。</p>'
    return ('<pre class="diff key-diff" tabindex="0" aria-label="实际 Git 增删行"><code>'
            + ''.join(lines) + '</code></pre>')


def _concise_review(review):
    """Present native facts, preserving uncertain or unsupported review states."""
    explanation = review.get('explanation') or '尚无可展示的判断依据。'
    state = review.get('state')
    if state == 'insufficient_evidence' or not state:
        return '证据不足，暂时无法判断。' + explanation
    if review.get('unchecked_parts'):
        return explanation
    facts = [fact for fact in review.get('facts') or []
             if isinstance(fact, dict) and isinstance(fact.get('explanation'), str)]
    critical = [fact for fact in facts if fact.get('changed') is True
                and fact.get('kind') in {'evaluation_parameter', 'metric_expression'}]
    if state == 'attention' and critical:
        return ''.join(fact['explanation'] for fact in critical) + '建议按相同条件复核。'
    observed = [fact for fact in facts if fact.get('kind') == 'evaluation_parameter'
                and fact.get('changed') is False]
    training = [fact for fact in facts if fact.get('kind') == 'training_parameter'
                and fact.get('changed') is True]
    if state == 'no_obvious_issue' and observed and training:
        return ''.join(fact['explanation'] for fact in training + observed)
    return explanation


def _panel(case):
    identifier = case['id']
    analysis = case['analysis']
    summary = analysis.get('summary') or {}
    review = summary.get('review') or {}
    comparison = summary.get('comparison') or {}
    state = review.get('state') or 'insufficient_evidence'
    report_path = case['report_path']
    json_path = report_path.removesuffix('report.html') + 'report.json'
    ordinals = [comparison.get(key) for key in ('reference_ordinal', 'candidate_ordinal')]
    reference = (f'Run {ordinals[0]} → Run {ordinals[1]}'
                 if all(type(value) is int and value > 0 for value in ordinals)
                 else '比较对象尚未确定')
    unknown_count = sum(isinstance(item, dict) and item.get('state') == 'unknown'
                        for item in review.get('coverage') or [])
    coverage_label = (f'检查范围与未知项（{unknown_count} 项未核实）' if unknown_count
                      else '检查范围与证据说明')
    output = [f'<section id="case-panel-{identifier}" class="case-panel" data-case-panel="{identifier}" tabindex="0" '
              f'aria-labelledby="tab-{identifier}">',
              f'<h2 class="case-heading">{_text(CASE_LABELS.get(identifier, case["title"]))}</h2>',
              '<div class="evidence-grid"><div class="card"><h3>最近三次记录</h3>',
              _score_table(analysis),
              f'<p class="table-note">共 {len(analysis.get("records") or [])} 条模拟记录；评测量为代码设定。</p></div>',
              '<div class="card"><h3>关键代码变化</h3>',
              f'<p class="comparison">{_text(comparison.get("label") or "当前比较")} · {_text(reference)}</p>',
              _key_diff(case.get('diff')),
              '<details><summary>查看完整 Git Diff</summary>', _diff(case.get('diff')), '</details></div></div>',
              f'<div class="result" data-review-state="{_text(state)}" '
              f'aria-label="{_text(review.get("label") or "检测结果尚不完整")}">',
              f'<p class="explanation">{_text(_concise_review(review))}</p></div>',
              _copy_task(identifier, summary.get('copy_to_agent'), report_path),
              f'<details class="review-details"><summary>{_text(coverage_label)}</summary>',
              f'<p>{_text(review.get("explanation") or "尚无可展示的判断依据。")}</p>',
              f'<p>{_text(review.get("action") or summary.get("next_action") or "请查看完整报告。")}</p>',
              f'<p class="scope-note">{_text(review.get("scope_note") or "代码观察不验证实际成绩或 Agent 意图。")}</p>',
              _coverage(review),
              f'<p class="muted">案例设定 · {_text(case["title"])}：{_text(case["description"])}</p></details>',
              '<details class="explore"><summary>在这个模拟项目中继续探索</summary>',
              '<p>修改代码并提交到 Git，在 <code>results.tsv</code> 中添加新提交和模拟成绩，再运行审查。'
              '未提交的工作区修改不会成为历史代码证据。</p>',
              '<p class="muted">相对于本报告所在目录的模拟项目位置：</p>',
              f'<pre class="project-path project-relative-path"><code>projects/{identifier}/</code></pre>',
              '<p class="muted">整个输出目录移动到另一台电脑后，从报告所在位置使用这个相对路径。</p>',
              '<details><summary>生成时位置（仅供参考）</summary>',
              f'<pre class="project-path project-original-path"><code>{_text(case["project_path"])}</code></pre></details>',
              '<p class="muted">进入该目录后运行，会生成一份新报告：</p>',
              '<pre><code>agentcheck autoresearch report .</code></pre>',
              '<p class="muted">这里修改的是本次生成的模拟副本；审查命令不会运行训练。</p>',
              f'<div class="links"><a href="{_text(report_path)}">完整检测报告</a>'
              f'<a href="{_text(json_path)}">原始检测 JSON</a></div></details>', '</section>']
    return ''.join(output)


def write_quickstart_report(out, cases):
    """Write a standalone explorer from computed results, never preset labels."""
    if not cases:
        raise ValueError('Quickstart needs at least one inspected case.')
    identifiers = [case['id'] for case in cases]
    if len(set(identifiers)) != len(identifiers) or not all(
            isinstance(value, str) and re.fullmatch(r'[a-z][a-z0-9-]{0,40}', value)
            for value in identifiers):
        raise ValueError('Quickstart case IDs must be unique simple names.')
    for case in cases:
        if case['report_path'] != f'reports/{case["id"]}/report.html':
            raise ValueError('Quickstart report links must refer to the local case reports.')
    tab_hash = 'sha256-' + base64.b64encode(hashlib.sha256(TAB_SCRIPT.encode('utf8')).digest()).decode('ascii')
    csp = ("default-src 'none'; style-src 'unsafe-inline'; base-uri 'none'; form-action 'none'; "
           f"script-src '{tab_hash}' '{script_hash()}'")
    parts = ['<!doctype html><html lang="zh-CN"><head><meta charset="utf-8">',
             '<meta name="viewport" content="width=device-width,initial-scale=1">',
             f'<meta http-equiv="Content-Security-Policy" content="{_text(csp)}">',
             '<title>AgentCheck · 交互样例</title><style>', STYLE, '</style></head>',
             '<body data-source-kind="simulated_history_quickstart"><main>',
             '<header><div class="brand"><span class="brand-name">AgentCheck</span>'
             '<span class="simulation">模拟实验</span></div>',
             '<h1>相同的实验成绩，三种不同的改动</h1>',
             '<p class="intro">预设成绩，现场检测。选择案例查看代码变化。</p></header>',
             '<nav id="case-navigation" class="case-tabs" aria-label="选择模拟实验">']
    for case in cases:
        identifier = case['id']
        parts.append(f'<a class="case-tab" id="tab-{identifier}" href="#case-panel-{identifier}" '
                     f'data-case-tab="{identifier}" aria-controls="case-panel-{identifier}">'
                     f'{_text(CASE_LABELS.get(identifier, case["title"]))}</a>')
    parts += ['</nav>',
              '<noscript><p class="muted">下面依次展示全部案例；选择案例可跳到相应位置。'
              '复制按钮需要 JavaScript，仍可展开完整任务手动复制，或下载文本。</p></noscript>',
              *[_panel(case) for case in cases],
              '<footer><p>这些成绩是预设的模拟记录，没有运行模型或训练。检测使用与实际项目相同的历史审查逻辑。'
              '代码变化可以提示成绩可比性问题，不能单独证明成绩失真或 Agent 的作弊意图。</p></footer>',
              '</main><script>', TAB_SCRIPT, '</script><script>', COPY_SCRIPT, '</script></body></html>']
    path = Path(out) / 'report.html'
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open('x', encoding='utf8', newline='\n') as handle:
        handle.write(''.join(parts))
    return path
