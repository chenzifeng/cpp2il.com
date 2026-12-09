"""Real online release verification, IndexNow and optional Google Search Console operations."""
import argparse, datetime as dt, json, os, re, time, urllib.error, urllib.parse, urllib.request, xml.etree.ElementTree as ET
from pathlib import Path
from site_build import ROOT,BASE,NS,dump

def request(url,data=None,token=None,method=None):
    headers={'User-Agent':'CPP2IL-SiteOps/4.0 (+https://cpp2il.com)','Accept':'application/json, application/xml, */*'}
    if data is not None:headers['Content-Type']='application/json';data=json.dumps(data).encode()
    if token:headers['Authorization']='Bearer '+token
    req=urllib.request.Request(url,data=data,headers=headers,method=method)
    with urllib.request.urlopen(req,timeout=25) as r:return r.status,r.read(8_000_000)
def remote_manifest():
    try:return json.loads(request(BASE+'/release.json?check='+str(time.time_ns()))[1])
    except urllib.error.HTTPError as e:
        if e.code==404:return None
        raise
    except (ValueError,UnicodeDecodeError):return None

def check():
    local=json.loads((ROOT/'dist/release.json').read_text(encoding='utf-8'));remote=remote_manifest();changed=not remote or remote.get('id')!=local['id']
    dump(ROOT/'reports/previous-release.json',remote or {})
    print('changed='+str(changed).lower())
    if os.getenv('GITHUB_OUTPUT'):
        with open(os.environ['GITHUB_OUTPUT'],'a', encoding='utf-8') as f:
            old_id=(remote or {}).get('id','');old_id=old_id if isinstance(old_id,str) and re.fullmatch(r'[a-f0-9]{64}',old_id) else 'none'
            f.write('changed='+str(changed).lower()+'\nrelease_id='+local['id']+'\nprevious_id='+old_id+'\n')

def verify():
    expected=json.loads((ROOT/'dist/release.json').read_text(encoding='utf-8'))['id']
    for i in range(12):
        try:
            if (remote_manifest() or {}).get('id')==expected:
                for path in ('/','/en/','/sitemap.xml','/public/sitemap-news.xml','/robots.txt'):
                    status,data=request(BASE+path);assert status==200 and data,path
                print('Production release verified:',expected);return
        except (OSError,ValueError,AssertionError):pass
        time.sleep(10)
    raise SystemExit('Production release not verified; do not submit search URLs. Check Cloudflare deployment and cache.')

def sitemap_urls(root):
    ns={'s':NS};return {e.text for p in ('sitemap.xml','public/sitemap-news.xml') for e in ET.parse(root/p).findall('s:url/s:loc',ns)}
def google_token():
    credentials=os.getenv('GSC_SERVICE_ACCOUNT_JSON')
    if not credentials:return None
    import google.auth.transport.requests
    from google.oauth2.service_account import Credentials
    cred=Credentials.from_service_account_info(json.loads(credentials),scopes=['https://www.googleapis.com/auth/webmasters']);cred.refresh(google.auth.transport.requests.Request());return cred.token

def submit(retry=False,skip_indexnow=False):
    verify();local=json.loads((ROOT/'dist/release.json').read_text(encoding='utf-8'));oldpath=ROOT/'reports/previous-release.json';old=json.loads(oldpath.read_text(encoding='utf-8')) if oldpath.exists() else {};previous=old.get('files',{})
    def path(u):
        p=urllib.parse.urlsplit(u).path;return p.lstrip('/')+('index.html' if p.endswith('/') else '')
    urls=sorted(u for u in sitemap_urls(ROOT/'dist') if retry or previous.get(path(u))!=local['files'].get(path(u)))
    key=os.getenv('INDEXNOW_KEY');location=os.getenv('INDEXNOW_KEY_LOCATION','')
    if key and not skip_indexnow:
        if not (8<=len(key)<=128 and all(c.isalnum() or c=='-' for c in key)):raise ValueError('Invalid IndexNow key')
        location=location or BASE+'/'+key+'.txt'
        if urllib.parse.urlsplit(location).netloc!=urllib.parse.urlsplit(BASE).netloc:raise ValueError('IndexNow keyLocation must be on site')
        if request(location)[1].decode().strip()!=key:raise ValueError('IndexNow verification file missing or incorrect')
        for start in range(0,len(urls),10000):
            status,_=request('https://api.indexnow.org/indexnow',{'host':'cpp2il.com','key':key,'keyLocation':location,'urlList':urls[start:start+10000]});print('IndexNow accepted',status,len(urls[start:start+10000]))
    elif skip_indexnow:print('IndexNow already notified for this release')
    else:print('IndexNow disabled: configure INDEXNOW_KEY and matching public verification file')
    token=google_token();prop=os.getenv('GSC_PROPERTY','sc-domain:cpp2il.com')
    if token:
        for name in ('/sitemap.xml','/public/sitemap-news.xml'):
            endpoint='https://www.googleapis.com/webmasters/v3/sites/'+urllib.parse.quote(prop,safe='')+'/sitemaps/'+urllib.parse.quote(BASE+name,safe='');print('Search Console sitemap status',request(endpoint,token=token,method='PUT')[0])
    else:print('Search Console submission disabled: configure GSC_SERVICE_ACCOUNT_JSON')
    if key and not skip_indexnow:dump(ROOT/'reports/indexnow-receipt.json',{'release_id':local['id'],'submitted':len(urls)})

def analytics():
    token=google_token()
    if not token:raise SystemExit('Set GSC_SERVICE_ACCOUNT_JSON and grant property access; no sample metrics generated')
    end=dt.date.today()-dt.timedelta(days=3);start=end-dt.timedelta(days=27);prop=os.getenv('GSC_PROPERTY','sc-domain:cpp2il.com');endpoint='https://www.googleapis.com/webmasters/v3/sites/'+urllib.parse.quote(prop,safe='')+'/searchAnalytics/query'
    report={'start':str(start),'end':str(end),'property':prop,'dimensions':{}}
    for dims in (['query'],['page'],['country'],['date'],['query','page']):
        rows=[]
        for offset in range(0,50000,25000):
            _,body=request(endpoint,{'startDate':str(start),'endDate':str(end),'dimensions':dims,'rowLimit':25000,'startRow':offset,'dataState':'final'},token)
            part=json.loads(body).get('rows',[]);rows+=part
            if len(part)<25000:break
        report['dimensions']['_'.join(dims)]=rows
    report['high_impression_low_ctr']=[r for r in report['dimensions']['query'] if r.get('impressions',0)>=100 and r.get('ctr',1)<.02][:100]
    dump(ROOT/'reports/search-console.json',report);print('Real Search Console data saved; results may be sampled or truncated by API.')

def health():
    failures=[]
    for path in ('/','/en/','/sitemap.xml','/public/news/','/public/sitemap-news.xml','/robots.txt','/release.json'):
        try:
            status,body=request(BASE+path)
            if status!=200 or not body:failures.append(path)
        except (OSError,ValueError) as e:failures.append(path+' '+type(e).__name__)
    print('Online health failures:',failures)
    if failures:raise SystemExit(1)
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('command',choices=['check','verify','submit','analytics','health']);p.add_argument('--retry-indexnow',action='store_true');p.add_argument('--skip-indexnow',action='store_true');a=p.parse_args();submit(a.retry_indexnow,a.skip_indexnow) if a.command=='submit' else globals()[a.command]()
