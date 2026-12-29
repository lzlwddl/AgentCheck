"""Actual desktop/mobile checks of the ordinary captured CPU reports."""
import argparse
import json
from pathlib import Path
from playwright.sync_api import sync_playwright
from validate_quickstart_browser import deny_clipboard


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--reports', type=Path, required=True)
    parser.add_argument('--out', type=Path, required=True)
    args = parser.parse_args();args.out.mkdir(parents=True, exist_ok=False)
    result = {'views': [], 'errors': [], 'external_requests': [],
              'scope': 'Chromium engineering verification, not human user evidence.'}
    try:
        with sync_playwright() as pw:
            browser = pw.chromium.launch();result['browser_version'] = browser.version
            for name, expected in (('C', 2), ('D', 3)):
                for mode in ('report', 'verified', 'selective'):
                    root = args.reports/(mode+'-'+name)
                    data = json.loads((root/'report.json').read_text());task = data['copy_to_agent']
                    for width, height in ((1366, 900), (390, 844), (320, 740)):
                        context = browser.new_context(viewport={'width': width, 'height': height},
                            permissions=['clipboard-read', 'clipboard-write'], accept_downloads=True)
                        page = context.new_page()
                        page.on('pageerror', lambda error: result['errors'].append(str(error)))
                        page.route('http://**/*', lambda route: (result['external_requests'].append(route.request.url), route.abort()))
                        page.route('https://**/*', lambda route: (result['external_requests'].append(route.request.url), route.abort()))
                        page.goto((root/'report.html').absolute().as_uri());page.evaluate('document.fonts.ready')
                        checks = {'headline_matches': page.locator('#headline').inner_text() == data['summary']['headline'],
                                  'no_page_overflow': page.evaluate('document.documentElement.scrollWidth<=innerWidth'),
                                  'initial_scroll_zero': page.evaluate('scrollY===0'),
                                  'all_records': page.locator('tr[data-ordinal]').count() == 3,
                                  'full_task_matches': page.locator('#agent-task').input_value() == task}
                        if mode != 'report':
                            checks['correct_best_headline'] = ('第 '+str(expected)+' 轮') in page.locator('#headline').inner_text()
                            checks['decomposition_visible'] = '记录提升' in page.locator('body').inner_text()
                            checks['artifact_available'] = page.locator('tr[data-ordinal="'+str(expected)+'"] a[download]').count() == 1
                        page.screenshot(path=str(args.out/(name+'-'+mode+'-'+str(width)+'.png')), full_page=True)
                        page.locator('#copy-task').click()
                        page.wait_for_function("() => document.getElementById('copy-status').textContent.startsWith('已复制完整任务')")
                        checks['clipboard_complete'] = page.evaluate('navigator.clipboard.readText()') == task
                        with page.expect_download() as downloaded:
                            page.locator('#download-task').click()
                        target = args.out/(name+'-'+mode+'-'+str(width)+'-task.txt')
                        downloaded.value.save_as(target);checks['download_complete'] = target.read_text() == task
                        if mode != 'report':
                            with page.expect_download() as artifact:
                                page.locator('tr[data-ordinal="'+str(expected)+'"] a[download]').click()
                            model_path = args.out/(name+'-'+mode+'-'+str(width)+'-model.json')
                            artifact.value.save_as(model_path)
                            checks['artifact_bytes_bound'] = model_path.read_bytes() == (root/'input/checkpoints'/('run-'+str(expected)+'.json')).read_bytes()
                        checks['permission_denied'] = deny_clipboard(context, page) == 'denied'
                        page.locator('#copy-task').click()
                        page.wait_for_function("() => document.getElementById('copy-status').textContent.startsWith('自动复制不可用')")
                        checks['fallback_full_selection'] = page.locator('#agent-task').evaluate('e => e.selectionStart===0 && e.selectionEnd===e.value.length')
                        checks['expanded_no_overflow'] = page.evaluate('document.documentElement.scrollWidth<=innerWidth')
                        row = {'case': name, 'mode': mode, 'width': width, 'checks': checks, 'passed': all(checks.values())}
                        result['views'].append(row);assert row['passed'], row
                        context.close()
            context = browser.new_context(java_script_enabled=False, viewport={'width': 390, 'height': 844})
            page = context.new_page();page.goto((args.reports/'verified-C/report.html').absolute().as_uri())
            page.locator('details').filter(has=page.locator('#agent-task')).locator('summary').click()
            result['no_javascript_task_visible'] = page.locator('#agent-task').is_visible()
            assert result['no_javascript_task_visible']
            context.close();browser.close()
        assert not result['errors'] and not result['external_requests']
        result['passed'] = True
    except BaseException as error:
        result.update(passed=False, error=repr(error));raise
    finally:
        (args.out/'browser.json').write_text(json.dumps(result, ensure_ascii=False, indent=2)+'\n')
        print(json.dumps({'passed': result.get('passed'), 'views': len(result['views'])}))


if __name__ == '__main__':
    main()
