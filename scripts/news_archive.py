"""Keep legacy localized news URLs as permanent redirects to original source archive."""
import json
from site_build import ROOT,BY

def state_pages():
    return {p['date']:p for p in json.loads((ROOT/'seo/news-state.json').read_text(encoding='utf-8'))['pages']}
def news_path(code,page=None):
    prefix=BY[code]['prefix'].lower() or 'zh-cn'
    return '/public/news/'+prefix+'/'+(page['date']+'.html' if page else '')

def build_news(out,active):
    pages=state_pages(); redirects=[]; seen=set()
    for code,date in json.loads((ROOT/'config/legacy-news-redirects.json').read_text(encoding='utf8')):
        if code not in BY or date not in pages:continue
        if code not in seen:
            redirects.append(news_path(code)+' /public/news/ 301');seen.add(code)
        redirects.append(news_path(code,pages[date])+' '+pages[date]['path']+' 301')
    if redirects:
        with (out/'_redirects').open('a',encoding='utf8',newline='\n') as f:f.write('\n'.join(redirects)+'\n')
    return {}
