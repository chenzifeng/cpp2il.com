"""Read-only language inventory. No translation API is used."""
import argparse,json
from site_build import BY,CORE,NONLEGAL,inputs,cache,is_ready,bundled_nonlegal_ready,fingerprint

def status():
    rows=[]
    for c,meta in BY.items():
        source=c in ('en','zh-CN'); u=inputs(c if source else meta['source'],CORE); d=cache(c); t=d['translations']
        nonlegal=inputs(c if source else meta['source'],NONLEGAL)
        ready=source or is_ready(c) or bundled_nonlegal_ready(c) or (c=='zh-TW' and all(t.get(k) for k in nonlegal) and d.get('converted_nonlegal')==fingerprint(nonlegal,t))
        rows.append({'locale':c,'translated':len(u) if source else sum(bool(t.get(k)) for k in u),'total':len(u),'nonlegal_published':ready,'legal_approved':is_ready(c)})
    return rows
if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--mode',choices=['status'],default='status');p.parse_args();print(json.dumps(status(),ensure_ascii=False,indent=2))
