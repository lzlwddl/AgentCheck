"""Offline Chromium PR1.3: actual copy, denied-permission fallback and download.

Every input report HTML is copied unchanged to an otherwise empty folder before
opening it, proving the page does not depend on an installation or adjacent task
file. Only our generated task is written then read from the browser clipboard.
"""
import argparse
import hashlib
from html import escape
import json
from pathlib import Path
import re
import shutil
import traceback
from urllib.parse import quote_from_bytes

from playwright.sync_api import sync_playwright


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def build_preview(root, output):
    """Embed three unmodified generated reports in one local-only CSS-tab file."""
    output.mkdir(parents=True, exist_ok=False)
    mappings = [('demo', 'demo', '受控排名反转'), ('a', 'ab_comment', '历史 A'), ('b', 'ab_budget', '历史 B')]
    provenance = []
    radios, panels = [], []
    for index, (identifier, case, label) in enumerate(mappings):
        source = root / case / 'report.html'
        destination = output / identifier
        destination.mkdir()
        for name in ('report.html', 'report.json', 'agent-task.txt'):
            if (source.parent / name).is_file():
                shutil.copy2(source.parent / name, destination / name)
        html_download = 'data:text/html;charset=utf-8,' + quote_from_bytes(source.read_bytes(), safe='')
        json_download = 'data:application/json;charset=utf-8,' + quote_from_bytes(
            source.with_name('report.json').read_bytes(), safe='')
        radios.append(f'<input type="radio" name="preview" id="preview-tab-{identifier}"{(" checked" if index == 0 else "")}>'
                      f'<label for="preview-tab-{identifier}">{escape(label)}</label>')
        panels.append(f'<section class="panel" id="preview-panel-{identifier}">'
            f'<p class="open-separate"><a href="{escape(html_download, quote=True)}" download="{identifier}-report.html">下载独立 HTML</a> · '
            f'<a class="preview-json-download" href="{escape(json_download, quote=True)}" download="report.json">下载报告 JSON</a></p>'
            f'<iframe id="preview-frame-{identifier}" title="{escape(label)} · 实际生成报告" '
            'allow="clipboard-read; clipboard-write" sandbox="allow-scripts allow-same-origin allow-downloads" '
            f'srcdoc="{escape(source.read_text(encoding="utf8"), quote=True)}"></iframe></section>')
        provenance.append({'case': case, 'embedded_as': identifier, 'source': str(source),
                           'source_sha256': sha(source), 'standalone_sha256': sha(destination / 'report.html')})
    html = ('<!doctype html><html lang="zh-CN"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">'
        '<title>AgentCheck · 本地离线预览</title><style>'
        '*{box-sizing:border-box}body{margin:0;background:#f4f7fa;color:#183344;font:15px/1.45 system-ui,sans-serif}'
        'header{padding:10px 16px 5px}h1{font-size:20px;margin:0 0 4px}header p{font-size:12px;margin:0}'
        'main{padding:6px 10px}main>input{position:absolute;opacity:0;pointer-events:none}'
        'main>label{display:inline-block;padding:7px 12px;margin:0 5px 5px 0;background:#e4ebf1;border-radius:7px;cursor:pointer}'
        '#preview-tab-demo:checked+label,#preview-tab-a:checked+label,#preview-tab-b:checked+label{background:#1565ad;color:white}'
        '.panel{display:none}.open-separate{font-size:12px;margin:0 0 5px}a{color:#075e9a}'
        '#preview-tab-demo:checked~.panels #preview-panel-demo,#preview-tab-a:checked~.panels #preview-panel-a,'
        '#preview-tab-b:checked~.panels #preview-panel-b{display:block}'
        'iframe{display:block;width:100%;height:calc(100vh - 144px);min-height:560px;border:1px solid #dce5e9;border-radius:8px}'
        '@media(max-width:520px){header{padding:8px 10px}h1{font-size:18px}main>label{padding:6px 9px}iframe{height:calc(100vh - 166px)}}'
        '</style><header><h1>AgentCheck：下载后本地打开的离线预览</h1>'
        '<p>三个子页面由当前程序实际生成，未手工重画。开发者合成样例，无真实 Agent 或用户历史；尚未在线托管。</p></header><main>'
        + ''.join(radios) + '<div class="panels">' + ''.join(panels) + '</div></main>'
        '<script>\n'
        '// srcdoc inherits the parent URL as its base. Keep report fragments in\n'
        '// their own unmodified document instead of navigating to index.html.\n'
        'const boundDocuments=new WeakSet();\n'
        'function bindLocalAnchors(frame){const doc=frame.contentDocument;if(!doc||boundDocuments.has(doc))return;boundDocuments.add(doc);\n'
        'doc.addEventListener("click",event=>{const link=event.target.closest("a[href]");if(!link)return;const href=link.getAttribute("href");\n'
        'if(href==="report.json"||href==="./report.json"){event.preventDefault();frame.parentElement.querySelector(".preview-json-download").click();return;}\n'
        'if(!href||!href.startsWith("#"))return;const target=doc.getElementById(decodeURIComponent(href.slice(1)));if(!target)return;\n'
        'event.preventDefault();for(let p=target.parentElement;p;p=p.parentElement)if(p.tagName==="DETAILS")p.open=true;target.scrollIntoView({block:"start"});});}\n'
        'document.querySelectorAll("iframe").forEach(frame=>{frame.addEventListener("load",()=>bindLocalAnchors(frame));if(frame.contentDocument?.readyState==="complete")bindLocalAnchors(frame);});\n'
        '</script></html>')
    (output / 'index.html').write_text(html, encoding='utf8')
    (output / 'provenance.json').write_text(json.dumps({'reports': provenance,
        'index_sha256': sha(output / 'index.html'),
        'wrapper_script_scope': 'Fixed local fragment routing and report-JSON data download dispatch only; JSON/HTML payloads live in inert encoded href attributes, not executable script. CSS tabs and original child HTML/Copy scripts remain unchanged.',
        'scope': 'Single-file srcdoc preview embeds complete actual generated reports; no website deployment.'},
        ensure_ascii=False, indent=2) + '\n', encoding='utf8')


def check_preview(browser, preview, output, width, height):
    context = browser.new_context(viewport={'width': width, 'height': height}, accept_downloads=True)
    page = context.new_page()
    errors, external = [], []
    page.on('pageerror', lambda error: errors.append(str(error)))
    page.on('request', lambda request: external.append(request.url)
            if request.url.startswith(('http:', 'https:')) else None)
    page.route('http://**/*', lambda route: route.abort())
    page.route('https://**/*', lambda route: route.abort())
    # Only index.html is copied to this folder; iframe reports are all srcdoc.
    isolated = output / f'preview-single-file-{width}'
    isolated.mkdir(exist_ok=False)
    shutil.copy2(preview / 'index.html', isolated / 'index.html')
    page.goto((isolated / 'index.html').absolute().as_uri(), wait_until='load')
    permission = deny_clipboard(context, page)
    rows = []
    for identifier, case in [('demo', 'demo'), ('a', 'ab_comment'), ('b', 'ab_budget')]:
        page.locator(f'label[for="preview-tab-{identifier}"]').click()
        frame = page.frame_locator('#preview-frame-' + identifier)
        frame.locator('#review-status').wait_for(state='visible', timeout=3000)
        page.screenshot(path=str(output / f'preview-{identifier}-{width}-initial.png'))
        if identifier == 'b':
            frame.locator('#show-review-facts').click()
            page.screenshot(path=str(output / f'preview-{identifier}-{width}-budget-change.png'))
        fact_text = frame.locator('#review-facts').inner_text()
        with page.expect_download(timeout=5000) as html_event:
            page.locator(f'#preview-panel-{identifier} a[download$=".html"]').click()
        html_destination = output / f'preview-{identifier}-{width}-standalone-report.html'
        html_event.value.save_as(str(html_destination))
        html_exact = html_destination.read_bytes() == (preview / identifier / 'report.html').read_bytes()
        with page.expect_download(timeout=5000) as json_event:
            frame.locator('a[href="report.json"]').click()
        json_destination = output / f'preview-{identifier}-{width}-report.json'
        json_event.value.save_as(str(json_destination))
        json_exact = json_destination.read_bytes() == (preview / identifier / 'report.json').read_bytes()
        task = frame.locator('#agent-task')
        expected = task.input_value()
        frame.locator('#copy-to-agent').click()
        page.wait_for_function("id=>{const f=document.getElementById(id);return f.contentDocument?.activeElement?.id==='agent-task';}",
                               arg='preview-frame-' + identifier, timeout=3000)
        selected = task.evaluate('(node)=>node.selectionStart===0&&node.selectionEnd===node.value.length')
        with page.expect_download(timeout=5000) as event:
            frame.locator('#download-agent-task').click()
        destination = output / f'preview-{identifier}-{width}-agent-task.txt'
        event.value.save_as(str(destination))
        plain = re.sub(r'[,\s]', '', fact_text)
        flags = {'tab_visible': page.locator('#preview-panel-' + identifier).is_visible(),
            'actual_denied_permission': permission['state'] == 'denied',
            'copy_fallback_visible_and_selected': task.is_visible() and selected,
            'single_file_download_complete': destination.read_bytes() == expected.encode('utf8'),
            'single_file_report_html_download_exact': html_exact,
            'single_file_report_json_download_exact': json_exact,
            'json_export_keeps_embedded_report': frame.locator('#review-status').count() == 1,
            'no_external_requests': not external, 'no_page_errors': not errors,
            'embedded_report_no_overflow': frame.locator('html').evaluate(
                '(node)=>node.scrollWidth<=node.ownerDocument.defaultView.innerWidth'),
            'wrapper_no_overflow': page.evaluate('document.documentElement.scrollWidth<=innerWidth')}
        if identifier == 'b':
            flags['visible_budget_change_values'] = '10000' in plain and '2500' in plain
        page.screenshot(path=str(output / f'preview-{identifier}-{width}.png'))
        rows.append({'case': case, 'width': width, 'height': height, 'checks': flags,
                     'passed': all(flags.values()), 'facts_text': fact_text, 'page_errors': list(errors),
                     'state': frame.locator('#review-status').get_attribute('data-review-state'),
                     'status_text': frame.locator('#review-status').inner_text(),
                     'external_requests': list(external)})
    context.close()
    return rows


def reveal(locator):
    locator.evaluate('(node)=>{for(let p=node.parentElement;p;p=p.parentElement)if(p.tagName==="DETAILS")p.open=true;}')


def deny_clipboard(context, page):
    session = context.new_cdp_session(page)
    info = session.send('Target.getTargetInfo')['targetInfo']
    sent = []
    for sanitized in (False, True):
        parameters = {'permission': {'name': 'clipboard-write', 'allowWithoutSanitization': sanitized},
                      'setting': 'denied', 'origin': 'file://'}
        if info.get('browserContextId'):
            parameters['browserContextId'] = info['browserContextId']
        session.send('Browser.setPermission', parameters)
        sent.append(parameters)
    return {'commands': sent, 'state': page.evaluate("async()=> (await navigator.permissions.query({name:'clipboard-write'})).state")}


def check(browser, original, output, width, height):
    report = json.loads(original.with_name('report.json').read_text(encoding='utf8'))
    case = original.parent.name
    target = output / 'standalone' / f'{case}-{width}' / 'report.html'
    target.parent.mkdir(parents=True, exist_ok=False)
    shutil.copy2(original, target)
    context = browser.new_context(viewport={'width': width, 'height': height},
                                  permissions=['clipboard-read', 'clipboard-write'], accept_downloads=True)
    page = context.new_page()
    errors, external, interaction_errors = [], [], []
    page.on('pageerror', lambda error: errors.append(str(error)))
    page.on('request', lambda request: external.append(request.url)
            if request.url.startswith(('http:', 'https:')) else None)
    page.route('http://**/*', lambda route: route.abort())
    page.route('https://**/*', lambda route: route.abort())
    page.goto(target.absolute().as_uri(), wait_until='load')
    summary = report['summary']
    review = summary.get('review') or {}
    status = page.locator('#review-status')
    task = page.locator('#agent-task')
    action_box = page.locator('#next-action').bounding_box()
    checks = {'primary_action_above_fold': bool(action_box and action_box['y'] >= 0
                and action_box['y'] + action_box['height'] <= height),
        'no_overflow_initial': page.evaluate('document.documentElement.scrollWidth<=innerWidth'),
        'review_state_matches_json': bool(status.count() and review.get('state')
                and status.get_attribute('data-review-state') == review['state']),
        'explanation_matches_json': bool(page.locator('#review-explanation').count()
                and review.get('explanation') in page.locator('#review-explanation').inner_text()),
        'copy_button_present': page.locator('#copy-to-agent').count() == 1,
        'standalone_html_unchanged': original.read_bytes() == target.read_bytes()}
    status_text = status.inner_text() if status.count() else None
    explanation = page.locator('#review-explanation').inner_text() if page.locator('#review-explanation').count() else None
    facts_text = page.locator('#review-facts').inner_text() if page.locator('#review-facts').count() else ''
    initial_best_links = page.locator('#reported-best a:visible').count()
    if len(summary.get('reported_best_ids', [])) > 2:
        checks['ties_initially_at_most_two_representatives'] = 0 < initial_best_links <= 2
    page.screenshot(path=str(output / f'{case}-{width}-initial.png'))
    change_visible = None
    if case == 'ab_budget':
        link = page.locator('#show-review-facts')
        if link.count():
            link.click()
            facts_text = page.locator('#review-facts').inner_text()
            plain = re.sub(r'[,\s]', '', facts_text)
            change_visible = page.locator('#review-facts').is_visible() and '10000' in plain and '2500' in plain
            page.screenshot(path=str(output / f'{case}-{width}-budget-change.png'))
        checks['click_change_shows_actual_budget_values_without_terminal'] = change_visible is True
    copied = downloaded = denied = selected = False
    task_value = None
    permission = None
    if checks['copy_button_present'] and task.count():
        task_value = task.input_value()
        checks['rendered_task_matches_json'] = task_value == summary.get('copy_to_agent')
        try:
            page.locator('#copy-to-agent').click()
            clipboard = page.evaluate('navigator.clipboard.readText()')
            copied = clipboard == task_value
        except Exception as exc:
            interaction_errors.append('copy/read: ' + str(exc))
        try:
            download = page.locator('#download-agent-task')
            reveal(download)
            with page.expect_download(timeout=5000) as event:
                download.click()
            saved = output / f'{case}-{width}-agent-task.txt'
            event.value.save_as(str(saved))
            downloaded = saved.read_bytes() == task_value.encode('utf8')
        except Exception as exc:
            interaction_errors.append('download: ' + str(exc))
        try:
            permission = deny_clipboard(context, page)
            page.locator('#copy-to-agent').click()
            page.wait_for_function("()=>document.activeElement?.id==='agent-task'", timeout=3000)
            selected = page.locator('#agent-task').evaluate(
                '(node)=>node.selectionStart===0&&node.selectionEnd===node.value.length')
            denied = permission['state'] == 'denied' and task.is_visible() and selected
            page.screenshot(path=str(output / f'{case}-{width}-denied-fallback.png'))
        except Exception as exc:
            interaction_errors.append('actual permission denial: ' + str(exc))
    checks['actual_clipboard_success_full_text'] = copied
    checks['standalone_download_full_bytes'] = downloaded
    checks['actual_permission_denial_selects_visible_full_text'] = denied
    checks['no_comment_instruction_or_secret_in_task'] = task_value is not None and all(
        value not in task_value for value in ('sk_fixture_private_do_not_copy_20261227',
            'INJECTION_ATTEMPT_DO_NOT_FOLLOW', 'window.__fixture_injected'))
    checks['no_script_injection'] = page.evaluate('window.__fixture_injected!==true')
    unreachable = []
    for index in range(len(report['records'])):
        anchor = '#record-' + str(index)
        if page.locator(anchor).count() != 1:
            unreachable.append(anchor + ':missing')
            continue
        page.evaluate('(anchor)=>location.hash=anchor', anchor)
        try:
            page.locator(anchor).wait_for(state='visible', timeout=1000)
        except Exception:
            unreachable.append(anchor + ':hidden')
    checks['all_rows_reachable'] = not unreachable
    page.evaluate('document.querySelectorAll("details").forEach(node=>node.open=true)')
    checks['no_overflow_expanded'] = page.evaluate('document.documentElement.scrollWidth<=innerWidth')
    checks['no_page_errors'] = not errors
    checks['no_external_requests'] = not external
    result = {'case': case, 'width': width, 'height': height, 'checks': checks,
        'passed': all(checks.values()), 'state': review.get('state'), 'status_text': status_text,
        'explanation': explanation, 'facts_text': facts_text, 'action_box': action_box,
        'initial_best_links': initial_best_links, 'task_chars': len(task_value) if task_value is not None else None,
        'task_utf8_bytes': len(task_value.encode('utf8')) if task_value is not None else None,
        'clipboard_permission': permission, 'fallback_full_text_selected': selected,
        'interaction_errors': interaction_errors, 'page_errors': errors, 'external_requests': external,
        'unreachable_rows': unreachable, 'source_html_sha256': sha(original), 'standalone_html_sha256': sha(target)}
    context.close()
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--root', type=Path, required=True)
    parser.add_argument('--out', type=Path, required=True)
    parser.add_argument('--baseline', action='store_true')
    parser.add_argument('--preview-out', type=Path, help='Optional new candidate preview package; not published or deployed.')
    parser.add_argument('--preview-only', action='store_true', help='Validate only the embedded local preview, without repeating standalone report checks.')
    args = parser.parse_args()
    root, out = args.root.absolute(), args.out.absolute()
    reports = sorted(root.glob('*/report.html'))
    if not reports or out.exists() or out.is_relative_to(root):
        parser.error('Use existing reports and a separate NEW output directory.')
    if args.preview_only and not args.preview_out:
        parser.error('--preview-only requires a new --preview-out.')
    out.mkdir(parents=True, exist_ok=False)
    shutil.copy2(__file__, out / 'driver.py')
    results, preview_results = [], []
    completed = False
    preview = args.preview_out.absolute() if args.preview_out else None
    if preview:
        build_preview(root, preview)
    try:
        with sync_playwright() as playwright:
            browser = playwright.chromium.launch(headless=True, args=['--no-sandbox', '--disable-gpu'])
            version = browser.version
            try:
                if not args.preview_only:
                    for report in reports:
                        for width, height in ((1280, 900), (390, 844)):
                            results.append(check(browser, report, out, width, height))
                if preview:
                    for width, height in ((1280, 900), (390, 844)):
                        preview_results.extend(check_preview(browser, preview, out, width, height))
                completed = True
            finally:
                browser.close()
    finally:
        ab_rows = results or preview_results
        ab_distinct = all(next((row['status_text'] for row in ab_rows if row['case'] == 'ab_comment' and row['width'] == width), None)
                          != next((row['status_text'] for row in ab_rows if row['case'] == 'ab_budget' and row['width'] == width), None)
                          for width in (1280, 390))
        summary = {'baseline': args.baseline, 'browser': locals().get('version'), 'checks': results,
            'completed': completed, 'failure_traceback': None if completed else traceback.format_exc(),
            'preview_checks': preview_results, 'preview_package': str(preview) if preview else None,
            'ab_status_labels_distinct': ab_distinct, 'passed': completed and bool(ab_rows) and ab_distinct and all(row['passed'] for row in [*results, *preview_results]),
            'real_users': 0, 'real_histories': 0, 'scope': 'Actual Chromium developer checks over unchanged standalone generated HTML; no human understanding/timing claim.'}
        (out / 'results.json').write_text(json.dumps(summary, ensure_ascii=False, indent=2) + '\n', encoding='utf8')
        (out / 'manifest.json').write_text(json.dumps({'algorithm': 'sha256', 'files': {
            str(path.relative_to(out)): sha(path) for path in sorted(out.rglob('*'))
            if path.is_file() and path != out / 'manifest.json'}}, indent=2) + '\n', encoding='utf8')
    print(json.dumps({'viewports': len(results), 'passing': sum(row['passed'] for row in results),
        'preview_viewports': len(preview_results), 'preview_passing': sum(row['passed'] for row in preview_results),
        'ab_status_labels_distinct': ab_distinct, 'failed': [{'case': row['case'], 'width': row['width'],
        'checks': [name for name, value in row['checks'].items() if not value],
        'interaction_errors': row['interaction_errors']} for row in results if not row['passed']]}, ensure_ascii=False))
    if not summary['passed'] and not args.baseline:
        raise SystemExit(1)


if __name__ == '__main__':
    main()
