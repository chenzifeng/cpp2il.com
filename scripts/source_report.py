"""Classify observed source health; untested feeds never count as healthy."""
import datetime as dt,json,os
from collections import Counter
from site_build import ROOT,dump

def parse_time(s):
    try:return dt.datetime.fromisoformat(s.replace('Z','+00:00')).astimezone(dt.timezone.utc)
    except (ValueError,AttributeError,TypeError):return None

def report(config,health,now):
    rows=[];snapshot=parse_time(health.get('last_checked_at'));records=health.get('sources',{})
    for key in ('feeds','github_discovery','hacker_news'):
        for s in config[key]:
            name=s['name'];r=records.get(name,{});attempt=parse_time(r.get('last_attempt_at')) or snapshot
            if not s.get('enabled',True):state='disabled'
            elif not r:state='untested'
            elif not attempt or now-attempt>dt.timedelta(hours=36):state='stale'
            elif r.get('status')=='ok':state='healthy'
            elif r.get('status')=='error' and r.get('consecutive_failures',0)>=3 and now-attempt<dt.timedelta(hours=24):state='cooldown'
            elif r.get('status')=='error':state='failed'
            else:state='unknown'
            rows.append({'name':name,'type':key,'language':s.get('language','en'),'state':state,'last_attempt':attempt.isoformat() if r and attempt else None,'item_count':r.get('item_count'),'last_error':r.get('last_error','')})
    counts=dict(Counter(x['state'] for x in rows));return {'snapshot':health.get('last_checked_at'),'configured':len(rows),'counts':counts,'sources':rows}

def main():
    c=json.loads((ROOT/'seo/news-config.json').read_text(encoding='utf-8'));h=json.loads((ROOT/'seo/source-health.json').read_text(encoding='utf-8'));r=report(c,h,dt.datetime.now(dt.timezone.utc));dump(ROOT/'reports/source-status.json',r)
    text='Source snapshot (not a new live scan): '+json.dumps(r['counts'])+'; configured='+str(r['configured']);print(text)
    if os.getenv('GITHUB_STEP_SUMMARY'):
        with open(os.environ['GITHUB_STEP_SUMMARY'],'a', encoding='utf-8') as f:f.write('\n'+text+'\n')
if __name__=='__main__':main()
