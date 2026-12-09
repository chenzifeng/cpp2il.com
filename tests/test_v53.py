import datetime as dt,json,sys,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
from bs4 import BeautifulSoup
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'scripts'))
from test_generate import MODULE
from news_archive import build_news, state_pages

class OriginalNewsTests(unittest.TestCase):
    def test_native_language_feed_preserved(self):
        spec=MODULE.load_feeds([{'name':'Native','url':'https://example.org/rss','language':'ja'}])[0]
        xml='''<feed xmlns="http://www.w3.org/2005/Atom" xml:lang="ja"><entry><title>Unity の新機能</title><link href="https://example.org/a"/><updated>2026-12-09T12:00:00Z</updated><summary>日本語の原文 &amp; Unity</summary></entry><entry xml:lang="ru"><title>Обновление Unity</title><link href="https://example.org/b"/><updated>2026-12-09T12:00:00Z</updated><summary>Исходный текст</summary></entry></feed>'''
        entries=MODULE.parse_feed(xml.encode('utf8'),spec)
        self.assertEqual([(e.title,e.language) for e in entries],[('Unity の新機能','ja'),('Обновление Unity','ru')]);self.assertEqual(entries[0].summary,'日本語の原文 & Unity')
        self.assertEqual(MODULE.deserialize_entry(MODULE.serialize_entry(entries[1])).language,'ru')
        cfg=json.loads((ROOT/'seo/news-config.json').read_text(encoding='utf8'))
        page,*_=MODULE.html_page(site=cfg['site'],keywords=MODULE.load_keywords(cfg['keywords']),entries=entries,discovered=[],page_url='https://cpp2il.com/public/news/sample.html',canonical_path='/public/news/sample.html',generated_at=dt.datetime(2026,12,9,tzinfo=dt.timezone.utc))
        soup=BeautifulSoup(page,'html.parser')
        self.assertEqual([(a.get_text(),a['lang'],a['dir']) for a in soup.select('article h2 a')],[(e.title,e.language,'auto') for e in entries])
        self.assertNotIn('Исходный текст',page) # Existing link-first copyright policy.
    def test_ai_review_only(self):
        for name in ('kilo_gateway.py','kilo_probe.py','news_review.py'):
            self.assertTrue((ROOT/'scripts'/name).exists())
        for name in ('news_summary.py','news_localize.py','bootstrap.py','editorial_articles.py','editorial_drafts.py'):
            self.assertFalse((ROOT/'scripts'/name).exists())
        for path in (ROOT/'.github/workflows').glob('*.yml'):
            text=path.read_text(encoding='utf8')
            if path.name!='news.yml':
                for token in ('KILO_API_KEY','OPENAI_API_KEY','LLM7_API_KEY','AI_PROVIDERS','bootstrap.py'):
                    self.assertNotIn(token,text)
        collector=(ROOT/'.github/actions/seo-news/generate.py').read_text(encoding='utf8')
        self.assertIn('fresh_candidates = reviewer.filter(pool)',collector)
        self.assertIn('hot_selected = reviewer.filter(hot_pool)',collector)
        self.assertNotIn('multilingual_events',collector)
    def test_review_retains_original_text(self):
        from news_review import Reviewer
        spec=MODULE.load_feeds([{'name':'Native','url':'https://example.org/rss','language':'ja'}])[0]
        xml='<rss><channel><item><title>Unity の新機能</title><link>https://example.org/a</link><description>日本語の原文</description><pubDate>Wed, 09 Dec 2026 12:00:00 GMT</pubDate></item></channel></rss>'
        entry=MODULE.parse_feed(xml.encode('utf8'),spec)[0]
        def verdict(policy,data,**kwargs):
            self.assertIn('Do not translate',policy)
            self.assertEqual(data['candidates'][0]['title'],entry.title)
            self.assertEqual(data['candidates'][0]['language'],'ja')
            return {'results':[{'id':entry.entry_id,'decision':'approve','relevance':95,'quality':90,'risk':'low'}]}
        with tempfile.TemporaryDirectory() as d:
            review=Reviewer(Path(d)/'review.json',client=verdict)
            self.assertIs(review.filter([entry])[0],entry)
            self.assertEqual(entry.summary,'日本語の原文')
    def test_only_legacy_redirects_no_generated_news(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);(root/'_redirects').touch()
            self.assertEqual(build_news(root,['en','zh-CN','zh-TW','ja']),{})
            redirects=(root/'_redirects').read_text(encoding='utf8')
            self.assertIn('/public/news/zh-cn/2026-12-09.html '+state_pages()['2026-12-09']['path']+' 301',redirects)
            self.assertEqual([p.name for p in root.iterdir()],['_redirects'])
    def test_workflows_do_not_schedule_news_translation(self):
        for path in ['.github/workflows/localize.yml','.github/workflows/news.yml']:
            text=(ROOT/path).read_text(encoding='utf8')
            for token in ('news_localize.py','news_summary.py','--mode news','AUTO_APPROVE_NEWS','AUTO_NEWS_SUMMARIES'):
                self.assertNotIn(token,text)

if __name__=='__main__':unittest.main()
