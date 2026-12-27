"""Real offline Chromium PR1.2 rendering controls, not human usability evidence."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import shutil

from playwright.sync_api import sync_playwright


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def check(browser, path, width, height, output):
    report = json.loads(path.with_name('report.json').read_text(encoding='utf8'))
    page = browser.new_page(viewport={'width': width, 'height': height})
    errors, external = [], []
    page.on('pageerror', lambda error: errors.append(str(error)))
    page.on('request', lambda request: external.append(request.url)
            if request.url.startswith(('http:', 'https:')) else None)
    page.route('http://**/*', lambda route: route.abort())
    page.route('https://**/*', lambda route: route.abort())
    page.goto(path.absolute().as_uri(), wait_until='load')
    case = path.parent.name
    action = page.locator('#next-action')
    box = action.bounding_box()
    above_fold = bool(box and box['y'] >= 0 and box['y'] + box['height'] <= height)
    initial_rows = page.locator('#records [id^="record-"]:visible').count()
    initial_best = page.locator('#reported-best a:visible').count()
    warning_text = page.locator('#findings').inner_text()
    axis = page.locator('svg text[text-anchor="end"]').all_text_contents()
    checks = {'complete_primary_action_above_fold': above_fold,
        'primary_action_matches_json': report['summary']['next_action'] in action.inner_text(),
        'no_horizontal_overflow_initial': page.evaluate('document.documentElement.scrollWidth<=innerWidth')}
    if case == 'ties':
        checks['twenty_ties_initially_show_at_most_two_representatives'] = (
            len(report['summary']['reported_best_ids']) == 20 and 0 < initial_best <= 2)
    if case == 'nogit100':
        checks['hundred_rows_have_collapsed_details'] = 0 < initial_rows < len(report['records'])
        checks['missing_git_warning_aggregates_hundred_rows'] = '100' in warning_text
    if case == 'precision':
        checks['five_distinct_visible_ticks'] = len(axis) == len(set(axis)) == 5
    screenshot = f'{case}-{width}-initial.png'
    page.screenshot(path=str(output / screenshot))
    locations = page.locator('#review-actions a[href^="#action-location-"]:visible')
    first_location = locations.first.inner_text() if locations.count() else None
    location_reached = None
    if locations.count():
        href = locations.first.get_attribute('href')
        locations.first.click()
        location_reached = page.locator(href).is_visible()
        checks['location_link_reaches_its_evidence'] = location_reached
        if case == 'spans':
            human = re.sub(r'\s+', '', first_location)
            checks['human_label_points_to_candidate_and_reference_fifth_line'] = (
                '候选第5行' in human and '参照第5行' in human)
        if case in ('spans', 'partial'):
            page.screenshot(path=str(output / f'{case}-{width}-location.png'))
    elif case == 'spans':
        checks['human_label_points_to_candidate_and_reference_fifth_line'] = False
    unreachable = []
    for index in range(len(report['records'])):
        target = '#record-' + str(index)
        if page.locator(target).count() != 1:
            unreachable.append(target + ':missing_or_duplicate')
            continue
        # Native fragment navigation must reveal rows inside collapsed details.
        page.evaluate('(target)=>location.hash=target', target)
        try:
            page.locator(target).wait_for(state='visible', timeout=1000)
        except Exception:
            unreachable.append(target + ':hidden')
    checks['all_record_anchors_are_reachable'] = not unreachable
    page.evaluate('document.querySelectorAll("details").forEach(node=>node.open=true)')
    checks['no_horizontal_overflow_expanded'] = page.evaluate('document.documentElement.scrollWidth<=innerWidth')
    checks['no_page_errors'] = not errors
    checks['no_external_requests'] = not external
    result = {'case': case, 'width': width, 'height': height, 'checks': checks,
        'passed': all(checks.values()), 'initial_record_rows_visible': initial_rows,
        'total_record_rows': len(report['records']), 'initial_best_links_visible': initial_best,
        'primary_action_box': box, 'primary_action_text': action.inner_text(),
        'axis_labels': axis, 'first_location_label': first_location, 'location_reached': location_reached,
        'unreachable_anchors': unreachable, 'page_errors': errors, 'external_requests': external,
        'initial_screenshot': screenshot, 'html_sha256': sha(path), 'json_sha256': sha(path.with_name('report.json'))}
    page.close()
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--root', type=Path, required=True, help='Directory containing case/report.html files.')
    parser.add_argument('--out', type=Path, required=True)
    parser.add_argument('--baseline', action='store_true')
    args = parser.parse_args()
    root, output = args.root.absolute(), args.out.absolute()
    reports = sorted(root.glob('*/report.html'))
    if not reports or output.exists() or output.is_relative_to(root):
        parser.error('Use existing report inputs and a separate NEW output directory.')
    output.mkdir(parents=True, exist_ok=False)
    shutil.copy2(__file__, output / 'driver.py')
    collected = []
    try:
        with sync_playwright() as playwright:
            browser = playwright.chromium.launch(headless=True, args=['--no-sandbox', '--disable-gpu'])
            version = browser.version
            try:
                for path in reports:
                    for width, height in ((1280, 900), (390, 844)):
                        collected.append(check(browser, path, width, height, output))
            finally:
                browser.close()
    finally:
        result = {'baseline': args.baseline, 'browser': locals().get('version'), 'checks': collected,
            'passed': bool(collected) and all(item['passed'] for item in collected),
            'driver_sha256': sha(__file__), 'real_users': 0, 'real_histories': 0,
            'scope': 'Actual Chromium developer rendering; no human timing, understanding or usability measurement.'}
        (output / 'results.json').write_text(json.dumps(result, ensure_ascii=False, indent=2) + '\n', encoding='utf8')
        (output / 'manifest.json').write_text(json.dumps({'algorithm': 'sha256', 'files': {
            str(path.relative_to(output)): sha(path) for path in sorted(output.rglob('*'))
            if path.is_file() and path != output / 'manifest.json'}}, indent=2) + '\n', encoding='utf8')
    print(json.dumps({'viewports_checked': len(collected), 'passing': sum(item['passed'] for item in collected),
        'failed': [{'case': item['case'], 'width': item['width'],
                    'checks': [key for key, value in item['checks'].items() if not value]}
                   for item in collected if not item['passed']]}, ensure_ascii=False))
    if not result['passed'] and not args.baseline:
        raise SystemExit(1)


if __name__ == '__main__':
    main()
