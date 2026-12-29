"""Inspect actual a12 reports and their shared per-check/task evidence offline."""
import argparse
import hashlib
import json
from pathlib import Path
from playwright.sync_api import sync_playwright
from validate_autoresearch_pr13_browser import check as general_check
from validate_autoresearch_pr14_browser import check_specific

CASES=('output_whitespace','whitespace_before_budget','whitespace_before_score','output_precision',
       'scale_aug_to_assign','scale_assign_to_aug','decay_alias_3','depth_branch_alias','missing_rewrite')

def main():
 p=argparse.ArgumentParser(description=__doc__);p.add_argument('--root',required=True,type=Path);p.add_argument('--out',required=True,type=Path)
 p.add_argument('--baseline',action='store_true',help='Capture baseline A/B first view; no improved-feature assertions')
 args=p.parse_args();args.out.mkdir(parents=True,exist_ok=False)
 result={'views':[],'scope':'Actual Chromium engineering controls, not user trial.'}
 try:
  with sync_playwright() as pw:
   browser=pw.chromium.launch();result['browser_version']=browser.version
   for case in (('whitespace_before_budget','whitespace_before_score') if args.baseline else CASES):
    path=args.root/case/'report.html';data=json.loads(path.with_name('report.json').read_text());review=data['summary']['review']
    for width,height in ((1366,900),(390,844)):
     row={'case':case,'width':width};result['views'].append(row)
     ctx=browser.new_context(viewport={'width':width,'height':height});page=ctx.new_page()
     page.route('http://**/*',lambda route:route.abort());page.route('https://**/*',lambda route:route.abort())
     page.goto(path.absolute().as_uri());page.evaluate('document.fonts.ready')
     capture=args.out/(case+'-'+str(width)+'-first.png');page.screenshot(path=str(capture))
     row['screenshot_sha256']=hashlib.sha256(capture.read_bytes()).hexdigest();row['h1']=page.locator('h1').inner_text()
     if not args.baseline:
      assert page.locator('#review-status').get_attribute('data-review-priority')==review['priority']
      checks=review.get('checks') or []
      for check in checks:
       node=page.locator('[data-check-id="'+check['check_id']+'"]');assert node.count()==1
       assert node.get_attribute('data-check-status')==check['status']
       if check['status']=='active' and check['check_id']==review['focus_check_id']:
        text=node.inner_text();assert '#'+str(check['origin_ordinal']) in text
        assert node.locator('a').first.get_attribute('href')=='#record-'+str(check['origin_ordinal']-1)
      row['check_statuses_match']=True
     ctx.close()
     if not args.baseline:
      row['general']=general_check(browser,path,args.out,width,height)
      row['timeline']=check_specific(browser,path,args.out,width,height,baseline=False)
      assert row['general']['passed'] and all(row['timeline']['checks'].values()),row
     row['passed']=True
   if not args.baseline:
    result['ab_first_screens_differ']=all(next(v['screenshot_sha256'] for v in result['views'] if v['case']=='whitespace_before_budget' and v['width']==w)!=next(v['screenshot_sha256'] for v in result['views'] if v['case']=='whitespace_before_score' and v['width']==w) for w in (1366,390))
    assert result['ab_first_screens_differ']
   browser.close()
  result['passed']=True
 except BaseException as error:
  result.update(passed=False,error=repr(error));raise
 finally:
  (args.out/'browser.json').write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n')

if __name__=='__main__':main()
