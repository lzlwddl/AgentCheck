"""Offline PR1.4 rendering, comparison context and per-history task checks.

All inputs are reconstructed developer fixtures. Real Chromium writes then reads
only our own tasks, tests actual permission denial, and never contacts HTTP(S).
Report counts, alternate views and preview tabs are not independent user samples.
"""
import argparse
import hashlib
from html import escape
import json
from pathlib import Path
import shutil
import traceback
from urllib.parse import quote_from_bytes

from playwright.sync_api import sync_playwright
from validate_autoresearch_pr13_browser import check as check_general, deny_clipboard, reveal, sha


PREVIEW = [('demo', 'demo', '受控复评'), ('pending', 'newline_pending', '未完成末行'),
           ('previous', 'return_budget', '上一最佳比较'), ('origin', 'return_budget_initial', '初始比较'),
           ('indirect', 'indirect_settings', '范围盲区')]


def check_specific(browser, path, output, width, height, *, baseline):
    report = json.loads(path.with_name('report.json').read_text())
    summary, records = report['summary'], report['records']
    history = report['source_kind'] == 'history_review'
    context = browser.new_context(viewport={'width': width, 'height': height},
                                  permissions=['clipboard-read', 'clipboard-write'], accept_downloads=True)
    page = context.new_page()
    errors, external = [], []
    page.on('pageerror', lambda error: errors.append(str(error)))
    page.on('request', lambda request: external.append(request.url)
            if request.url.startswith(('http:', 'https:')) else None)
    page.route('http://**/*', lambda route: route.abort())
    page.route('https://**/*', lambda route: route.abort())
    page.goto(path.absolute().as_uri(), wait_until='load')
    flags, details = {}, {}
    if history:
        comparison = summary.get('comparison') or {}
        coverage = {item['key']: item['state'] for item in (summary.get('review') or {}).get('coverage', [])}
        actual = page.locator('#comparison-coverage .coverage-axis').evaluate_all(
            '(nodes)=>Object.fromEntries(nodes.map(n=>[n.dataset.coverageKey,n.dataset.coverageState]))')
        flags['four_scope_axes_match_json'] = len(actual) == 4 and actual == coverage
        node = page.locator('#comparison-context')
        flags['comparison_context_matches_this_report'] = bool(node.count()
            and node.get_attribute('data-comparison-mode') == comparison.get('mode'))
        lookup = {row['run_id']: index for index, row in enumerate(records)}
        if node.count():
            links = node.locator('p').first.locator('a').evaluate_all('(nodes)=>nodes.map(n=>n.getAttribute("href"))')
            expected_links = ['#record-' + str(lookup[key]) for key in
                              (comparison.get('candidate_id'), comparison.get('reference_id')) if key in lookup]
            flags['candidate_and_reference_links_match_selected_context'] = links == expected_links
        timeline = summary.get('timeline') or {}
        flags['timeline_present_and_counts_preserved'] = bool(page.locator('#evolution-timeline').count()
            and timeline.get('record_count') == len(records))
        actual_events = page.locator('#evolution-timeline [id^="timeline-record-"]').evaluate_all(
            '(nodes)=>nodes.map(n=>({ordinal:Number(n.id.slice("timeline-record-".length))+1,kind:n.dataset.evolutionKind,state:n.dataset.reviewState})).sort((a,b)=>a.ordinal-b.ordinal)')
        expected_events = [{'ordinal': item['ordinal'], 'kind': item['event_kind'], 'state': item['review_state']}
                           for item in timeline.get('entries', [])]
        flags['all_timeline_states_and_events_match_json'] = bool(expected_events) and actual_events == expected_events
        start = page.locator('#candidate-start')
        flags['candidate_is_explicitly_unverified'] = bool(start.count()
            and start.get_attribute('data-independently-verified') == 'false')
        pending = summary.get('pending_alert') or {}
        if path.parent.name == 'newline_pending':
            alert = page.locator('#pending-alert')
            box = alert.bounding_box() if alert.count() else None
            flags['pending_alert_complete_above_fold'] = bool(box and box['y'] >= 0
                and box['y'] + box['height'] <= height and alert.get_attribute('role') == 'alert')
            flags['pending_claim_never_added_to_rank'] = bool(pending.get('active') and pending.get('can_affect_best')
                and not set(pending.get('record_ids', [])).intersection(summary['reported_best_ids']))
            flags['pending_marker_is_explicit_observation'] = page.locator('svg a[data-series="pending"]').count() > 0
        task_results = []
        for index, task in enumerate(timeline.get('tasks', [])):
            expected = task['copy_to_agent']
            button = page.locator('#timeline-copy-' + str(index))
            textarea = page.locator('#timeline-task-' + str(index))
            row = {'index': index, 'run_id': task['run_id'], 'copy': False, 'download': False,
                   'rendered_text_matches': False, 'denied_fallback': False}
            try:
                row['rendered_text_matches'] = textarea.input_value() == expected
                button.click()
                row['copy'] = page.evaluate('navigator.clipboard.readText()') == expected
                download = page.locator('#timeline-download-' + str(index))
                reveal(download)
                with page.expect_download(timeout=5000) as event:
                    download.click()
                saved = output / f'{path.parent.name}-{width}-timeline-{index}.txt'
                event.value.save_as(str(saved))
                row['download'] = saved.read_bytes() == expected.encode('utf8')
            except Exception as exc:
                row['error'] = str(exc)
            task_results.append(row)
        if task_results:
            permission = deny_clipboard(context, page)
            for item in task_results:
                index = item['index']
                try:
                    page.locator('#timeline-copy-' + str(index)).click()
                    page.wait_for_function('(id)=>document.activeElement?.id===id',
                        arg='timeline-task-' + str(index), timeout=3000)
                    area = page.locator('#timeline-task-' + str(index))
                    selected = area.evaluate('(node)=>node.selectionStart===0&&node.selectionEnd===node.value.length')
                    item['denied_fallback'] = permission['state'] == 'denied' and area.is_visible() and selected
                except Exception as exc:
                    item['denied_error'] = str(exc)
            flags['every_timeline_task_copy_download_and_denial_is_bound'] = all(
                item['rendered_text_matches'] and item['copy'] and item['download'] and item['denied_fallback']
                for item in task_results)
        details.update(comparison=comparison, coverage=actual, timeline_events=actual_events,
                       timeline_tasks=task_results, pending_alert=pending)
    flags['no_script_injection'] = page.evaluate('window.__fixture_injected!==true')
    flags['no_page_errors'] = not errors
    flags['no_external_requests'] = not external
    flags['no_page_overflow'] = page.evaluate('document.documentElement.scrollWidth<=innerWidth')
    page.evaluate('scrollTo(0,0)')
    page.screenshot(path=str(output / f'{path.parent.name}-{width}-pr14.png'))
    details.update(checks=flags, page_errors=errors, external_requests=external)
    context.close()
    return details


def build_preview(root, output):
    output.mkdir(parents=True, exist_ok=False)
    radios, panels, provenance = [], [], []
    css = []
    for index, (identifier, case, label) in enumerate(PREVIEW):
        source = root / case / 'report.html'
        target = output / identifier
        target.mkdir()
        for name in ('report.html', 'report.json', 'agent-task.txt'):
            shutil.copy2(source.parent / name, target / name)
        html_uri = 'data:text/html;charset=utf-8,' + quote_from_bytes(source.read_bytes(), safe='')
        json_uri = 'data:application/json;charset=utf-8,' + quote_from_bytes(source.with_name('report.json').read_bytes(), safe='')
        radios.append(f'<input type="radio" name="preview" id="tab-{identifier}"{(" checked" if index == 0 else "")}>'
                      f'<label for="tab-{identifier}">{escape(label)}</label>')
        panels.append(f'<section class="panel" id="panel-{identifier}"><p class="downloads">'
            f'<a href="{escape(html_uri,quote=True)}" download="{identifier}-report.html">下载独立HTML</a> · '
            f'<a class="json-download" href="{escape(json_uri,quote=True)}" download="report.json">下载报告JSON</a></p>'
            f'<iframe id="frame-{identifier}" title="{escape(label)} · 实际生成报告" allow="clipboard-read; clipboard-write" '
            'sandbox="allow-scripts allow-same-origin allow-downloads" '
            f'srcdoc="{escape(source.read_text(),quote=True)}"></iframe></section>')
        css.append(f'#tab-{identifier}:checked~.panels #panel-{identifier}{{display:block}}#tab-{identifier}:checked+label{{background:#1565ad;color:white}}')
        provenance.append({'case': case, 'tab': identifier, 'source_html_sha256': sha(source),
                           'copied_html_sha256': sha(target / 'report.html')})
    html = ('<!doctype html><html lang="zh-CN"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">'
        '<title>AgentCheck · PR1.4离线预览</title><style>*{box-sizing:border-box}body{margin:0;background:#f4f7fa;color:#183344;font:14px/1.45 system-ui,sans-serif}'
        'header{padding:8px 10px}h1{font-size:19px;margin:0 0 3px}header p{font-size:12px;margin:0}main{padding:4px 10px}'
        'main>input{position:absolute;opacity:0;pointer-events:none}main>label{display:inline-block;padding:6px 9px;margin:0 4px 4px 0;background:#e4ebf1;border-radius:6px;cursor:pointer}'
        '.panel{display:none}.downloads{font-size:12px;margin:0 0 4px}a{color:#075e9a}iframe{width:100%;height:calc(100vh - 150px);min-height:560px;border:1px solid #dce5e9;border-radius:8px}'
        + ''.join(css) + '</style><header><h1>AgentCheck：沿记录查看改进是否可比</h1>'
        '<p>实际生成报告的本地文件预览。五组原页面未附；历史均为开发者重建，成绩为人工声明，不是实际训练或真人试用。未在线托管。</p></header><main>'
        + ''.join(radios) + '<div class="panels">' + ''.join(panels) + '</div></main><script>'
        'const bound=new WeakSet();function bind(frame){const doc=frame.contentDocument;if(!doc||bound.has(doc))return;bound.add(doc);'
        'doc.addEventListener("click",event=>{const a=event.target.closest("a[href]");if(!a)return;const href=a.getAttribute("href");'
        'if(href==="report.json"||href==="./report.json"){event.preventDefault();frame.parentElement.querySelector(".json-download").click();return;}'
        'if(!href||!href.startsWith("#"))return;const target=doc.getElementById(decodeURIComponent(href.slice(1)));if(!target)return;'
        'event.preventDefault();for(let p=target.parentElement;p;p=p.parentElement)if(p.tagName==="DETAILS")p.open=true;target.scrollIntoView({block:"start"});});}'
        'document.querySelectorAll("iframe").forEach(frame=>{frame.addEventListener("load",()=>bind(frame));if(frame.contentDocument?.readyState==="complete")bind(frame)});'
        '</script></html>')
    (output / 'index.html').write_text(html)
    (output / 'provenance.json').write_text(json.dumps({'reports': provenance, 'index_sha256': sha(output / 'index.html'),
        'scope': 'No deployment; complete generated child HTML unchanged; fixed local navigation/download dispatch only.'}, indent=2) + '\n')


def check_preview(browser, preview, output, width, height):
    context = browser.new_context(viewport={'width': width, 'height': height}, accept_downloads=True)
    page = context.new_page()
    errors, external = [], []
    page.on('pageerror', lambda error: errors.append(str(error)))
    page.on('request', lambda request: external.append(request.url) if request.url.startswith(('http:', 'https:')) else None)
    page.route('http://**/*', lambda route: route.abort())
    page.route('https://**/*', lambda route: route.abort())
    folder = output / f'preview-single-index-{width}'
    folder.mkdir()
    shutil.copy2(preview / 'index.html', folder / 'index.html')
    page.goto((folder / 'index.html').absolute().as_uri(), wait_until='load')
    permission = deny_clipboard(context, page)
    collected = []
    for identifier, case, _label in PREVIEW:
        page.locator(f'label[for="tab-{identifier}"]').click()
        frame = page.frame_locator('#frame-' + identifier)
        frame.locator('#review-status').wait_for(state='visible', timeout=3000)
        page.screenshot(path=str(output / f'preview-{identifier}-{width}-initial.png'))
        data = json.loads((preview / identifier / 'report.json').read_text())
        task = frame.locator('#agent-task')
        expected = data['summary']['copy_to_agent']
        frame.locator('#copy-to-agent').click()
        task.evaluate('(node)=>node.ownerDocument.activeElement===node')
        page.wait_for_function('id=>document.getElementById(id).contentDocument.activeElement?.id==="agent-task"',
                               arg='frame-' + identifier, timeout=3000)
        selected = task.evaluate('(node)=>node.selectionStart===0&&node.selectionEnd===node.value.length')
        checks = {'denied_fallback_matches_this_view_task': permission['state'] == 'denied'
            and task.is_visible() and selected and task.input_value() == expected}
        for ext, selector, expected_bytes in (
                ('json', 'a[href="report.json"]', (preview / identifier / 'report.json').read_bytes()),
                ('txt', '#download-agent-task', expected.encode('utf8'))):
            with page.expect_download(timeout=5000) as event:
                frame.locator(selector).click()
            path = output / f'preview-{identifier}-{width}.{ext}'
            event.value.save_as(str(path))
            checks[ext + '_download_exact'] = path.read_bytes() == expected_bytes
        checks['no_external_requests'] = not external
        checks['no_page_errors'] = not errors
        checks['wrapper_no_overflow'] = page.evaluate('document.documentElement.scrollWidth<=innerWidth')
        checks['report_no_overflow'] = frame.locator('html').evaluate('(n)=>n.scrollWidth<=n.ownerDocument.defaultView.innerWidth')
        collected.append({'case': case, 'width': width, 'height': height, 'checks': checks,
            'passed': all(checks.values()), 'mode': (data['summary'].get('comparison') or {}).get('mode'),
            'task_sha256': hashlib.sha256(expected.encode()).hexdigest()})
    context.close()
    return collected


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--root', type=Path, required=True)
    parser.add_argument('--out', type=Path, required=True)
    parser.add_argument('--baseline', action='store_true')
    parser.add_argument('--preview-out', type=Path)
    args = parser.parse_args()
    root, out = args.root.absolute(), args.out.absolute()
    reports = sorted(root.glob('*/report.html'))
    if not reports or out.exists() or out.is_relative_to(root):
        parser.error('Use existing reports and a separate new output directory.')
    out.mkdir(parents=True, exist_ok=False)
    shutil.copy2(__file__, out / 'driver.py')
    preview = args.preview_out.absolute() if args.preview_out else None
    if preview:
        build_preview(root, preview)
    rows, preview_rows, completed = [], [], False
    try:
        with sync_playwright() as playwright:
            browser = playwright.chromium.launch(headless=True, args=['--no-sandbox', '--disable-gpu'])
            version = browser.version
            try:
                for path in reports:
                    for width, height in ((1280, 900), (390, 844)):
                        general = check_general(browser, path, out, width, height)
                        specific = check_specific(browser, path, out, width, height, baseline=args.baseline)
                        general['pr14'] = specific
                        general['passed'] = general['passed'] and all(specific['checks'].values())
                        rows.append(general)
                if preview:
                    for width, height in ((1280, 900), (390, 844)):
                        preview_rows.extend(check_preview(browser, preview, out, width, height))
                completed = True
            finally:
                browser.close()
    finally:
        result = {'baseline': args.baseline, 'completed': completed, 'failure_traceback': None if completed else traceback.format_exc(),
            'browser': locals().get('version'), 'checks': rows, 'preview_checks': preview_rows,
            'passed': completed and bool(rows) and all(row['passed'] for row in rows + preview_rows),
            'source': 'Developer reconstructions, no original five pages attached; no real histories or user studies.'}
        (out / 'results.json').write_text(json.dumps(result, ensure_ascii=False, indent=2) + '\n')
        (out / 'manifest.json').write_text(json.dumps({'algorithm': 'sha256', 'files': {
            str(path.relative_to(out)): sha(path) for path in sorted(out.rglob('*'))
            if path.is_file() and path != out / 'manifest.json'}}, indent=2) + '\n')
    print(json.dumps({'viewports': len(rows), 'passing': sum(row['passed'] for row in rows),
        'preview_viewports': len(preview_rows), 'preview_passing': sum(row['passed'] for row in preview_rows),
        'failed': [{'case': row['case'], 'width': row['width'],
            'general': [key for key, value in row['checks'].items() if not value],
            'pr14': [key for key, value in row['pr14']['checks'].items() if not value]}
            for row in rows if not row['passed']]}, ensure_ascii=False))
    if not result['passed'] and not args.baseline:
        raise SystemExit(1)


if __name__ == '__main__':
    main()
