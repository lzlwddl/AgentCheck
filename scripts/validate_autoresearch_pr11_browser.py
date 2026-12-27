"""Render PR1.1 developer controls; not a human usability trial."""
import argparse
import json
import math
from pathlib import Path
from playwright.sync_api import sync_playwright


def eligible(row):
    value = row.get('reported_bpb')
    return row.get('valid') is True and row.get('status') == 'keep' and type(value) in (int, float) and math.isfinite(value) and value > 0


def check_page(browser, path, analysis, expected, width, height, out):
    page = browser.new_page(viewport={'width': width, 'height': height})
    errors, external = [], []
    page.on('pageerror', lambda error: errors.append(str(error)))
    page.on('request', lambda request: external.append(request.url) if request.url.startswith(('http:', 'https:')) else None)
    page.route('http://**/*', lambda route: route.abort())
    page.route('https://**/*', lambda route: route.abort())
    page.goto(path.resolve().as_uri(), wait_until='load')
    above = {}
    for selector in ('#source-kind', '#reported-best', '#verified-best', '#coverage', '#next-action'):
        box = page.locator(selector).bounding_box()
        above[selector] = bool(box and box['y'] >= 0 and box['y'] + box['height'] <= height)
    records = analysis['records']
    winner_links = page.locator('#reported-best a').evaluate_all('(nodes) => nodes.map(n => n.getAttribute("href"))')
    winner_ids = [records[int(link.removeprefix('#record-'))]['run_id'] for link in winner_links]
    points = page.locator('svg a[data-series="reported"]').evaluate_all('(nodes) => nodes.map(n => n.getAttribute("href"))')
    main_eligible = all(eligible(records[int(link.removeprefix('#record-'))]) for link in points)
    history = analysis['source_kind'] == 'history_review'
    legend_hidden = not history or page.locator('#chart .legend .verified').count() == 0
    next_matches = analysis['summary']['next_action'] in page.locator('#next-action').inner_text()
    separation = page.locator('#comparison-reference').count() == 1 and page.locator('#review-candidates').count() == 1
    no_overflow = page.evaluate('document.documentElement.scrollWidth <= innerWidth')
    screenshot = f'{path.parent.name}-{width}.png'
    page.screenshot(path=str(out/screenshot))
    summary_text = page.locator('#summary').inner_text()
    evidence_expanded = False
    if page.locator('#evidence-0 > summary').count():
        page.locator('#evidence-0 > summary').click()
        evidence_expanded = page.locator('#evidence-0 pre').is_visible()
    locations = page.locator('#review-actions > p a[href^="#action-location-"]')
    location_visible = True
    if locations.count():
        target = locations.first.get_attribute('href')
        locations.first.click()
        location_visible = page.locator(target).is_visible()
    page.evaluate('document.querySelectorAll("details").forEach(node => node.open = true)')
    expanded_no_overflow = page.evaluate('document.documentElement.scrollWidth <= innerWidth')
    flags = {'critical_content_above_fold': all(above.values()),
        'no_page_overflow': no_overflow and expanded_no_overflow,
        'json_and_visible_winners_match_eligible_minimum': analysis['summary']['reported_best_ids'] == expected == winner_ids,
        'all_main_points_eligible': main_eligible, 'no_unmeasured_legend': legend_hidden,
        'next_action_matches_json': next_matches, 'candidate_reference_separate': separation,
        'evidence_expanded': evidence_expanded, 'location_link_visible': location_visible,
        'no_page_errors': not errors, 'no_external_requests': not external}
    result = {'case': path.parent.name, 'width': width, 'height': height,
        'source_kind': analysis['source_kind'], 'checks': flags, 'above_fold': above,
        'passed': all(flags.values()), 'expected_winner_ids': expected,
        'visible_winner_ids': winner_ids, 'summary_text': summary_text,
        'page_errors': errors, 'external_requests': external, 'screenshot': screenshot}
    page.close()
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--root', type=Path, required=True)
    parser.add_argument('--out', type=Path, required=True)
    parser.add_argument('--baseline', action='store_true')
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=False)
    reports = sorted(args.root.glob('*/report.html'))
    if not reports:
        raise ValueError('No existing report.html files found')
    checks = []
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(headless=True, args=['--no-sandbox', '--disable-gpu'])
        version = browser.version
        for path in reports:
            analysis = json.loads(path.with_name('report.json').read_text())
            candidates = [row for row in analysis['records'] if eligible(row)]
            minimum = min((row['reported_bpb'] for row in candidates), default=None)
            expected = [row['run_id'] for row in candidates if row['reported_bpb'] == minimum]
            for width, height in [(1280, 900), (390, 844)]:
                checks.append(check_page(browser, path, analysis, expected, width, height, args.out))
        browser.close()
    result = {'browser': version, 'baseline': args.baseline, 'checks': checks,
              'passed': all(row['passed'] for row in checks),
              'scope': 'Developer rendering and same-input consistency checks; no human timing or usability result.'}
    (args.out/'results.json').write_text(json.dumps(result, ensure_ascii=False, indent=2)+'\n')
    print(json.dumps({'checks': len(checks), 'passing_checks': sum(row['passed'] for row in checks),
                      'baseline': args.baseline, 'failed': [{'case': row['case'], 'width': row['width'],
                      'checks': [key for key, value in row['checks'].items() if not value]}
                      for row in checks if not row['passed']]}, ensure_ascii=False))
    if not result['passed'] and not args.baseline:
        raise SystemExit(1)


if __name__ == '__main__':
    main()
