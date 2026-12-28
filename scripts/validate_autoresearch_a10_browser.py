"""Optional real-browser checks of generated a10 reports, without model execution."""
import argparse
import json
from pathlib import Path

from playwright.sync_api import sync_playwright
from validate_autoresearch_pr13_browser import check as check_general
from validate_autoresearch_pr14_browser import check_specific


CASES = ('training_loss', 'score_assignment', 'score_augassign', 'score_output',
         'budget_persistence', 'unknown_score_restoration', 'missing_initial_score',
         'missing_middle_score', 'history_200')


def check_context(browser, path, width, height):
    report = json.loads(path.with_name('report.json').read_text())
    summary, inspection = report['summary'], report['inspection']
    context = browser.new_context(viewport={'width': width, 'height': height})
    page = context.new_page()
    page.route('http://**/*', lambda route: route.abort())
    page.route('https://**/*', lambda route: route.abort())
    page.goto(path.absolute().as_uri())
    coverage = page.locator('#inspection-coverage')
    baseline = summary['review'].get('initial_comparison') or {}
    checks = {
        'history_completion_matches_json': coverage.get_attribute('data-history-complete') ==
            str(inspection['history_complete']).lower(),
        'separate_selected_comparison': page.locator('#selected-comparison-result').count() == 1,
        'separate_initial_comparison': page.locator('#initial-comparison-result').count() == 1,
        'initial_completion_matches_json': page.locator('#initial-comparison-result').get_attribute('data-comparison-status') ==
            baseline.get('comparison_status'),
        'coverage_counts_visible': all(str(inspection[prefix + '_complete']) + '/' +
            str(inspection[prefix + '_requested']) in coverage.inner_text() for prefix in ('selected', 'initial'))}
    actual = {'checks': checks, 'initial_explanation': page.locator('#initial-comparison-result').inner_text(),
              'inspection_text': coverage.inner_text()}
    context.close()
    return actual


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--root', required=True, type=Path, help='Actual installed CLI output directory')
    parser.add_argument('--history-200', type=Path, help='Actual report directory if the 200-record case was run separately')
    parser.add_argument('--out', required=True, type=Path)
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=False)
    result = {'checks': [], 'scope': 'Automated engineering checks, not human usability evidence.'}
    try:
        with sync_playwright() as p:
            browser = p.chromium.launch()
            result['browser_version'] = browser.version
            for case in CASES:
                path = ((args.history_200 if case=='history_200' and args.history_200 else args.root / case)
                        / 'report.html')
                for width, height in ((1366, 900), (390, 844)):
                    row = {'case': case, 'width': width, 'height': height}
                    result['checks'].append(row)
                    row['general'] = check_general(browser, path, args.out, width, height)
                    row['timeline'] = check_specific(browser, path, args.out, width, height, baseline=False)
                    row['context'] = check_context(browser, path, width, height)
                    row['passed'] = (row['general']['passed'] and all(row['timeline']['checks'].values())
                                     and all(row['context']['checks'].values()))
                    assert row['passed'], {key: value.get('checks') for key,value in row.items() if isinstance(value,dict)}
                    print(json.dumps({'case': case, 'width': width, 'passed': True}), flush=True)
            browser.close()
        result['passed'] = True
    except BaseException as error:
        result.update(passed=False, error=repr(error))
        raise
    finally:
        (args.out / 'browser.json').write_text(json.dumps(result, ensure_ascii=False, indent=2) + '\n')


if __name__ == '__main__':
    main()
