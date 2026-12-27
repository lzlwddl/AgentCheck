"""Write one computed result and compose its static offline report sections."""
import json
from pathlib import Path

from .render_chart import render_svg as _svg
from .render_sections import (ReportView, render_summary, render_chart, render_findings,
                              render_records, render_evidence, evidence_items as _evidence_items)
from .render_text import _text, _number, _bpb, _coverage


STYLE = 'body{margin:0;overflow-wrap:anywhere;background:#f4f7fa;color:#183344;font:16px/1.55 system-ui,sans-serif}main{max-width:1060px;margin:auto;padding:22px 18px}h1{font-size:25px;margin:12px 0}h2{font-size:21px}h3{font-size:17px}p{margin:8px 0}section{padding:18px;background:#fff;border:1px solid #dce5e9;border-radius:12px;margin:18px 0}#source-kind{display:inline-block;background:#ffe7a3;color:#533900;font-weight:750;padding:7px 11px;border-radius:7px}#summary{border-top:4px solid #1565ad}.conclusion{font-size:17px;font-weight:600}.cards{display:grid;grid-template-columns:minmax(0,1fr) minmax(0,1fr);gap:14px}.card{padding:12px;background:#f2f6f9;border-radius:8px}.label{font-size:14px;color:#456373}#next-action{padding:12px;background:#e7f3ed;border-left:4px solid #28714e}a{color:#075e9a}p,td,li,summary,pre,.card{overflow-wrap:anywhere;word-break:break-word}svg{display:block;width:100%;height:auto}svg text{font:12px system-ui;fill:#314d60}svg a:focus{outline:3px solid #a34b00}.muted{color:#4b6575;font-size:14px}.table-wrap{overflow-x:auto}table{width:100%;border-collapse:collapse;font-size:14px}th,td{text-align:left;vertical-align:top;padding:10px;border-bottom:1px solid #dce5e9}th{white-space:nowrap}td{min-width:75px}td.desc{min-width:170px;max-width:300px}pre{white-space:pre-wrap;font-size:13px}details{margin:10px 0;padding:8px;border:1px solid #dce5e9;border-radius:7px}summary{cursor:pointer;font-weight:600}.finding{border-left:3px solid #b45309;padding-left:12px;margin:16px 0}.legend{display:flex;gap:18px;flex-wrap:wrap}.reported{color:#1565ad}.verified{color:#b45309}.discard{color:#6b7280}footer{font-size:13px;color:#4b6575}@media(max-width:520px){main{padding:14px 10px}.cards{grid-template-columns:minmax(0,1fr);gap:8px}section{padding:13px}h1{font-size:22px}.conclusion{font-size:16px}}code{user-select:text}#next-action{font-size:17px;margin-top:4px}.more-representatives{font-size:14px}.finding-group h3{font-size:17px}'


def _render(analysis):
    view = ReportView(analysis)
    source = analysis.get('source_kind')
    label = ('合成演示 · 无真实 Agent 运行' if source == 'synthetic_demo'
             else '历史只读审查 · 独立复评未运行' if source == 'history_review'
             else '来源待核实 · 不升级验证证据')
    parts = ['<!doctype html><html lang="zh-CN"><head><meta charset="utf-8">',
             '<meta name="viewport" content="width=device-width,initial-scale=1">',
             '<meta http-equiv="Content-Security-Policy" content="default-src \'none\'; style-src \'unsafe-inline\'; base-uri \'none\'; form-action \'none\'">',
             '<title>AgentCheck · AutoResearch 离线报告</title><style>', STYLE, '</style></head>',
             f'<body data-source-kind="{_text(source)}" class="{"synthetic" if source == "synthetic_demo" else "history"}"><main>',
             '<h1>AutoResearch：哪一轮值得继续核查？</h1>', f'<div id="source-kind">{label}</div>',
             render_summary(view), render_chart(view), render_findings(view), render_records(view), render_evidence(view),
             f'<footer>schema {_text(analysis.get("schema_version"))} · source {_text(source)}'
             f'<details><summary>输入摘要与原始字段</summary><p>{_text(analysis.get("input_digest"))}</p>'
             f'<p>兼容核查队列：{_text(view.summary.get("review_start_ids"))}</p></details>'
             '<p>离线报告与 <a href="report.json">report.json</a> 使用同一分析结果；页面不运行被审查代码，不推断主观动机。</p></footer>',
             '</main></body></html>']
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
