import json,re,sys,unittest
from pathlib import Path
from types import SimpleNamespace
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'scripts'))
from site_build import BY,CORE,NONLEGAL,inputs,cache,fingerprint,source_key
from test_generate import MODULE
class EnglishKeyTests(unittest.TestCase):
    def test_source_inventories(self):
        for src in ('en','zh-CN'):
            stored=json.loads((ROOT/'locales'/f'source-{src}.json').read_text(encoding='utf-8'))
            self.assertEqual(stored,inputs(src,CORE))
            self.assertTrue(all(re.search('[A-Za-z]',k) and not re.fullmatch('[0-9a-f]{64}',k) for k in stored))
    def test_exact_key_and_translation(self):
        for code in ('ja','es','zh-TW'):
            pack=cache(code)
            self.assertEqual(set(pack['translations']),set(inputs(BY[code]['source'],CORE)))
            self.assertEqual(pack['key_format'],'english-source-v2')
        self.assertEqual(source_key('en','Home'),'Home')
        self.assertEqual(source_key('zh-CN','首页'),'Home')
        self.assertEqual(cache('ja')['translations']['Home'],'ホーム')
    def test_fingerprint_binds_original_text(self):
        self.assertNotEqual(fingerprint({'Home':'首页'},{'Home':'首頁'}),fingerprint({'Home':'起始頁'},{'Home':'首頁'}))
    def test_new_source_requires_inventory_update(self):
        with self.assertRaises(ValueError):source_key('en','Previously unknown string')
    def test_article_exemption_is_explicit(self):
        cfg=json.loads((ROOT/'seo/news-config.json').read_text(encoding='utf-8'));allowed=cfg['generation']['technical_article_feeds']
        self.assertEqual(len(allowed),7)
        MODULE.validate_config(cfg)
        a=SimpleNamespace(category='research',source_url=allowed[0],url='https://arxiv.org/abs/1234.5678')
        b=SimpleNamespace(category='research',source_url='https://example.org/feed',url='https://arxiv.org/abs/1234.5678')
        c=SimpleNamespace(category='news',source_url=allowed[0],url=a.url)
        d=SimpleNamespace(category='research',source_url=allowed[0],url='https://example.org/story')
        self.assertEqual(MODULE.split_editorial_candidates([a,b,c,d],allowed),([a],[b,c,d]))
        cfg['generation']['technical_article_feeds']=['https://example.org/feed']
        with self.assertRaises(ValueError):MODULE.validate_config(cfg)
