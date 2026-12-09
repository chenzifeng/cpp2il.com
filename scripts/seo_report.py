"""Private, evidence-linked weekly operations report; never modifies production content."""
import datetime as dt,json,os
from collections import Counter
from site_build import ROOT,BY,dump
from urllib.parse import urlsplit

def report(search,pages,today):
    recent=[p for p in pages if 0<=(today-dt.date.fromisoformat(p['date'])).days<7]
    entries=[e for p in recent for e in p.get('entries',[])]
    topics=Counter(t for e in entries for t in set(e.get('matched_terms',[])))
    rows=(search or {}).get('dimensions',{}).get('date',[])
    def aggregate(rows):
        imp=sum(r.get('impressions',0) for r in rows);clicks=sum(r.get('clicks',0) for r in rows)
        return {'clicks':clicks,'impressions':imp,'ctr':clicks/imp if imp else None}
    opportunities=[]
    for r in (search or {}).get('dimensions',{}).get('query_page',[]):
        if len(r.get('keys',[]))!=2:continue
        q,u=r['keys'];p=urlsplit(u)
        if p.scheme!='https' or p.netloc!='cpp2il.com':continue
        if r.get('impressions',0)>=100 and r.get('ctr',1)<.02:
            opportunities.append({'query':q,'page':u,'impressions':r['impressions'],'ctr':r['ctr'],'position':r.get('position'),'suggestion':'Review search intent and page title/description; verify actual page capabilities before editing.'})
    return {'date':str(today),'news_window_days':7,'news_items':len(entries),'topic_counts':topics.most_common(20),'sources':Counter(e.get('source','unknown') for e in entries).most_common(20),'search_available':search is not None,'search_window':{k:search.get(k) for k in ('start','end')} if search is not None else None,'search_metrics':aggregate(rows) if search is not None else None,'opportunities':sorted(opportunities,key=lambda r:r['impressions'],reverse=True)[:50],'evidence':[{'title':e['title'],'url':e['url'],'source':e['source']} for e in entries[:60]],'notes':'News counts are curated feed observations, not search volume. Search Console results may be incomplete.'}

def main():
    p=ROOT/'reports/search-console.json';search=json.loads(p.read_text(encoding='utf-8')) if p.exists() else None
    if search and dt.date.today()-dt.date.fromisoformat(search['end'])>dt.timedelta(days=10):search=None
    pages=json.loads((ROOT/'seo/news-state.json').read_text(encoding='utf-8'))['pages'];r=report(search,pages,dt.date.today());dump(ROOT/'reports/weekly-seo.json',r)
    # Markdown generated from actual counts; escape untrusted content via JSON literal text in report only.
    lines=['# CPP2IL weekly operations report',f"Date: {r['date']}",f"Curated items in last 7 days: {r['news_items']}",f"Search Console data available: {r['search_available']}",f"Search opportunities: {len(r['opportunities'])}", 'See weekly-seo.json for source URLs, data windows, and recommendations.']
    (ROOT/'reports/weekly-seo.md').write_text('\n\n'.join(lines)+'\n',encoding='utf8', newline='\n')
    if os.getenv('GITHUB_STEP_SUMMARY'):
        with open(os.environ['GITHUB_STEP_SUMMARY'],'a', encoding='utf-8') as f:f.write('\n'+'\n\n'.join(lines)+'\n')
if __name__=='__main__':main()
