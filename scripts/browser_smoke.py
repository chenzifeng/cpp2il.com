"""Chromium smoke: all published homepage locales, workbench, video switching, mobile overflow."""
import argparse, json, mimetypes
from urllib.parse import urlsplit
from pathlib import Path
from playwright.sync_api import sync_playwright
ROOT=Path(__file__).resolve().parents[1]

def run(browser_path=None,navigate=False,all_pages=False):
    from site_build import BY,CORE,url,file
    base='http://127.0.0.1:8765';results=[];page_checks=[]
    def local_route(route):
        u=urlsplit(route.request.url)
        if u.netloc!='127.0.0.1:8765':return route.abort()
        path=ROOT/'dist'/(u.path.lstrip('/')+('index.html' if u.path.endswith('/') else ''))
        if not path.is_file():return route.fulfill(status=404,body='Not found')
        return route.fulfill(path=str(path),content_type=mimetypes.guess_type(path.name)[0] or 'application/octet-stream')
    try:
        with sync_playwright() as p:
            browser=p.chromium.launch(executable_path=browser_path,headless=True,args=['--no-sandbox'])
            langs=json.loads((ROOT/'dist/release.json').read_text(encoding='utf-8'))['languages']
            for lang in langs:
                path='/' if lang=='zh-CN' else '/'+lang.lower()+'/'
                for width in (1440,390):
                    page=browser.new_page(viewport={'width':width,'height':900});errors=[];page.on('pageerror',lambda err:errors.append(str(err)));page.route('**/*',local_route)
                    if navigate:
                        page.goto(base+path+('?lang=zh-CN' if path=='/' else ''),wait_until='domcontentloaded')
                    else:
                        html=(ROOT/'dist'/(path.lstrip('/')+'index.html')).read_text(encoding='utf-8');css=(ROOT/'dist/assets/languages.css').read_text(encoding='utf-8');page.set_content(html.replace('</head>','<style>'+css+'</style></head>'),wait_until='domcontentloaded')
                    assert page.locator('html').get_attribute('dir')==BY[lang]['direction'],(lang,'dir');assert page.locator('html').get_attribute('lang')==lang,(lang,'lang');assert page.locator('#wb-body').inner_text().strip(),(lang,'workbench');assert page.locator('h1').count()==1
                    badge=page.locator('a[href*="44011102485470"] img[src="/beian.png"]');assert badge.count()==1 and badge.get_attribute('width')=='12'
                    if navigate:page.wait_for_function("()=>{const i=document.querySelector('a[href*=\"44011102485470\"] img');return i && i.complete && i.naturalWidth>0}",timeout=10000)
                    assert page.locator('[data-wb-tab]').count()>1
                    # Interactive sample project -> DLL -> IDE and file list.
                    btn=page.locator('[data-open-ide]').first;btn.click(force=True);assert page.locator('#code-content').count()==1,(lang,'code view')
                    page.locator('[data-wb-tab="projects"]:visible').first.click(force=True);assert page.locator('[data-open-ide]').count()>0
                    tabs=page.locator('[data-video-tab]');assert tabs.count()>=2;tabs.nth(1).click(force=True);assert page.locator('[data-video-panel]:not([hidden]) iframe').count()==1
                    assert page.locator('.v4-language-picker').count()==1;page.locator('.v4-language-picker summary').click(force=True);assert page.locator('.v4-language-picker a').count()==len(langs)
                    assert not errors,(lang,width,errors);scroll=page.evaluate('({width:document.documentElement.clientWidth,scroll:document.documentElement.scrollWidth})');assert scroll['scroll']<=scroll['width']+2,(lang,width,scroll)
                    results.append({'locale':lang,'width':width,'workbench':True,'video_tabs':True,'language_selector':True,'page_errors':errors,'navigation_mode':'route' if navigate else 'offline-dom'});page.close()
            if all_pages:
                # Check every published core route, both viewport widths; never synthesize missing locales.
                for lang in langs:
                    for path in CORE:
                        target=url(lang,path)
                        if not file(ROOT/'dist',target).is_file():continue
                        for width in (1440,390):
                            page=browser.new_page(viewport={'width':width,'height':900});errors=[];page.on('pageerror',lambda err:errors.append(str(err)));page.route('**/*',local_route)
                            if navigate:page.goto(base+target+('?lang=zh-CN' if target=='/' else ''),wait_until='domcontentloaded')
                            else:
                                html=file(ROOT/'dist',target).read_text(encoding='utf8');css=(ROOT/'dist/assets/languages.css').read_text(encoding='utf-8');page.set_content(html.replace('</head>','<style>'+css+'</style></head>'),wait_until='domcontentloaded')
                            assert page.locator('html').get_attribute('lang')==lang,(target,'lang')
                            assert page.locator('html').get_attribute('dir')==BY[lang]['direction'],(target,'dir')
                            assert page.locator('h1').count()==1,(target,'h1')
                            scroll=page.evaluate('({width:document.documentElement.clientWidth,scroll:document.documentElement.scrollWidth})')
                            assert scroll['scroll']<=scroll['width']+2,(target,width,scroll)
                            assert not errors,(target,width,errors)
                            page_checks.append({'locale':lang,'path':target,'width':width,'direction':BY[lang]['direction']});page.close()
            browser.close()
    finally:pass
    (ROOT/'reports').mkdir(exist_ok=True);(ROOT/'reports/browser-smoke.json').write_text(json.dumps(results,ensure_ascii=False,indent=2), encoding='utf-8', newline='\n');print('PASS',len(results),'browser viewport scenarios');(ROOT/'reports/browser-pages.json').write_text(json.dumps(page_checks,ensure_ascii=False,indent=2), encoding='utf-8', newline='\n');print('PASS',len(page_checks),'core page viewport scenarios')
if __name__=='__main__':
    a=argparse.ArgumentParser();a.add_argument('--chromium');a.add_argument('--navigate',action='store_true');a.add_argument('--all-pages',action='store_true');args=a.parse_args();run(args.chromium,args.navigate,args.all_pages)
