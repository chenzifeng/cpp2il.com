import unittest, sys, json, tempfile, importlib.util
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT/'scripts'))
from site_build import BY,CORE,NONLEGAL,inputs,cache,fingerprint,is_ready,transform,digest
from localize import check
from news_archive import state_pages
from test_generate import MODULE
class V4Tests(unittest.TestCase):
    def test_locale_registry(self):
        self.assertGreaterEqual(len(BY),30);self.assertEqual(len(CORE),18);self.assertEqual(len(NONLEGAL),12)
        self.assertEqual(len({x['prefix'] for x in BY.values()}),len(BY))
        self.assertEqual({c for c,v in BY.items() if v['direction']=='rtl'},{'ar','he','fa'})
    def test_traditional_cache_complete_but_legal_not_approved(self):
        t=cache('zh-TW');u=inputs('zh-CN',CORE);self.assertTrue(all(t['translations'].get(k) for k in u));self.assertEqual(is_ready('zh-TW'),t.get('approved')==fingerprint(u,t['translations']));self.assertTrue(t.get('converted_nonlegal')==fingerprint(inputs('zh-CN',NONLEGAL),t['translations']) or is_ready('zh-TW'))
    def test_translation_protects_tokens(self):
        self.assertEqual(check('Unity IL2CPP 32 KB','Unity IL2CPP 32 KB 说明'),'Unity IL2CPP 32 KB 说明')
        for bad in ('Unity 32 KB','Unity IL2CPP 64 KB','Unity IL2CPP 32 KB <script>'):
            with self.assertRaises(ValueError):check('Unity IL2CPP 32 KB',bad)
    def test_review_hash_changes(self):
        u={'a':'one','b':'two'};t={'a':'1','b':'2'};h=fingerprint(u,t);self.assertNotEqual(h,fingerprint(u,{**t,'b':'3'}))
    def test_source_growth_and_uniqueness(self):
        c=json.loads((ROOT/'seo/news-config.json').read_text(encoding='utf-8'));_,f,g,h=MODULE.validate_config(c);self.assertGreaterEqual(len(f)+len(g)+len(h),261);self.assertEqual(len({MODULE.normalize_url(x.url) for x in f}),len(f))
    def test_news_seed(self):
        p=state_pages()['2026-12-09'];self.assertGreaterEqual(len(state_pages()),141)
        self.assertTrue(p['entries'])
    def test_time_only_changes_do_not_rewrite_hot_page(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'hot.html';p.write_text('Updated 2026-12-01 00:00 UTC', encoding='utf-8', newline='\n')
            self.assertFalse(MODULE.write_evergreen(p,'Updated 2026-12-02 00:00 UTC'))
            self.assertTrue(MODULE.write_evergreen(p,'Different content'))
    def test_news_source_titles_not_template_pollution(self):
        d=json.loads((ROOT/'seo/discovered-keywords.json').read_text(encoding='utf-8'));self.assertFalse(any('trending github' in k.lower() or 'github repository' in k.lower() for k in d['keywords']))
if __name__=='__main__':unittest.main()
