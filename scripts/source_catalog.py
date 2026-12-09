"""Regenerate the source inventory without contacting publishers."""
import csv,json
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
def main():
    c=json.loads((ROOT/'seo/news-config.json').read_text(encoding='utf-8'));h=json.loads((ROOT/'seo/source-health.json').read_text(encoding='utf-8')).get('sources',{})
    with (ROOT/'config/source-catalog.csv').open('w',encoding='utf-8-sig',newline='') as f:
        w=csv.writer(f);w.writerow(['name','type','category','language','enabled','endpoint_or_query','historical_status_not_live','last_changed_at'])
        for key,kind,field in [('feeds','RSS/Atom','url'),('github_discovery','GitHub Search','query'),('hacker_news','Hacker News','list')]:
            for s in c[key]:
                r=h.get(s['name'],{});w.writerow([s['name'],kind,s.get('category',''),s.get('language','en'),s.get('enabled',True),s.get(field,s.get('list_name','')),r.get('status','pending-live-check'),r.get('last_changed_at','')])
if __name__=='__main__':main()
