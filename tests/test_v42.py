import datetime as dt,json,os,sys,tempfile,unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
from event_dedup import filter_events
from seo_report import report
from cloudflare_rollback import rollback

NOW=dt.datetime(2026,12,9,tzinfo=dt.timezone.utc)
def event(title,idx,trust=8,day=0):return SimpleNamespace(title=title,entry_id=str(idx),trust=trust,score=10,published=NOW+dt.timedelta(days=day))

class V42Tests(unittest.TestCase):
    def test_cross_source_exact_prefers_trust(self):
        a=event('Unity IL2CPP compiler performance release 1.2.3',1,6);b=event(a.title,2,10)
        self.assertEqual(filter_events([a,b],[]),[b])
    def test_distinct_versions_stay(self):
        a=event('Unity IL2CPP compiler performance release 1.2.3',1);b=event('Unity IL2CPP compiler performance release 1.2.4',2)
        self.assertEqual(len(filter_events([a,b],[])),2)
    def test_history_window_and_generic_titles(self):
        a=event('Unity IL2CPP compiler performance release 1.2.3',1)
        self.assertEqual(filter_events([event(a.title,2,day=1)],[a]),[])
        self.assertEqual(len(filter_events([event(a.title,2,day=8)],[a])),1)
        self.assertEqual(len(filter_events([event('New release',1),event('New release',2)],[])),2)
    def test_report_no_fabricated_metrics(self):
        r=report(None,[],NOW.date());self.assertFalse(r['search_available']);self.assertIsNone(r['search_metrics']);self.assertEqual(r['opportunities'],[])
    def test_report_uses_query_page_and_weighted_ctr(self):
        s={'start':'2026-11-01','end':'2026-12-01','dimensions':{'date':[{'clicks':2,'impressions':200},{'clicks':8,'impressions':800}],'query_page':[{'keys':['unity','https://cpp2il.com/en/'],'impressions':1000,'ctr':.01},{'keys':['other','https://example.org/'],'impressions':500,'ctr':.01}]}}
        r=report(s,[],NOW.date());self.assertEqual(r['search_metrics']['ctr'],.01);self.assertEqual(len(r['opportunities']),1)
    def test_rollback_validates_production_target(self):
        deployment='12345678-1234-1234-1234-123456789abc';calls=[]
        def client(url,token,method):
            calls.append(method);return 200,json.dumps({'success':True,'result':{'id':deployment,'environment':'preview','latest_stage':{'name':'deploy','status':'success'}}}).encode()
        with patch.dict(os.environ,{'CLOUDFLARE_ACCOUNT_ID':'abc','CF_PROJECT':'cpp','CLOUDFLARE_API_TOKEN':'test'}):
            with self.assertRaises(ValueError):rollback(deployment,client)
        self.assertEqual(calls,['GET'])
    def test_rollback_valid_target(self):
        deployment='12345678-1234-1234-1234-123456789abc';calls=[]
        def client(url,token,method):
            calls.append(method);return 200,json.dumps({'success':True,'result':{'id':deployment,'environment':'production','latest_stage':{'name':'deploy','status':'success'}}}).encode()
        with patch.dict(os.environ,{'CLOUDFLARE_ACCOUNT_ID':'abc','CF_PROJECT':'cpp','CLOUDFLARE_API_TOKEN':'test'}):self.assertEqual(rollback(deployment,client),deployment)
        self.assertEqual(calls,['GET','POST'])
if __name__=='__main__':unittest.main()
