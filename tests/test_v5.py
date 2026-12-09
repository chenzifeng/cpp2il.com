import sys,unittest,tempfile,threading,concurrent.futures as cf,json,datetime as dt
from pathlib import Path
from unittest.mock import patch
from types import SimpleNamespace
from bs4 import BeautifulSoup
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
from source_audit import inspect,public_url,audit
from site_build import ensure_beian,BEIAN_URL,BEIAN_TEXT,ROOT

class V5Tests(unittest.TestCase):
    def test_badge_existing_idempotent(self):
        s=BeautifulSoup(f'<html><body><footer><a href="{BEIAN_URL}">translated</a></footer></body></html>','html.parser')
        ensure_beian(s);first=str(s);ensure_beian(s);self.assertEqual(first,str(s));a=s.select_one('footer a');self.assertEqual(a.get_text(),BEIAN_TEXT);self.assertEqual(a.img['src'],'/beian.png');self.assertEqual(a.img['width'],'12');self.assertEqual(a['target'],'_blank')
    def test_badge_missing_footer(self):
        s=BeautifulSoup('<html><body><main>News</main></body></html>','html.parser');ensure_beian(s);self.assertEqual(s.select_one('footer a')['href'],BEIAN_URL)
    def test_source_audit_rejects_html(self):
        job=('rss',SimpleNamespace(name='sample',enabled=True),'https://example.org/rss')
        r=inspect(job,None,dt.datetime.now(dt.timezone.utc),lambda *a:b'<html>Not feed</html>');self.assertEqual(r['status'],'invalid_response')
    def test_source_audit_valid_feed(self):
        job=('rss',SimpleNamespace(name='sample',enabled=True),'https://example.org/rss')
        mod=SimpleNamespace(parse_feed=lambda *a:[object()]);r=inspect(job,mod,dt.datetime.now(dt.timezone.utc),lambda *a:b'<rss><channel/></rss>');self.assertEqual(r['status'],'healthy');self.assertEqual(r['items'],1)
    def test_private_source_addresses_blocked(self):
        with self.assertRaises(ValueError):public_url('http://127.0.0.1/secret')
    def test_audit_network_failure_never_marks_removal(self):
        config=json.loads((ROOT/'seo/news-config.json').read_text(encoding='utf-8'));
        def client(*a):raise OSError('network')
        r=audit(config,{},workers=2,limit=3,client=client);self.assertEqual(r['completed'],3);self.assertEqual(r['counts'],{'network_error':3});self.assertFalse(r['complete']);self.assertFalse(any(x['review_candidate'] for x in r['sources']))
if __name__=='__main__':unittest.main()
