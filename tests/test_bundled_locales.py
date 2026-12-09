import sys, unittest
from pathlib import Path
from unittest.mock import patch
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'scripts'))
from site_build import BY,CORE,NONLEGAL,inputs,cache, is_ready, bundled_nonlegal_ready
from localize import check

# Every catalog locale translated directly from the English source.  Chinese
# (zh-CN) and English are source languages; Traditional Chinese converts from
# Simplified Chinese and has its own fingerprint path.
BUNDLED_EN=[c for c,m in BY.items() if m['source']=='en' and c not in ('en','zh-CN')]

class BundledLocaleTests(unittest.TestCase):
    def test_all_configured_english_source_packs_exist(self):
        self.assertEqual(len(BUNDLED_EN),27)
        for code in BUNDLED_EN:
            with self.subTest(code=code):
                self.assertTrue((ROOT/'locales'/f'{code}.json').is_file())
    def test_complete_real_translations(self):
        source=inputs('en',CORE)
        for code in BUNDLED_EN:
            with self.subTest(code=code):
                data=cache(code)
                self.assertEqual(set(source),set(data['translations']))
                for key,text in source.items():check(text,data['translations'][key])
                self.assertTrue(bundled_nonlegal_ready(code))
                self.assertFalse(is_ready(code))
    def test_bundled_hash_invalidation(self):
        data=cache('ja')
        key=next(iter(inputs('en',NONLEGAL)))
        data['translations'][key]+='！'
        with patch('site_build.cache',return_value=data):
            self.assertFalse(bundled_nonlegal_ready('ja'))
    def test_protected_business_identifiers(self):
        for code in BUNDLED_EN+['zh-TW']:
            with self.subTest(code=code):
                src=inputs(BY[code]['source'],CORE)
                target=cache(code)['translations']
                for key,text in src.items():
                    for identifier in ('词元（广州）技术研究有限公司','粤ICP备2026169542号','粤公网安备44011102485470号'):
                        if identifier in text:self.assertIn(identifier,target[key])
if __name__=='__main__':
    unittest.main()
