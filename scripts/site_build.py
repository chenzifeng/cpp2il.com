"""Static multilingual compiler. Existing V3 pages are source templates; no JS translation dependency."""
import hashlib, json, re, shutil, sys, os, tempfile
from pathlib import Path
from functools import lru_cache
from urllib.parse import urlsplit
import xml.etree.ElementTree as ET
from bs4 import BeautifulSoup, NavigableString, Comment, Doctype
ROOT=Path(__file__).resolve().parents[1]
BASE='https://cpp2il.com'; NS='http://www.sitemaps.org/schemas/sitemap/0.9'; XHTML='http://www.w3.org/1999/xhtml'
ET.register_namespace('',NS); ET.register_namespace('xhtml',XHTML)
LANGS=json.loads((ROOT/'config/languages.json').read_text(encoding='utf-8')); BY={x['code']:x for x in LANGS}
CORE=['/','/qa.html']+['/features/'+s for s in ('','il2cpp/','metadata/','apk/','webgl/','native/','security-audit/')]+['/demo/'+s for s in ('','platform-intro/','product-demo/')]+['/legal/'+s for s in ('','acceptable-use/','intellectual-property/','limitations/','privacy/','terms/')]
NONLEGAL=[p for p in CORE if not p.startswith('/legal/')]
TR=re.compile(r"tr\('([^']*)','([^']*)'\)")
I18N=re.compile(r'const I18N = (\{.*?\});',re.S)
TEXTATTR={'title','alt','aria-label','placeholder'}
METAS={'description','keywords','og:title','og:description','og:image:alt','twitter:title','twitter:description'}
SCHEMA_TEXT={'description','headline','text','name','caption','transcript'}
def url(code,path):return ('/'+BY[code]['prefix'] if BY[code]['prefix'] else '')+path
def file(root,path):return root/(path.lstrip('/')+('index.html' if path.endswith('/') else ''))
def digest(s):return hashlib.sha256(s.encode()).hexdigest()
def dump(path,obj):
    """Atomic cache/report updates; a failed batch must not corrupt earlier work."""
    path.parent.mkdir(parents=True,exist_ok=True)
    temp=None
    try:
        with tempfile.NamedTemporaryFile(mode='w',encoding='utf-8',newline='\n',dir=path.parent,delete=False) as f:
            temp=Path(f.name)
            f.write(json.dumps(obj,ensure_ascii=False,indent=2,sort_keys=True)+'\n')
        os.replace(temp,path)
    finally:
        if temp is not None:temp.unlink(missing_ok=True)
def jsjson(x):return json.dumps(x,ensure_ascii=False).replace('<','\\u003c').replace('\u2028','\\u2028').replace('\u2029','\\u2029')
def translatable(s):return bool(s.strip() and re.search(r'[^\W\d_]',s,re.UNICODE)) and not s.strip().startswith(('https://','http://'))
def transform(raw,source,fn,target=None,legal_code=None):
    """Translate only text nodes, attributes and known JS strings; never translate code/URLs."""
    soup=BeautifulSoup(raw,'html.parser')
    if target:
        for a in soup.select('a[href]'):
            if a.get_text(strip=True) in {'English','中文','中','EN'} and a.get('href','').startswith('/'):
                a.decompose()
    def apply(s):return fn(str(s)) if translatable(str(s)) else str(s)
    def schema(x):
        if isinstance(x,list):return [schema(v) for v in x]
        if isinstance(x,dict):return {k:apply(v) if k in SCHEMA_TEXT and isinstance(v,str) else (target if target and k=='inLanguage' else schema(v)) for k,v in x.items()}
        return x
    for node in list(soup.find_all(string=True)):
        if isinstance(node,(Comment,Doctype)) or node.parent.name in {'script','style','code','pre','noscript'} or node.find_parent(['code','pre']):continue
        if translatable(str(node)):node.replace_with(apply(node))
    for tag in soup.find_all(True):
        for a in TEXTATTR:
            if isinstance(tag.get(a),str):tag[a]=apply(tag[a])
        if tag.name=='meta' and (tag.get('name') or tag.get('property')) in METAS and tag.get('content'):tag['content']=apply(tag['content'])
    for tag in soup.find_all('script'):
        text=tag.string or ''
        if tag.get('type')=='application/ld+json':tag.string=jsjson(schema(json.loads(text)));continue
        m=I18N.search(text)
        if not m:continue
        d=json.loads(m[1]); d[source]={k:apply(v) for k,v in d[source].items()}; text=text[:m.start(1)]+jsjson(d)+text[m.end(1):]
        # Source language stays the workbench/video backend; rendered document locale is independent.
        trmap={b if source=='en' else a:apply(b if source=='en' else a) for a,b in TR.findall(text)}
        watch=apply('Watch on original platform ↗' if source=='en' else '在原视频平台观看 ↗')
        if target:
            text=text.replace("const tr = (zh,en) => wb.lang==='en'?en:zh;",f"const tr = (zh,en) => ({jsjson(trmap)})[wb.lang==='en'?en:zh] || (wb.lang==='en'?en:zh);")
            sample=apply('Sample' if source=='en' else '示例')
            text=text.replace('meta:"WebAssembly · Sample"','meta:'+jsjson('WebAssembly · '+sample)).replace('meta:"Mach-O · Sample"','meta:'+jsjson('Mach-O · '+sample))
            text=text.replace('function detectUserLang() { return document.documentElement.lang; }',f'function detectUserLang() {{ return {jsjson(source)}; }}')
            text=text.replace('document.documentElement.lang = current;',f'document.documentElement.lang = {jsjson(target)};').replace('document.documentElement.dataset.lang = current;',f'document.documentElement.dataset.lang = {jsjson(target)};')
            text=text.replace('setMeta("og:locale", current === "en" ? "en_US" : "zh_CN", "property");','')
            text=text.replace('link.textContent = en ? "Watch on original platform ↗" : "在原视频平台观看 ↗";',f'link.textContent = {jsjson(watch)};')
            # Replace legal modal triggers with links to actual localized legal documents.
            for btn in soup.select('[data-open-modal]'):
                btn['data-v4-legal']=btn['data-open-modal'];del btn['data-open-modal']
            legal_urls={k:url(legal_code or target,v) for k,v in {'compliance':'/legal/acceptable-use/','terms':'/legal/terms/','privacy':'/legal/privacy/'}.items()}
            text+='\n document.querySelectorAll("[data-v4-legal]").forEach(b=>b.addEventListener("click",()=>location.href=('+jsjson(legal_urls)+')[b.dataset.v4Legal] || '+jsjson(url(legal_code or target,'/legal/'))+'));'
        tag.string=text
    return soup

@lru_cache(maxsize=2)
def source_keys(source):
    """Readable English keys map to exact source text, including Chinese originals."""
    manifest=json.loads((ROOT/'locales'/f'source-{source}.json').read_text(encoding='utf-8'))
    if not isinstance(manifest,dict) or any(not isinstance(k,str) or not isinstance(v,str) or not re.search(r'[A-Za-z]',k) for k,v in manifest.items()):
        raise ValueError(f'Invalid English source inventory: {source}')
    reverse={v:k for k,v in manifest.items()}
    if len(reverse)!=len(manifest):raise ValueError(f'Duplicate source text in inventory: {source}')
    return reverse

def source_key(source,text):
    try:return source_keys(source)[text]
    except KeyError:raise ValueError(f'Source text changed or missing in source-{source}.json: {text[:100]!r}') from None

def inputs(source,paths):
    units={}
    def collect(s):units[source_key(source,s)]=s;return s
    for path in paths:transform(file(ROOT,url(source,path)).read_text(encoding='utf-8'),source,collect)
    return units

def cache(code):
    p=ROOT/'locales'/f'{code}.json';return json.loads(p.read_text(encoding='utf-8')) if p.exists() else {'translations':{},'approved':None}
def fingerprint(units,translations):return digest(json.dumps({k:[units[k],translations.get(k)] for k in sorted(units)},ensure_ascii=False,sort_keys=True))
def is_ready(code,paths=CORE):
    if code in ('en','zh-CN'):return True
    c=cache(code)
    if not c.get('approved'):return False
    units=inputs(BY[code]['source'],paths);t=c['translations'];return all(isinstance(t.get(k),str) and t[k].strip() for k in units) and c.get('approved')==fingerprint(units,t)
def bundled_nonlegal_ready(code):
    """A shipped source translation is not a fabricated external AI review receipt."""
    if code in ('en','zh-CN'):return False
    d=cache(code);t=d['translations']
    if not d.get('bundled_nonlegal'):return False
    u=inputs(BY[code]['source'],NONLEGAL)
    if d['bundled_nonlegal']!=fingerprint(u,t):return False
    from localize import check
    try:
        return all(bool(check(src,t.get(k))) for k,src in u.items())
    except ValueError:return False

def nonlegal_ready(code):
    return is_ready(code) or bundled_nonlegal_ready(code)

def path_of(href,source):
    p=urlsplit(href); path=p.path
    if p.scheme and p.netloc!='cpp2il.com':return None
    if not path.startswith('/'):return None
    prefix=BY[source]['prefix']; plain=path[len(prefix)+1:] if prefix and path.startswith('/'+prefix+'/') else path
    return (plain,p.fragment,p.query) if plain in CORE else None

def decorate(soup,code,path,variants):
    active=variants[path]
    canonical=BASE+url(code,path); soup.html['lang']=code;soup.html['dir']=BY[code]['direction']
    for tag in soup.find_all('link'):
        if tag.get('rel')==['canonical'] or tag.get('hreflang'):tag.decompose()
    def link(rel,href,**kw):soup.head.append(soup.new_tag('link',rel=rel,href=href,**kw))
    link('canonical',canonical)
    for c in active:link('alternate',BASE+url(c,path),hreflang=c)
    link('alternate',BASE+path,hreflang='x-default')
    for tag in soup.select('meta[property="og:url"]'):tag['content']=canonical
    for tag in soup.select('meta[property="og:locale"]'):tag['content']=code.replace('-','_')
    for tag in soup.select('meta[property="og:locale:alternate"]'):tag.decompose()
    for tag in soup.find_all('script',type='application/ld+json'):
        obj=json.loads(tag.string or '{}')
        def fix(x):
            if isinstance(x,list):return [fix(v) for v in x]
            if isinstance(x,dict):return {k:(canonical if k=='url' and v in {BASE+url('en',path),BASE+path} and x.get('@type') not in ['Organization','WebSite'] else code if k=='inLanguage' else fix(v)) for k,v in x.items()}
            return x
        tag.string=jsjson(fix(obj))
    for old in soup.select('.lang-switch,.v4-language-picker'):old.decompose()
    for a in soup.find_all('a',hreflang=True):a.decompose()
    for a in soup.select('a[href]'):
        if a.get_text(strip=True) in {'English','中文','中','EN'} and a.get('href','').startswith('/'):
            a.decompose()
    if code not in ('en','zh-CN'):
        source=BY[code]['source']
        for a in soup.find_all('a',href=True):
            info=path_of(a['href'],source)
            if info:
                p,frag,q=info;dest_code=code if code in variants[p] else source;a['href']=url(dest_code,p)+('?' + q if q else '')+('#'+frag if frag else '')
    # Remove any source-template picker in favor of the server-rendered selector.
    for old in soup.select('.lang-switch,.v4-language-picker'):old.decompose()
    # Shared accessible selector uses crawlable links, with root-only browser language detection.
    picker=soup.new_tag('details',attrs={'class':'v4-language-picker'}); summary=soup.new_tag('summary');summary.string='🌐 '+BY[code]['name'];picker.append(summary)
    options=soup.new_tag('div');picker.append(options)
    for c in active:
        a=soup.new_tag('a',href=url(c,path)+('?lang=zh-CN' if c=='zh-CN' and path=='/' else ''),hreflang=c,lang=c);a['data-site-locale']=c;a.string=BY[c]['name'];
        if c==code:a['aria-current']='page'
        options.append(a)
    if code not in variants['/legal/'] and code!='zh-TW':
        note=soup.new_tag('aside',attrs={'class':'v4-locale-note'}); a=soup.new_tag('a',href=url(BY[code]['source'],'/legal/'),lang=BY[code]['source']);a.string=({'ja':'法律・ポリシーの原文（英語）','es':'Avisos legales y políticas (original en inglés)'}.get(code,'Legal / '+BY[BY[code]['source']]['name']));note.append(a);soup.body.append(note)
    if code=='zh-TW' and code not in variants['/legal/']:
        note=soup.new_tag('aside',attrs={'class':'v4-locale-note'});note.string='繁體中文為簡體中文轉換版本；法律與政策請參閱簡體中文原文。';soup.body.append(note)
    holder=soup.select_one('header nav') or soup.select_one('header') or soup.select_one('nav') or soup.body;holder.append(picker)
    if not soup.select_one('link[href="/assets/languages.css"]'):link('stylesheet','/assets/languages.css')
    script=soup.new_tag('script',src='/assets/language-detect.js',defer=True);soup.head.append(script)
    return soup

BEIAN_URL='https://beian.mps.gov.cn/#/query/webSearch?code=44011102485470'
BEIAN_TEXT='粤公网安备44011102485470号'

def ensure_beian(soup):
    """Use the supplied badge on every public content page; preserve the registration label."""
    links=soup.select('a[href="'+BEIAN_URL+'"]')
    if links:
        a=links[0]
        for duplicate in links[1:]:duplicate.decompose()
    else:
        footer=soup.select_one('footer')
        if footer is None:
            footer=soup.new_tag('footer');footer['style']='padding:12px;text-align:center;font-size:12px';soup.body.append(footer)
        a=soup.new_tag('a',href=BEIAN_URL);footer.append(' ');footer.append(a)
    a['target']='_blank';a['rel']='noopener noreferrer';a.clear()
    img=soup.new_tag('img',src='/beian.png',width='12',height='13',alt='')
    img['style']='vertical-align:middle;margin-inline-end:4px';a.append(img);a.append(BEIAN_TEXT)
    return soup


def build(out):
    if out.resolve() != (ROOT/'dist').resolve() and out.resolve()!= (ROOT/'.dist-tmp').resolve():raise ValueError('Only dist or .dist-tmp is allowed')
    active=[c for c in BY if is_ready(c)]
    stale=[c for c in BY if c not in active and cache(c).get("approved")]
    if stale:raise ValueError("Previously approved translations need review before release: "+", ".join(stale))
    variants={p:list(active) for p in CORE}
    # The bundled Traditional Chinese script-conversion seed covers nonlegal pages only.
    c=cache('zh-TW'); units=inputs('zh-CN',NONLEGAL)
    if 'zh-TW' not in active and c.get('converted_nonlegal') and c.get('converted_nonlegal')!=fingerprint(units,c['translations']):
        raise ValueError('Traditional Chinese nonlegal conversion is stale; regenerate and review before release')
    if 'zh-TW' not in active and all(c['translations'].get(k) for k in units) and c.get('converted_nonlegal')==fingerprint(units,c['translations']):
        for p in NONLEGAL:variants[p].append('zh-TW')
    # Source-owned nonlegal locale packs only; legal pages require explicit approval.
    for c in BY:
        if c in active:continue
        ready=bundled_nonlegal_ready(c)
        if cache(c).get('bundled_nonlegal') and not bundled_nonlegal_ready(c):
            raise ValueError('Bundled translation changed; review the source-owned locale before release: '+c)
        if ready:
            for p in NONLEGAL:
                if c not in variants[p]:variants[p].append(c)
    active=list(dict.fromkeys(c for p in CORE for c in variants[p])); tmp=ROOT/'.dist-tmp' 
    if tmp.exists():shutil.rmtree(tmp)
    tmp.mkdir()
    for name in ['assets','public']:
        shutil.copytree(ROOT/name,tmp/name,ignore=shutil.ignore_patterns('*.py','*.json','*.md','__pycache__'))
    for p in ROOT.iterdir():
        if p.is_file() and (p.suffix in {'.png','.svg','.ico'} or p.name in {'robots.txt','BingSiteAuth.xml','sogousiteverification.txt','cFHXGQBpLW.txt'} or re.fullmatch(r'[a-fA-F0-9]{32}\.txt',p.name) or re.fullmatch(r'baidu_verify_[A-Za-z0-9_-]+\.html',p.name)):
            shutil.copy2(p,tmp/p.name)
    # Repair historical pre-/public news URLs without changing archive content or names.
    for f in (tmp/'public'/'news').glob('*.html'):
        raw=f.read_text(encoding='utf-8').replace('https://www.cpp2il.com','https://cpp2il.com')
        raw=re.sub(r'(?:(https://cpp2il\.com)|(?<=[\"\']))/news(?=/|\.xml)',lambda m:(m.group(1) or '')+'/public/news',raw)
        f.write_text(raw,encoding='utf-8', newline='\n')
    (tmp/'_redirects').write_text('/news /public/news/ 301\n/news/* /public/news/:splat 301\n/news.xml /public/news.xml 301\n/sitemap-news.xml /public/sitemap-news.xml 301\n',encoding='utf-8', newline='\n')
    (tmp/'_headers').write_text('/*\n  X-Content-Type-Options: nosniff\n  Referrer-Policy: strict-origin-when-cross-origin\n  Permissions-Policy: camera=(), microphone=(), geolocation=()\n/release.json\n  Cache-Control: no-cache\n',encoding='utf-8', newline='\n')
    from news_archive import build_news
    build_news(tmp,active)
    for c in active:
        source=c if c in ('en','zh-CN') else BY[c]['source']; t=cache(c)['translations'] if c!=source else {}
        for p in CORE:
            if c not in variants[p]:continue
            raw=file(ROOT,url(source,p)).read_text(encoding='utf-8')
            soup=BeautifulSoup(raw,'html.parser') if c==source else transform(raw,source,lambda s:t[source_key(source,s)],c,c if c in variants['/legal/'] else source)
            dest=file(tmp,url(c,p));dest.parent.mkdir(parents=True,exist_ok=True)
            soup=decorate(soup,c,p,variants)
            dest.write_text(str(soup),encoding='utf-8', newline='\n')
    # The common footer is applied after translations to keep the registration immutable.
    for page in sorted(tmp.rglob('*.html')):
        if page.name.startswith('baidu_verify_'):continue
        soup=BeautifulSoup(page.read_text(encoding='utf8'),'html.parser')
        if soup.body and soup.html:
            ensure_beian(soup);page.write_text(str(soup),encoding='utf8', newline='\n')
    tree=ET.Element('{'+NS+'}urlset')
    for p in CORE:
        for c in variants[p]:
            e=ET.SubElement(tree,'{'+NS+'}url');ET.SubElement(e,'{'+NS+'}loc').text=BASE+url(c,p)
            for other in variants[p]+['x-default']:
                ET.SubElement(e,'{'+XHTML+'}link',{'rel':'alternate','hreflang':other,'href':BASE+url(other if other!='x-default' else 'zh-CN',p)})
    ET.ElementTree(tree).write(tmp/'sitemap.xml',encoding='utf-8',xml_declaration=True)
    # Manifest excludes itself. Identical site bytes yield identical publication ID.
    manifest={str(p.relative_to(tmp)).replace('\\','/'):hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted(tmp.rglob('*')) if p.is_file()}
    dump(tmp/'release.json',{'id':digest(json.dumps(manifest,sort_keys=True)),'languages':active,'core_page_count':sum(map(len,variants.values())),'files':manifest})
    if out==tmp:return active
    if out.exists():shutil.rmtree(out)
    tmp.rename(out);print(f'Built {len(active)} published languages, {sum(map(len,variants.values()))} core pages, {len(manifest)} files');return active
if __name__=='__main__':
    build(ROOT/'dist')
    from sync_root_locales import sync
    published=sync(ROOT)
    print(f'Published {len(published)} locale directories to the repository root preview')
