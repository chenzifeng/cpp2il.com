"""Live, read-only source validation; no news publication or AI calls."""
import argparse, concurrent.futures as cf, datetime as dt, importlib.util, ipaddress, json, os, socket, sys, threading, time
import urllib.error, urllib.parse, urllib.request, xml.etree.ElementTree as ET
from collections import Counter
from site_build import ROOT,dump


def generator():
    spec=importlib.util.spec_from_file_location('source_audit_generator',ROOT/'.github/actions/seo-news/generate.py')
    mod=importlib.util.module_from_spec(spec);sys.modules[spec.name]=mod;spec.loader.exec_module(mod);return mod


def public_url(url):
    p=urllib.parse.urlsplit(url)
    if p.scheme not in ('http','https') or not p.hostname or p.username or p.password or p.port not in (None,80,443):raise ValueError('Not a public web endpoint')
    # Guard obvious private and local destinations, including redirects. Config remains trusted repository data.
    addresses=socket.getaddrinfo(p.hostname,p.port or (443 if p.scheme=='https' else 80),type=socket.SOCK_STREAM)
    if not addresses or any(not ipaddress.ip_address(a[4][0]).is_global for a in addresses):raise ValueError('Non-public address')
    return p


class PublicRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self,req,fp,code,msg,headers,newurl):
        old=urllib.parse.urlsplit(req.full_url);new=public_url(newurl)
        if old.scheme=='https' and new.scheme!='https':raise ValueError('HTTPS downgrade')
        r=super().redirect_request(req,fp,code,msg,headers,newurl)
        if r and (old.scheme,old.netloc)!=(new.scheme,new.netloc):r.remove_header('Authorization');r.remove_header('Cookie')
        return r


def fetch(url,token=None,timeout=12):
    p=public_url(url);headers={'User-Agent':'CPP2IL-SourceAudit/5.0 (+https://cpp2il.com)','Accept':'application/atom+xml, application/rss+xml, application/xml, application/json, */*;q=0.1','Accept-Encoding':'identity'}
    if token and p.scheme=='https' and p.hostname=='api.github.com':headers.update(Authorization='Bearer '+token)
    req=urllib.request.Request(url,headers=headers)
    with urllib.request.build_opener(PublicRedirect()).open(req,timeout=timeout) as response:
        raw=response.read(2_000_001)
        if len(raw)>2_000_000:raise ValueError('Response too large')
        return raw


def jobs(config,mod,now):
    _,feeds,gh,hn=mod.validate_config(config)
    for s in feeds:yield 'rss',s,s.url
    for s in gh:yield 'github',s,mod.github_search_url(s,now)
    for s in hn:yield 'hacker_news',s,f'https://hacker-news.firebaseio.com/v0/{s.list_name}.json'


def inspect(job,mod,now,client=fetch,token=None):
    kind,s,url=job;row={'name':s.name,'type':kind,'url':url,'status':'disabled' if not s.enabled else 'unknown','items':None};start=time.monotonic()
    if not s.enabled:return row
    try:
        raw=client(url,token if kind=='github' else None)
        if kind=='rss':
            root=ET.fromstring(raw);tag=root.tag.rsplit('}',1)[-1].lower()
            if tag not in ('rss','feed','rdf'):raise ValueError('Not RSS or Atom')
            parsed=mod.parse_feed(raw,s,now);row['items']=len(parsed)
        elif kind=='github':
            obj=json.loads(raw);parsed=mod.parse_github_search_result(obj,s,now);row['items']=len(parsed)
        else:
            obj=json.loads(raw)
            if not isinstance(obj,list) or any(type(x) is not int or x<=0 for x in obj):raise ValueError('Not a Hacker News ID list')
            row['items']=len(obj)
        row['status']='healthy' if row['items'] else 'empty'
    except urllib.error.HTTPError as e:
        row.update(status='rate_limited' if e.code==429 or (e.code==403 and e.headers and e.headers.get('X-RateLimit-Remaining')=='0') else 'http_error',http_status=e.code)
    except (OSError,TimeoutError) as e:row.update(status='network_error',error=type(e).__name__)
    except (ValueError,TypeError,KeyError,ET.ParseError,OverflowError) as e:row.update(status='invalid_response',error=type(e).__name__)
    row['elapsed_ms']=round((time.monotonic()-start)*1000);return row


def audit(config,history,workers=12,limit=None,client=fetch,checkpoint=None):
    if not 1<=workers<=20:raise ValueError('Invalid worker count')
    now=dt.datetime.now(dt.timezone.utc);mod=generator();all_jobs=list(jobs(config,mod,now));selected=all_jobs[:limit] if limit is not None else all_jobs
    locks={urllib.parse.urlsplit(j[2]).hostname:threading.BoundedSemaphore(1 if j[0]=='github' else 2) for j in selected}
    token=os.getenv('GITHUB_API_TOKEN');rows=[]
    def run(j):
        with locks[urllib.parse.urlsplit(j[2]).hostname]:return inspect(j,mod,now,client,token)
    def snapshot():
        return {'checked_at':now.isoformat(),'configured':len(all_jobs),'selected':len(selected),'completed':len(rows),'not_checked':len(all_jobs)-len(rows),'counts':dict(Counter(r['status'] for r in rows)),'sources':sorted(rows,key=lambda r:r['name']),'complete':len(rows)==len(all_jobs)}
    with cf.ThreadPoolExecutor(max_workers=workers) as pool:
        for f in cf.as_completed([pool.submit(run,j) for j in selected]):
            row=f.result();old=history.get('sources',{}).get(row['name'],{})
            # A transient or shared network error must never cause automatic source removal.
            row['review_candidate']=old.get('consecutive_failures',0)>=3 and (row.get('http_status') in (404,410) or row['status']=='invalid_response')
            rows.append(row)
            if checkpoint and len(rows)%10==0:checkpoint(snapshot())
    result=snapshot()
    if checkpoint:checkpoint(result)
    return result


def main():
    p=argparse.ArgumentParser();p.add_argument('--workers',type=int,default=12);p.add_argument('--limit',type=int);a=p.parse_args()
    if a.limit is not None and a.limit<1:p.error('limit must be positive')
    config=json.loads((ROOT/'seo/news-config.json').read_text(encoding='utf-8'));history=json.loads((ROOT/'seo/source-health.json').read_text(encoding='utf-8'));path=ROOT/'reports/source-audit.json'
    r=audit(config,history,a.workers,a.limit,checkpoint=lambda obj:dump(path,obj));msg='Live source audit: '+json.dumps(r['counts'])+f"; {r['completed']}/{r['configured']} checked."
    print(msg)
    if os.getenv('GITHUB_STEP_SUMMARY'):
        with open(os.environ['GITHUB_STEP_SUMMARY'],'a',encoding='utf8') as f:f.write('\n'+msg+'\n')
    return 0 if r['counts'].get('healthy',0)+r['counts'].get('empty',0) else 2
if __name__=='__main__':raise SystemExit(main())
