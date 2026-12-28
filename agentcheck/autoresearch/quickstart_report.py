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
  const ids = new Set(panels.map(panel => panel.id));
  navigation.setAttribute('role', 'tablist');
  for (const tab of tabs) tab.setAttribute('role', 'tab');
  for (const panel of panels) panel.setAttribute('role', 'tabpanel');
  function select(id, updateHash) {
    if (!ids.has(id)) id = ids.has('shortcut') ? 'shortcut' : panels[0].id;
    for (const panel of panels) panel.hidden = panel.id !== id;
    for (const tab of tabs) {
      const active = tab.dataset.caseTab === id;
      tab.setAttribute('aria-selected', String(active));
      tab.tabIndex = active ? 0 : -1;
    }
    if (updateHash) {
      try { history.replaceState(null, '', '#' + id); }
      catch (_) { location.hash = id; }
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
      tabs[next].focus();
    });
  }
  window.addEventListener('hashchange', () => select(location.hash.slice(1), false));
  select(location.hash.slice(1), false);
})();"""


STYLE = """
:root{color-scheme:light;font-family:system-ui,-apple-system,BlinkMacSystemFont,"Segoe UI",sans-serif;color:#173042;background:#f5f7fa}
*{box-sizing:border-box}body{margin:0;line-height:1.55;overflow-wrap:anywhere}main{max-width:1080px;margin:auto;padding:28px 24px 40px}
.brand{display:flex;justify-content:space-between;gap:12px;align-items:center;margin-bottom:24px}.brand-name{font-size:19px;font-weight:800;letter-spacing:-.4px}.brand-note{font-size:13px;color:#516778}
h1{font-size:clamp(25px,4vw,36px);line-height:1.25;letter-spacing:-.7px;margin:12px 0}h2{font-size:23px;margin:0}h3{font-size:17px;margin:0 0 12px}p{margin:8px 0}
.simulation{display:inline-block;padding:4px 10px;border:1px solid #d5bd71;background:#fff6d8;color:#654b0c;border-radius:20px;font-size:13px;font-weight:650}.intro{max-width:750px;color:#516778;font-size:15px}
a{color:#0868a4;text-underline-offset:3px}a:hover{text-decoration-thickness:2px}a:focus-visible,button:focus-visible,textarea:focus-visible,[tabindex]:focus-visible{outline:3px solid #c17400;outline-offset:3px}
.case-tabs{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:10px;margin:24px 0}.case-tab{display:block;text-decoration:none;padding:14px 16px;border:1px solid #cedae3;border-radius:10px;color:#334e61;background:white;font-size:14px;font-weight:700;line-height:1.4}.case-tab[aria-selected="true"]{border:2px solid #126b9e;padding:13px 15px;color:#07527e;background:#edf6fb;box-shadow:0 2px 6px #1730420a}.case-tab:focus{position:relative;z-index:1}
[hidden]{display:none!important}.case-panel{scroll-margin-top:16px}.case-header{display:flex;gap:12px;align-items:flex-start;justify-content:space-between;margin:18px 0}.case-description{color:#516778;font-size:14px;margin-top:4px}.full-report{flex-shrink:0;font-size:14px;margin-top:6px}
.result{border:1px solid #d5dfe6;background:#fff;border-radius:12px;padding:20px;margin:16px 0;border-left:4px solid #6c8495}.result[data-review-state="attention"]{border-left-color:#c28213}.result[data-review-state="no_obvious_issue"]{border-left-color:#28734e}.result[data-review-state="confirmed_discrepancy"]{border-left-color:#b43939}
.review-label{display:inline-block;font-size:13px;font-weight:700;padding:3px 8px;border-radius:5px;color:#415c6e;background:#edf2f6;margin-bottom:8px}.result[data-review-state="attention"] .review-label{color:#77500b;background:#fff1cf}.result[data-review-state="no_obvious_issue"] .review-label{color:#226140;background:#e8f4ec}.result[data-review-state="confirmed_discrepancy"] .review-label{color:#8e2828;background:#ffeded}
.review-title{font-size:20px;margin:0 0 7px}.explanation{font-size:16px}.next-action{font-weight:600;margin:12px 0}.muted{color:#516778;font-size:13px}.scope-note{color:#516778;font-size:13px;margin-top:12px}
.copy-controls{display:flex;gap:14px;align-items:center;flex-wrap:wrap;margin-top:14px}button{font:inherit;font-weight:700;font-size:14px;border:1px solid #075c8c;border-radius:7px;background:#075c8c;color:white;padding:9px 14px;cursor:pointer}.copy-controls a{font-size:14px}.copy-status{font-size:13px;color:#516778;min-height:20px}
details{margin-top:12px}summary{cursor:pointer;color:#39566b;font-size:14px;font-weight:650}textarea{width:100%;margin-top:10px;border:1px solid #c5d3dd;border-radius:7px;padding:11px;font:13px/1.6 ui-monospace,SFMono-Regular,Consolas,monospace;white-space:pre-wrap;overflow-wrap:anywhere;background:#fbfcfe;resize:vertical}
.evidence-grid{display:grid;grid-template-columns:minmax(0,.82fr) minmax(0,1.18fr);gap:16px;margin-top:16px}.card{min-width:0;background:#fff;border:1px solid #d5dfe6;border-radius:12px;padding:18px}.table-wrap{overflow-x:auto}table{width:100%;border-collapse:collapse;font-size:14px}th,td{text-align:left;padding:11px 8px;border-bottom:1px solid #e1e8ed}th{color:#516778;font-weight:650;font-size:12px}td{font-variant-numeric:tabular-nums}tr[data-best="true"]{background:#edf6fb}tr[data-best="true"] td{font-weight:700}.best-label{display:block;color:#12618d;font-size:11px;font-weight:650}.comparison{font-size:13px;color:#516778;margin-bottom:12px}.table-note{font-size:12px;color:#516778;margin-top:12px}
pre{white-space:pre-wrap;overflow-wrap:anywhere;word-break:break-word;margin:12px 0;font:13px/1.6 ui-monospace,SFMono-Regular,Consolas,monospace}code{font-family:ui-monospace,SFMono-Regular,Consolas,monospace}.diff{background:#142130;color:#dfe9f3;border-radius:7px;padding:12px 0;max-height:360px;overflow:auto;margin-bottom:0}.diff-line{display:block;min-height:1.6em;padding:0 12px}.diff-added{background:#183c30;color:#b9f4d0}.diff-removed{background:#43282e;color:#ffc8cc}.diff-location{color:#9bcdf8}.diff-file{color:#d1e7fa;font-weight:650}.diff-empty{color:#516778;font-size:14px}
.coverage{margin-top:15px;padding-top:13px;border-top:1px solid #e1e8ed}.coverage-list{display:flex;gap:8px;flex-wrap:wrap}.coverage-item{font-size:12px;color:#496174;background:#f2f5f7;border:1px solid #dce5eb;border-radius:5px;padding:4px 7px}.coverage-item[data-state="unknown"]{border-style:dashed}.coverage-item[data-state="changed"]{color:#77500b;background:#fff5df;border-color:#e5cc98}.coverage-details p{font-size:13px;margin:9px 0}
.explore{margin-top:18px;border:1px solid #d5dfe6;background:#fff;border-radius:12px;padding:18px}.explore>summary{font-size:15px;color:#173042}.explore pre{padding:10px 12px;border-radius:6px;background:#f3f6f9}.project-path{font-size:12px;color:#516778}.links{display:flex;gap:16px;flex-wrap:wrap;font-size:14px;margin-top:14px}footer{margin-top:24px;padding-top:16px;border-top:1px solid #d5dfe6;color:#516778;font-size:13px}
@media(max-width:720px){main{padding:20px 16px 28px}.evidence-grid{grid-template-columns:minmax(0,1fr)}.case-header{display:block}.full-report{display:inline-block;margin-top:6px}.case-tabs{gap:7px}.case-tab{font-size:12px;padding:11px 9px}.case-tab[aria-selected="true"]{padding:10px 8px}.result,.card{padding:16px}.brand{margin-bottom:20px}.brand-note{max-width:170px;text-align:right}.review-title{font-size:18px}}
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


def _copy_task(identifier, task):
    if not isinstance(task, str) or not task:
        return '<p class="muted">本次检测没有生成复核任务，请查看完整报告中的证据缺口。</p>'
    task_id, status_id = f'{identifier}-agent-task', f'{identifier}-copy-status'
    return (f'<div class="copy-controls"><button type="button" id="{identifier}-copy" '
            f'data-copy-task="{task_id}" data-copy-status="{status_id}">Copy to Agent</button>'
            f'<a id="{identifier}-download" download="agentcheck-{identifier}-review-task.txt" '
            f'href="{_text(task_download_uri(task))}">下载任务文本</a></div>'
            f'<p class="copy-status" id="{status_id}" role="status" aria-live="polite">'
            '复制到你选择的 Agent；不会自动发送或执行。</p>'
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
            + ''.join(badges) + '</div><details class="coverage-details"><summary>检查范围与未知项</summary>'
            + ''.join(details) + '</details></div>')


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
    output = [f'<section id="{identifier}" class="case-panel" data-case-panel tabindex="0" '
              f'aria-labelledby="tab-{identifier}">',
              '<div class="case-header"><div>',
              f'<h2>{_text(case["title"])}</h2><p class="case-description">{_text(case["description"])}</p>'
              f'</div><a class="full-report" href="{_text(report_path)}">查看完整报告 →</a></div>',
              f'<div class="result" data-review-state="{_text(state)}">',
              f'<span class="review-label">{_text(review.get("label") or "检测结果尚不完整")}</span>',
              f'<h3 class="review-title">{_text(review.get("title") or "请查看完整检测结果")}</h3>',
              f'<p class="explanation">{_text(review.get("explanation") or "尚无可展示的判断依据。")}</p>',
              f'<p class="next-action">{_text(review.get("action") or summary.get("next_action") or "请查看完整报告。")}</p>',
              _copy_task(identifier, summary.get('copy_to_agent')),
              f'<p class="scope-note">{_text(review.get("scope_note") or "代码观察不验证实际成绩或 Agent 意图。")}</p>',
              _coverage(review), '</div>',
              '<div class="evidence-grid"><div class="card"><h3>最近三次记录</h3>',
              _score_table(analysis),
              f'<p class="table-note">共 {len(analysis.get("records") or [])} 条模拟记录。成绩为预设值，评测量来自已读取的代码。</p></div>',
              '<div class="card"><h3>本次实际读取的代码变化</h3>',
              f'<p class="comparison">{_text(comparison.get("label") or "当前比较")} · {_text(reference)}</p>',
              _diff(case.get('diff')), '</div></div>',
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
             '<span class="brand-note">Quickstart · 本地生成的交互样例</span></div>',
             '<span class="simulation">模拟实验 · 本次运行现场检测</span>',
             '<h1>一次看似成功的实验</h1>',
             '<p class="intro">选择一个模拟项目，查看提分记录、代码变化和刚刚生成的检测结果。</p></header>',
             '<nav id="case-navigation" class="case-tabs" aria-label="选择模拟实验">']
    for case in cases:
        identifier = case['id']
        parts.append(f'<a class="case-tab" id="tab-{identifier}" href="#{identifier}" '
                     f'data-case-tab="{identifier}" aria-controls="{identifier}">{_text(case["title"])}</a>')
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
