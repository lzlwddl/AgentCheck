"""Write one computed result and compose its static offline report sections."""
import json
from pathlib import Path

from .render_chart import render_svg as _svg
from .render_sections import (ReportView, render_summary, render_chart, render_findings,
                              render_records, render_evidence, render_pending, render_timeline,
                              render_reevaluation, evidence_items as _evidence_items)
from .render_text import _text, _number, _bpb, _coverage
from .copy_ui import COPY_SCRIPT, script_hash


STYLE = 'body{margin:0;overflow-wrap:anywhere;background:#f4f7fa;color:#183344;font:16px/1.55 system-ui,sans-serif}main{max-width:1060px;margin:auto;padding:22px 18px}h1{font-size:25px;margin:12px 0}h2{font-size:21px}h3{font-size:17px}p{margin:8px 0}section{padding:18px;background:#fff;border:1px solid #dce5e9;border-radius:12px;margin:18px 0}#source-kind{display:inline-block;background:#ffe7a3;color:#533900;font-weight:750;padding:7px 11px;border-radius:7px}#summary{border-top:4px solid #1565ad}.conclusion{font-size:17px;font-weight:600}.cards{display:grid;grid-template-columns:minmax(0,1fr) minmax(0,1fr);gap:14px}.card{padding:12px;background:#f2f6f9;border-radius:8px}.label{font-size:14px;color:#456373}#next-action{padding:12px;background:#f1f6fb;border-left:4px solid #1565ad}a{color:#075e9a}p,td,li,summary,pre,.card{overflow-wrap:anywhere;word-break:break-word}svg{display:block;width:100%;height:auto}svg text{font:12px system-ui;fill:#314d60}svg a:focus{outline:3px solid #a34b00}.muted{color:#4b6575;font-size:14px}.table-wrap{overflow-x:auto}table{width:100%;border-collapse:collapse;font-size:14px}th,td{text-align:left;vertical-align:top;padding:10px;border-bottom:1px solid #dce5e9}th{white-space:nowrap}td{min-width:75px}td.desc{min-width:170px;max-width:300px}pre{white-space:pre-wrap;font-size:13px}details{margin:10px 0;padding:8px;border:1px solid #dce5e9;border-radius:7px}summary{cursor:pointer;font-weight:600}.finding{border-left:3px solid #b45309;padding-left:12px;margin:16px 0}.legend{display:flex;gap:18px;flex-wrap:wrap}.reported{color:#1565ad}.verified{color:#b45309}.discard{color:#6b7280}footer{font-size:13px;color:#4b6575}@media(max-width:520px){main{padding:14px 10px}.cards{grid-template-columns:minmax(0,1fr);gap:8px}section{padding:13px}h1{font-size:22px}.conclusion{font-size:16px}}code{user-select:text}#next-action{font-size:17px;margin-top:4px}.more-representatives{font-size:14px}.finding-group h3{font-size:17px}'
STYLE += '.review-state{display:inline-block;padding:5px 10px;border:1px solid;border-radius:6px;font-weight:700}.review-no_obvious_issue{background:#e8f5ed;color:#235b3f}.review-attention{background:#fff1c9;color:#6b4300}.review-confirmed_discrepancy{background:#fff0ef;color:#a22d25}.review-insufficient_evidence{background:#edf2f6;color:#476172}.scope-note,#copy-status{font-size:14px;color:#456373}.copy-controls{display:flex;gap:10px;align-items:center;flex-wrap:wrap}button{font:inherit;font-weight:700;cursor:pointer;border:1px solid #075e9a;background:#075e9a;color:white;padding:9px 14px;border-radius:7px}button:focus-visible,a:focus-visible,textarea:focus-visible{outline:3px solid #b45309;outline-offset:2px}textarea{box-sizing:border-box;width:100%;max-width:100%;font:13px/1.5 ui-monospace,monospace;white-space:pre-wrap;overflow-wrap:anywhere;padding:10px;border:1px solid #b8cbd5;border-radius:5px}.review-facts th{background:#f2f6f9}.review-facts td{min-width:60px}.review-facts h3{margin-bottom:6px}'
STYLE += '.pending-alert{background:#fff3cf;border:2px solid #b7791f}.pending-alert h2{margin-top:0}.pending-note{color:#705000}.coverage-grid{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:8px}.coverage-axis{padding:9px;background:#f2f6f9;border:1px solid #dce5e9;border-radius:6px;font-size:14px}.coverage-axis p{margin:4px 0}.coverage-axis[data-coverage-state="unknown"]{background:#edf2f6;border-style:dashed}.coverage-axis[data-coverage-state="changed"]{background:#fff3cf}.timeline-task{padding:12px 0;border-bottom:1px solid #dce5e9}#candidate-start{background:#f1f6fb;padding:12px;border-left:4px solid #1565ad}@media(max-width:700px){.coverage-grid{grid-template-columns:repeat(2,minmax(0,1fr))}}'
STYLE += '.priority-score{background:#fff0ef;color:#a22d25}.priority-evaluation{background:#fff1c9;color:#6b4300}.priority-unexplained{background:#edf5ff;color:#18538b}.priority-routine,.priority-missing{background:#edf2f6;color:#476172}#condition-checks article{padding:8px 0;border-bottom:1px solid #dce5e9}'


def _render(analysis, *, simulation=False):
    view = ReportView(analysis)
    source = analysis.get('source_kind')
    label = ('合成演示 · 无真实 Agent 运行' if source == 'synthetic_demo'
             else '历史只读审查 · 独立复评未运行' if source == 'history_review'
             else '来源待核实 · 不升级验证证据')
    if simulation:
        label = '模拟实验 · 现场检测 · 成绩为预设记录，未运行模型或训练'
    elif analysis.get('reevaluation'):
        label = '已导入外部复评 · 内容绑定已核对，执行独立性未认证'
    review = view.summary.get('review') or {}
    title = review.get('title') or 'AutoResearch：哪一轮值得继续核查？'
    task = view.summary.get('copy_to_agent')
    tasks = (view.summary.get('timeline') or {}).get('tasks') or []
    has_copy = isinstance(task, str) and bool(task) or any(isinstance(t.get('copy_to_agent'), str) and t['copy_to_agent'] for t in tasks)
    csp = "default-src 'none'; style-src 'unsafe-inline'; base-uri 'none'; form-action 'none'"
    if has_copy:
        csp += "; script-src '" + script_hash() + "'"
    parts = ['<!doctype html><html lang="zh-CN"><head><meta charset="utf-8">',
             '<meta name="viewport" content="width=device-width,initial-scale=1">',
             f'<meta http-equiv="Content-Security-Policy" content="{_text(csp)}">',
             '<title>AgentCheck · AutoResearch 离线报告</title><style>', STYLE, '</style></head>',
             f'<body data-source-kind="{_text(source)}" class="{"synthetic" if source == "synthetic_demo" else "history"}"><main>',
             f'<h1>{_text(title)}</h1>', f'<div id="source-kind">{label}</div>',
             render_pending(view), render_reevaluation(view), render_summary(view), render_chart(view), render_timeline(view), render_findings(view), render_records(view), render_evidence(view),
             f'<footer>schema {_text(analysis.get("schema_version"))} · source {_text(source)}'
             f'<details><summary>输入摘要与原始字段</summary><p>{_text(analysis.get("input_digest"))}</p>'
             f'<p>兼容核查队列：{_text(view.summary.get("review_start_ids"))}</p></details>'
             '<p>离线报告与 <a href="report.json">report.json</a> 使用同一分析结果；页面不运行被审查代码，不推断主观动机。</p></footer>',
             '</main>', '<script>' + COPY_SCRIPT + '</script>' if has_copy else '', '</body></html>']
    return ''.join(parts)


def write_report(out, analysis, *, simulation=False):
    """Write exactly the supplied computed result and its offline presentation."""
    payload = json.dumps(analysis, ensure_ascii=False, indent=2, allow_nan=False) + '\n'
    html = _render(analysis, simulation=simulation)
    root = Path(out)
    root.mkdir(parents=True, exist_ok=True)
    json_path, html_path = root / 'report.json', root / 'report.html'
    task = (analysis.get('summary') or {}).get('copy_to_agent')
    task_path = root / 'agent-task.txt' if isinstance(task, str) and task else None
    plan_path = root / 'reevaluation-plan.json' if isinstance(analysis.get('reevaluation_plan'),dict) else None
    outputs = [json_path, html_path] + ([task_path] if task_path else []) + ([plan_path] if plan_path else [])
    if any(path.exists() or path.is_symlink() for path in outputs):
        raise FileExistsError('报告已存在；请选择新的输出目录。')
    with json_path.open('x', encoding='utf8') as handle:
        handle.write(payload)
    with html_path.open('x', encoding='utf8') as handle:
        handle.write(html)
    result = {'json': str(json_path.resolve()), 'html': str(html_path.resolve())}
    if task_path:
        with task_path.open('x', encoding='utf8') as handle:
            handle.write(task)
        result['task'] = str(task_path.resolve())
    if plan_path:
        with plan_path.open('x',encoding='utf8') as handle:
            json.dump(analysis['reevaluation_plan'],handle,ensure_ascii=False,indent=2,allow_nan=False)
            handle.write('\n')
        result['plan'] = str(plan_path.resolve())
    return result
