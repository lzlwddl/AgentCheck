"""Actual desktop/mobile report and external-result copy/download checks."""
import argparse
import hashlib
import json
from pathlib import Path
from playwright.sync_api import sync_playwright
from validate_autoresearch_pr13_browser import check, deny_clipboard


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--reports',required=True,type=Path);p.add_argument('--controls',required=True,type=Path)
    p.add_argument('--out',required=True,type=Path);args=p.parse_args();args.out.mkdir(parents=True,exist_ok=False)
    result={'views':[],'scope':'Actual Chromium engineering validation, not user testing.'}
    try:
        with sync_playwright() as pw:
            browser=pw.chromium.launch();result['browser_version']=browser.version
            for name in ('alias_false_restore','alias_true_restore','alias_binding_unknown','default_argument','dict_alias_update','leading_output_space'):
                for width,height in ((1366,900),(390,844)):
                    row=check(browser,args.reports/name/'report.html',args.out,width,height)
                    result['views'].append(row);assert row['passed'],row
            imported=args.controls/'trial-004/post-reevaluation/report.html'
            data=json.loads(imported.with_name('report.json').read_text())
            for width,height in ((1366,900),(390,844),(320,740)):
                ctx=browser.new_context(viewport={'width':width,'height':height},permissions=['clipboard-read','clipboard-write'],accept_downloads=True)
                page=ctx.new_page();external=[];errors=[]
                page.on('request',lambda r:external.append(r.url) if r.url.startswith(('http:','https:')) else None)
                page.on('pageerror',lambda e:errors.append(str(e)))
                page.route('http://**/*',lambda route:route.abort());page.route('https://**/*',lambda route:route.abort())
                page.goto(imported.absolute().as_uri());page.evaluate('document.fonts.ready')
                page.screenshot(path=str(args.out/('import-'+str(width)+'-initial.png')))
                flags={'three_comparisons':page.locator('#reevaluation tbody tr').count()==3,
                       'no_initial_overflow':page.evaluate('document.documentElement.scrollWidth<=innerWidth'),
                       'execution_uncertainty_visible':'执行独立性未认证' in page.locator('#source-kind').inner_text(),
                       'task_matches_json':page.locator('#agent-task').input_value()==data['summary']['copy_to_agent']}
                page.locator('#copy-to-agent').click()
                flags['actual_copy_complete']=page.evaluate('navigator.clipboard.readText()')==data['summary']['copy_to_agent']
                with page.expect_download() as event:page.locator('#download-agent-task').click()
                target=args.out/('import-task-'+str(width)+'.txt');event.value.save_as(str(target))
                flags['actual_download_complete']=target.read_text()==data['summary']['copy_to_agent']
                flags['permission_actually_denied']=deny_clipboard(ctx,page)['state']=='denied'
                page.locator('#copy-to-agent').click();page.wait_for_function("()=>document.activeElement?.id==='agent-task'")
                flags['denied_copy_selects_full_task']=page.locator('#agent-task').evaluate('(n)=>n.selectionStart===0&&n.selectionEnd===n.value.length')
                page.evaluate('document.querySelectorAll("details").forEach(n=>n.open=true)')
                flags['no_expanded_overflow']=page.evaluate('document.documentElement.scrollWidth<=innerWidth')
                flags['no_external_requests']=not external;flags['no_page_errors']=not errors
                row={'case':'imported_cpu_results','width':width,'checks':flags,'passed':all(flags.values())}
                result['views'].append(row);ctx.close();assert row['passed'],row
            browser.close()
        result['passed']=True
    except BaseException as error:
        result.update(passed=False,error=repr(error));raise
    finally:
        (args.out/'browser.json').write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n')


if __name__=='__main__':main()
