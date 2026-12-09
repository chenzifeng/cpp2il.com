"""Validate rendered public tree (canonical, reciprocal language links, JSON-LD, links, manifest)."""
import argparse, hashlib, json, re
from pathlib import Path
from urllib.parse import urlsplit, unquote
import xml.etree.ElementTree as ET
from bs4 import BeautifulSoup
from site_build import ROOT,BASE,NS,XHTML,file,digest,BEIAN_URL,BEIAN_TEXT

def validate(root):
    root=root.resolve();errors=[]; ns={'s':NS,'x':XHTML}
    manifest=json.loads((root/'release.json').read_text(encoding='utf-8')); expected=manifest['files']; actual={p.relative_to(root).as_posix():hashlib.sha256(p.read_bytes()).hexdigest() for p in root.rglob('*') if p.is_file() and p.name!='release.json'}
    if expected!=actual or manifest['id']!=digest(json.dumps(expected,sort_keys=True)):errors.append('Release manifest mismatch')
    if any(p.startswith(('.github/','seo/','scripts/','locales/','config/','reports/','tests/')) for p in actual):errors.append('Private source file in release')
    core={}
    for n in ET.parse(root/'sitemap.xml').findall('s:url',ns):
        u=n.findtext('s:loc',namespaces=ns);core[u]={e.attrib['hreflang']:e.attrib['href'] for e in n.findall('x:link',ns)}
    news={n.findtext('s:loc',namespaces=ns):{e.attrib['hreflang']:e.attrib['href'] for e in n.findall('x:link',ns)} for n in ET.parse(root/'public/sitemap-news.xml').findall('s:url',ns)}
    def check(ok,msg):
        if not ok:errors.append(msg)
    def local(href):
        p=urlsplit(href)
        if p.netloc and p.netloc!='cpp2il.com':return None
        if not p.path.startswith('/'):return None
        d=file(root,unquote(p.path));return d if d.resolve().is_relative_to(root) else root/'INVALID'
    check(all(not links for links in news.values()),'News must not publish translated alternates')
    check(all(urlsplit(u).path.count('/')<=3 for u in news),'Translated news paths must not be indexed')
    for u in sorted(set(core)|set(news)):
        p=local(u);check(p is not None and p.is_file(),f'Missing sitemap URL {u}')
        if not p or not p.is_file():continue
        s=BeautifulSoup(p.read_text(encoding='utf-8'),'html.parser');check(bool(s.html and s.html.get('lang')),f'No language: {u}');check(bool(s.title and s.title.get_text(strip=True)),f'No title {u}');check(len(s.find_all('h1'))==1,f'H1 count {u}')
        badges=s.select('a[href="'+BEIAN_URL+'"]')
        check(len(badges)==1 and badges[0].get_text(strip=True)==BEIAN_TEXT and bool(badges[0].select_one('img[src="/beian.png"][width="12"]')),f'Police registration badge {u}')
        can=s.select('link[rel=canonical]');check([a.get('href') for a in can]==[u],f'Canonical {u}')
        check(bool(s.select_one('meta[name=description][content]')),f'Description {u}')
        if u in core:
            check(bool(s.select_one('script[src="/assets/language-detect.js"]')),f'Language detection missing {u}')
            for a in s.select('.v4-language-picker a'):check(bool(a.get('data-site-locale')),f'Language selection metadata missing {u}')
            alt={a['hreflang']:a.get('href') for a in s.select('link[hreflang]')};check(alt==core[u],f'Sitemap hreflang mismatch {u}')
            check(alt.get(s.html.get('lang'))==u and 'x-default' in alt,f'Hreflang self/default {u}')
            for c,v in alt.items():check(v in core and core.get(v)==alt,f'Nonreciprocal {u}: {v}')
            check(bool(s.select_one('meta[name=keywords][content]')),f'Keywords {u}')
        if u in news:
            check(not s.select('link[hreflang]'),f'News language alternate not allowed {u}')
        if u in news and news[u]:
            alt={a['hreflang']:a.get('href') for a in s.select('link[hreflang]')}
            check(alt==news[u],f'News hreflang mismatch {u}')
            check(alt.get(s.html.get('lang'))==u,f'News hreflang self {u}')
            for c,v in alt.items():check(v in news and news.get(v)==alt,f'Nonreciprocal news hreflang {u}: {v}')
        for tag in s.find_all('script',type='application/ld+json'):
            try:json.loads(tag.string or '')
            except ValueError:errors.append(f'Invalid JSON-LD {u}')
        for tag in s.select('a[href],link[href],img[src],script[src]'):
            href=tag.get('href') or tag.get('src');d=local(href) if href else None
            if d is not None:check(d.is_file(),f'Broken internal link {u}: {href}')
            if href:check(not href.strip().lower().startswith('javascript:'),f'Unsafe link {u}')
    if errors:raise SystemExit('\n'.join(errors[:80])+f'\n{len(errors)} validation errors')
    print(f'PASS: {len(core)} core URLs, {len(news)} news URLs, {len(actual)} manifest files; canonical, hreflang, JSON-LD and internal links.')
    return {'core_urls':len(core),'news_urls':len(news),'files':len(actual)}
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--root',type=Path,default=ROOT/'dist');a=p.parse_args();validate(a.root)
