import sys, unittest
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
from site_build import BY,CORE,NONLEGAL,inputs,cache, is_ready, bundled_nonlegal_ready
from localize import check

class BundledLocaleTests(unittest.TestCase):
    def test_complete_real_translations(self):
        for code in ('ja','es'):
            with self.subTest(code=code):
                source=inputs(BY[code]['source'],CORE)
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
        for code in ('ja','es','zh-TW'):
            source=inputs(BY[code]['source'],CORE)
            target=cache(code)['translations']
            for key,text in source.items():
                for identifier in ('词元（广州）技术研究有限公司','粤ICP备2026169542号','粤公网安备44011102485470号'):
                    if identifier in text:self.assertIn(identifier,target[key])
if __name__=='__main__':unittest.main()
