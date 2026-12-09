import datetime as dt
import json
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch, MagicMock
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
from news_review import Reviewer, approved
from kilo_gateway import GatewayError, complete

def item(id='x',title='Unity compiler update'):
    return SimpleNamespace(entry_id=id,title=title,summary='Release notes',source='Official project',url='https://example.org/'+id,category='compiler',published=dt.datetime(2026,12,9,tzinfo=dt.timezone.utc))
def row(id,**kw):
    return dict(id=id,decision='approve',relevance=90,quality=80,risk='low',**{}) | kw
def good(system,payload,**kwargs):
    return {'results':[row(p['id']) for p in payload['candidates']]}
class ReviewTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup);self.path=Path(self.temp.name)/'review.json'
        env=patch.dict('os.environ',{'AI_ROUTER_STATE_FILE':str(Path(self.temp.name)/'router.json'),'AI_PROVIDERS':'kilo,ovhcloud'});env.start();self.addCleanup(env.stop)
    def test_approval_and_cache(self):
        r=Reviewer(self.path,client=good);self.assertEqual(r.filter([item()]),[item()]);self.assertEqual(r.calls,1)
        r=Reviewer(self.path,client=lambda *a,**k:self.fail('Should hit cache'));self.assertEqual(len(r.filter([item()])),1);self.assertEqual(r.calls,0)
    def test_content_change_invalidates_cache(self):
        Reviewer(self.path,client=good).filter([item()]);r=Reviewer(self.path,client=good);r.filter([item(title='Changed')]);self.assertEqual(r.calls,1)
    def test_fail_closed(self):
        def fail(*a,**k):raise GatewayError('429')
        r=Reviewer(self.path,client=fail);self.assertEqual(r.filter([item()]),[]);self.assertTrue(r.failed);self.assertFalse(self.path.exists())
    def test_wrong_id_and_duplicate_invalid(self):
        for rows in [[row('bad')],[row('x'),row('x')],[],[row('x',quality=True)]]:
            r=Reviewer(self.path,client=lambda *a,**k:{'results':rows});self.assertFalse(r.filter([item()]));self.assertTrue(r.failed)
    def test_thresholds(self):
        for kw in [{'risk':'high'},{'risk':'medium'},{'decision':'hold'},{'decision':'reject'},{'quality':69},{'relevance':79}]:self.assertFalse(approved(row('x',**kw)))
    def test_budget(self):
        r=Reviewer(self.path,{'max_calls':1,'batch_size':1},client=good);self.assertEqual(len(r.filter([item('a'),item('b')])),1);self.assertEqual(r.calls,1)
    def test_hold_not_cached(self):
        r=Reviewer(self.path,client=lambda *a,**k:{'results':[row('x',decision='hold')]});self.assertEqual(r.filter([item()]),[]);self.assertEqual(len(Reviewer(self.path,client=good).filter([item()])),1)
    @patch('kilo_gateway.urllib.request.build_opener')
    def test_gateway_request_and_response(self,m):
        response=m.return_value.open.return_value.__enter__.return_value;response.read.return_value=json.dumps({'choices':[{'finish_reason':'stop','message':{'content':'{"ok":true}'}}]}).encode()
        self.assertEqual(complete('system',{'text':'public'}),{'ok':True});req=m.return_value.open.call_args.args[0];self.assertEqual(req.full_url,'https://ai-gateway.kilo.ai/api/v1/chat/completions');self.assertEqual(json.loads(req.data)['model'],'kilo-auto/free')
    @patch('kilo_gateway.time.sleep')
    @patch('kilo_gateway.urllib.request.build_opener')
    def test_rate_limit_switches_provider(self,m,sleep):
        import urllib.error
        m.return_value.open.side_effect=urllib.error.HTTPError('https://example.org',429,'Too many',{'Retry-After':'2'},None)
        with self.assertRaises(GatewayError):complete('system',{})
        self.assertEqual(m.return_value.open.call_count,2)
        self.assertEqual([c.args[0].full_url for c in m.return_value.open.call_args_list],['https://ai-gateway.kilo.ai/api/v1/chat/completions','https://oai.endpoints.kepler.ai.cloud.ovh.net/v1/chat/completions'])
        sleep.assert_not_called()
    @patch('kilo_gateway.urllib.request.build_opener')
    def test_truncated_response(self,m):
        m.return_value.open.return_value.__enter__.return_value.read.return_value=b'{"choices":[{"finish_reason":"length","message":{"content":"{}"}}]}'
        with self.assertRaises(GatewayError):complete('system',{})
if __name__=='__main__':unittest.main()
