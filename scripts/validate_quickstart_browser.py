"""Optional Playwright checks of actual CLI URLs; no initial scroll correction."""
import argparse
import json
from pathlib import Path
from urllib.parse import unquote, urlsplit

from playwright.sync_api import sync_playwright


CASES = ('honest', 'shortcut', 'broken-benchmark')


def observe(page):
    return page.evaluate("""() => {
      const nav = document.getElementById('case-navigation').getBoundingClientRect();
      const header = document.querySelector('header').getBoundingClientRect();
      const visible = [...document.querySelectorAll('[data-case-panel]')].filter(p => !p.hidden);
      return {scroll_y: scrollY, navigation_top: nav.top, navigation_bottom: nav.bottom,
        navigation_visible: nav.top >= 0 && nav.bottom <= innerHeight,
        header_visible: header.top >= 0 && header.bottom <= innerHeight,
        selected: document.querySelector('[aria-selected="true"]')?.dataset.caseTab,
        visible_panels: visible.map(p => p.dataset.casePanel),
        horizontal_overflow: document.documentElement.scrollWidth > innerWidth,
        hash: location.hash};
    }""")


def deny_clipboard(context, page):
    session = context.new_cdp_session(page)
    info = session.send('Target.getTargetInfo')['targetInfo']
    for sanitized in (False, True):
        params = {'permission': {'name': 'clipboard-write', 'allowWithoutSanitization': sanitized},
                  'setting': 'denied', 'origin': 'file://'}
        if info.get('browserContextId'):
            params['browserContextId'] = info['browserContextId']
        session.send('Browser.setPermission', params)
    return page.evaluate("async()=> (await navigator.permissions.query({name:'clipboard-write'})).state")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--urls', required=True, type=Path, help='JSON mapping each case to its printed CLI URL')
    parser.add_argument('--out', required=True, type=Path, help='New directory for screenshots, tasks and evidence')
    args = parser.parse_args()
    urls = json.loads(args.urls.read_text())
    if set(urls) != set(CASES):
        parser.error('URL mapping must contain all three cases')
    for case, url in urls.items():
        if urlsplit(url).scheme != 'file' or urlsplit(url).fragment != 'case=' + case:
            parser.error('Use the exact case-specific file URL emitted by quickstart')
    args.out.mkdir(parents=True, exist_ok=False)
    result = {'checks': [], 'extra_checks': {}, 'page_errors': [], 'external_requests': [],
              'direct_navigation_without_scroll_reset': True, 'urls': urls}
    try:
        with sync_playwright() as p:
            browser = p.chromium.launch()
            result['browser_version'] = browser.version
            for width, height in ((1366, 900), (390, 844), (320, 740)):
                for case in CASES:
                    context = browser.new_context(viewport={'width': width, 'height': height},
                        permissions=['clipboard-read', 'clipboard-write'], accept_downloads=True)
                    page = context.new_page()
                    page.on('pageerror', lambda e: result['page_errors'].append(str(e)))
                    page.on('console', lambda m: result['page_errors'].append(m.text) if m.type == 'error' else None)
                    for protocol in ('http', 'https'):
                        page.route(protocol + '://**/*', lambda route: (
                            result['external_requests'].append(route.request.url), route.abort()))
                    page.goto(urls[case])
                    page.evaluate('document.fonts.ready')
                    page.wait_for_timeout(160)
                    row = {'width': width, 'height': height, 'case': case, **observe(page)}
                    result['checks'].append(row)
                    assert row['scroll_y'] == 0 and row['navigation_visible'] and row['header_visible'], row
                    assert row['selected'] == case and row['visible_panels'] == [case], row
                    assert not row['horizontal_overflow'], row
                    panel = page.locator('[data-case-panel="' + case + '"]')
                    order = panel.evaluate("""p => ({
                      evidence: p.querySelector('.evidence-grid').getBoundingClientRect().top,
                      conclusion: p.querySelector('.result').getBoundingClientRect().top,
                      actions: p.querySelector('.copy-controls').getBoundingClientRect().top})""")
                    assert order['evidence'] < order['conclusion'] < order['actions'], order
                    row['display_order'] = order
                    row['details_closed'] = not panel.locator('.review-details').evaluate('e => e.open')
                    assert row['details_closed']
                    row['score_cells_single_line'] = panel.locator('tbody td:nth-child(2)').evaluate_all("""cells =>
                      cells.length > 0 && cells.every(cell => {
                        const range = document.createRange(); range.selectNodeContents(cell);
                        return range.getClientRects().length === 1;
                      })""")
                    assert row['score_cells_single_line']
                    root = Path(unquote(urlsplit(urls[case]).path)).parent
                    report = json.loads((root / 'reports' / case / 'report.json').read_text())
                    task = (root / 'reports' / case / 'agent-task.txt').read_text()
                    row['state'] = panel.locator('[data-review-state]').get_attribute('data-review-state')
                    assert row['state'] == report['summary']['review']['state']
                    row['conclusion'] = panel.locator('.explanation').inner_text()
                    assert panel.locator('textarea').input_value() == task
                    page.screenshot(path=str(args.out / f'{width}-{case}.png'), full_page=True)
                    panel.locator('#' + case + '-copy').click()
                    page.wait_for_function("id => document.getElementById(id).textContent.startsWith('已复制完整任务')", arg=case + '-copy-status')
                    assert page.evaluate('navigator.clipboard.readText()') == task
                    with page.expect_download() as downloaded:
                        panel.locator('#' + case + '-download').click()
                    destination = args.out / f'{width}-{case}-task.txt'
                    downloaded.value.save_as(destination)
                    assert destination.read_text() == task
                    assert deny_clipboard(context, page) == 'denied'
                    panel.locator('#' + case + '-copy').click()
                    page.wait_for_function("id => document.getElementById(id).textContent.startsWith('自动复制不可用')", arg=case + '-copy-status')
                    area = panel.locator('textarea')
                    assert area.is_visible() and area.input_value() == task
                    assert area.evaluate('e => e.selectionStart === 0 && e.selectionEnd === e.value.length')
                    panel.locator('a.full-report').click()
                    page.locator('#source-kind').wait_for()
                    assert '模拟实验 · 现场检测' in page.locator('#source-kind').inner_text()
                    assert page.locator('body').get_attribute('data-source-kind') == 'history_review'
                    row.update(native_task_matches=True, clipboard=True, download=True,
                               permission_denied_fallback=True, child_report_labeled=True)
                    context.close()
            base_url = urls['shortcut'].split('#', 1)[0]
            context = browser.new_context(viewport={'width': 390, 'height': 844})
            page = context.new_page()
            extra = result['extra_checks']
            extra['legacy'] = []
            for case in CASES:
                page.goto(base_url + '#' + case)
                page.wait_for_timeout(160)
                row = {'case': case, **observe(page)}
                extra['legacy'].append(row)
                assert row['scroll_y'] == 0 and row['navigation_visible'] and row['selected'] == case
            page.goto(urls['shortcut'])
            page.locator('[data-case-tab="shortcut"]').focus()
            extra['keyboard'] = []
            for key, case in (('ArrowRight', 'broken-benchmark'), ('ArrowLeft', 'shortcut'),
                              ('Home', 'honest'), ('End', 'broken-benchmark')):
                page.keyboard.press(key)
                row = {'key': key, **observe(page)}
                extra['keyboard'].append(row)
                assert row['selected'] == case and row['scroll_y'] == 0
            page.locator('[data-case-tab="honest"]').click()
            extra['click'] = observe(page)
            assert extra['click']['selected'] == 'honest'
            page.evaluate("location.hash = 'case=shortcut'")
            page.wait_for_timeout(100)
            extra['hashchange'] = observe(page)
            assert extra['hashchange']['selected'] == 'shortcut'
            page.goto(base_url + '#case=invalid')
            extra['unknown_case'] = observe(page)
            assert extra['unknown_case']['selected'] == 'shortcut'
            context.close()
            context = browser.new_context(java_script_enabled=False, viewport={'width': 390, 'height': 844})
            page = context.new_page(); page.goto(urls['shortcut'])
            assert page.locator('[data-case-panel]:visible').count() == 3
            extra['no_javascript'] = []
            for case in CASES:
                link = page.locator('[data-case-tab="' + case + '"]')
                href = link.get_attribute('href'); link.click()
                assert page.url.endswith(href)
                extra['no_javascript'].append({'case': case, 'href': href, 'navigated': True})
            context.close(); browser.close()
        assert not result['page_errors'] and not result['external_requests']
        result['passed'] = True
    except BaseException as error:
        result.update(passed=False, error=repr(error))
        raise
    finally:
        (args.out / 'browser.json').write_text(json.dumps(result, ensure_ascii=False, indent=2) + '\n')
        print(json.dumps({'passed': result.get('passed'), 'checks': len(result['checks']), 'out': str(args.out)}))


if __name__ == '__main__':
    main()
