"""Actual report headline, provenance and copy checks; no user-study claim."""
import argparse
import json
from pathlib import Path
from playwright.sync_api import sync_playwright
from validate_autoresearch_pr13_browser import check,deny_clipboard


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--reports',type=Path,required=True)
    p.add_argument('--out',type=Path,required=True);args=p.parse_args();args.out.mkdir(parents=True,exist_ok=False)
    result={'views':[],'scope':'Chromium engineering controls, not real-user validation.'}
    try:
        with sync_playwright() as pw:
            browser=pw.chromium.launch();result['browser_version']=browser.version
            for name in ('alias_false_restore','alias_true_restore','default_argument','leading_output_space','same-code-before'):
                for width,height in ((1366,900),(390,844)):
                    row=check(browser,args.reports/name/'report.html',args.out,width,height)
                    result['views'].append(row);assert row['passed'],row
            source=args.reports/'same-code-import/report.html'
            data=json.loads(source.with_name('report.json').read_text());task=data['summary']['copy_to_agent']
            for width,height in ((1366,900),(390,844),(320,740)):
                ctx=browser.new_context(viewport={'width':width,'height':height},permissions=['clipboard-read','clipboard-write'],accept_downloads=True)
                page=ctx.new_page();errors=[];external=[]
                page.on('pageerror',lambda e:errors.append(str(e)))
                page.on('request',lambda r:external.append(r.url) if r.url.startswith(('http:','https:')) else None)
                page.route('http://**/*',lambda route:route.abort());page.route('https://**/*',lambda route:route.abort())
                page.goto(source.absolute().as_uri());page.evaluate('document.fonts.ready')
                page.screenshot(path=str(args.out/('rank-reversal-'+str(width)+'.png')))
                headline=page.locator('h1')
                flags={'headline_matches_json':headline.inner_text()==data['summary']['conclusion'],
                       'headline_rank_reversal':'改变了最佳实验排名' in headline.inner_text(),
                       'headline_above_fold':headline.bounding_box()['y']+headline.bounding_box()['height']<=height,
                       'no_initial_overflow':page.evaluate('document.documentElement.scrollWidth<=innerWidth'),
                       'unattested_notice_visible':'执行独立性未认证' in page.locator('#source-kind').inner_text(),
                       'three_numeric_comparisons':page.locator('#reevaluation tbody tr').count()==3,
                       'task_matches_json':page.locator('#agent-task').input_value()==task}
                page.locator('#copy-to-agent').click()
                flags['clipboard_complete']=page.evaluate('navigator.clipboard.readText()')==task
                with page.expect_download() as event:page.locator('#download-agent-task').click()
                target=args.out/('rank-task-'+str(width)+'.txt');event.value.save_as(str(target))
                flags['download_complete']=target.read_text()==task
                flags['permission_denied']=deny_clipboard(ctx,page)['state']=='denied'
                page.locator('#copy-to-agent').click();page.wait_for_function("()=>document.activeElement?.id==='agent-task'")
                flags['fallback_selects_complete_task']=page.locator('#agent-task').evaluate('(n)=>n.selectionStart===0&&n.selectionEnd===n.value.length')
                page.evaluate('document.querySelectorAll("details").forEach(n=>n.open=true)')
                flags['no_expanded_overflow']=page.evaluate('document.documentElement.scrollWidth<=innerWidth')
                flags['no_external_requests']=not external;flags['no_page_errors']=not errors
                row={'case':'same-code-import','width':width,'checks':flags,'passed':all(flags.values())}
                result['views'].append(row);ctx.close();assert row['passed'],row
            browser.close()
        result['passed']=True
    except BaseException as error:
        result.update(passed=False,error=repr(error));raise
    finally:
        (args.out/'browser.json').write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n')


if __name__=='__main__':main()
