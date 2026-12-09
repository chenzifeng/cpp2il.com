import concurrent.futures as cf
import json, os, sys, tempfile, time, unittest, urllib.error
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
import kilo_gateway as g

class RouterTests(unittest.TestCase):
    def setUp(self):
        temp=tempfile.TemporaryDirectory();self.addCleanup(temp.cleanup)
        self.path=Path(temp.name)/'router.json'
        env=patch.dict(os.environ,{'AI_ROUTER_STATE_FILE':str(self.path),'AI_PROVIDERS':'kilo,ovhcloud,grexlabs','AI_LLM7_APPROVED':'false','AI_MAX_PHYSICAL_REQUESTS':'96','KILO_API_KEY':'','LLM7_API_KEY':''});env.start();self.addCleanup(env.stop)
    def test_priority_and_cooldown(self):
        seen=[]
        def call(p,*args):
            seen.append(p['id'])
            if p['id']=='kilo':raise g.GatewayError('limited',status=429,retry_after=120)
            return {'ok':True},p['model']
        with patch.object(g,'_call',call):
            self.assertEqual(g.complete('x',{}),{'ok':True});self.assertEqual(g.complete('x',{}),{'ok':True})
        self.assertEqual(seen,['kilo','ovhcloud','grexlabs'])
        self.assertGreater(next(x for x in g.snapshot() if x['id']=='kilo')['cooldown_seconds'],100)
        self.assertTrue(self.path.exists())
    def test_recovery_primary(self):
        with patch.object(g,'_call',side_effect=[g.GatewayError('network',status='network'),({'ok':True},'ovh')]):g.complete('x',{})
        with g._LOCK:g._STATE['kilo']['until']=time.time()-1;g._save()
        with patch.object(g,'_call',return_value=({'ok':True},'kilo')) as m:g.complete('x',{})
        self.assertEqual(m.call_args.args[0]['id'],'kilo')
    def test_no_policy_bypass(self):
        for status in ('refused',403,451,'cost'):
            with self.subTest(status=status):
                # separate in-memory state for independent synthetic outcomes
                with g._LOCK:g._load();g._STATE.clear()
                with patch.object(g,'_call',side_effect=g.GatewayError('denied',status=status)) as m:
                    with self.assertRaises(g.GatewayError):g.complete('x',{})
                    self.assertEqual(m.call_count,1)
    def test_valid_hold_not_retried(self):
        with patch.object(g,'_call',return_value=({'pass':False},'kilo')) as m:
            self.assertEqual(g.complete('x',{}),{'pass':False});self.assertEqual(m.call_count,1)
    def test_every_physical_attempt_budget(self):
        def transport(p,req,timeout):
            return {'choices':[{'finish_reason':'stop','message':{'content':'{"ok":true}'}}]}
        with patch.object(g,'_call',side_effect=lambda p,*a: (g._BUDGET.reserve(),(_ for _ in ()).throw(g.GatewayError('network',status='network')))[1]):
            budget=g.RequestBudget(2,60)
            with g.bounded(budget),self.assertRaises(g.GatewayError) as e:g.complete('x',{})
            self.assertEqual(e.exception.status,'budget');self.assertEqual(budget.calls,2)
    def test_all_429_stops_shared_budget(self):
        b=g.RequestBudget(20,60)
        with g.bounded(b),patch.object(g,'_call',side_effect=g.GatewayError('limited',status=429,retry_after=120)) as m:
            with self.assertRaises(g.GatewayError) as e:g.complete('x',{})
            self.assertEqual(e.exception.status,429);self.assertEqual(m.call_count,3);self.assertTrue(b.stopped)
    def test_invalid_json_schema_switch(self):
        def result(p,req,timeout):
            content='{"bad":1}' if p['id']=='kilo' else '{"ok":true}'
            return {'choices':[{'finish_reason':'stop','message':{'content':content}}]}
        with patch.object(g,'_physical',side_effect=result) as m:
            self.assertEqual(g.complete('x',{},validator=lambda o:o=={'ok':True}),{'ok':True});self.assertEqual(m.call_count,2)
    def test_charge_and_refusal_body(self):
        p=g.PROVIDERS[0]
        for body,status in [({'usage':{'cost':.01},'choices':[]},'cost'),({'choices':[{'finish_reason':'stop','message':{'refusal':'no'}}]},'refused'),({'error':{'code':429}},429)]:
            with patch.object(g,'_physical',return_value=body),self.assertRaises(g.GatewayError) as e:g._call(p,'x',{},10,100)
            self.assertEqual(e.exception.status,status)
    def test_horde_model_discovery(self):
        p=next(x for x in g.PROVIDERS if x['id']=='aihorde')
        bodies=[{'data':[{'id':'small','context_length':100,'top_provider':{'max_completion_tokens':100}},{'id':'eligible','context_length':8192,'top_provider':{'max_completion_tokens':4096}}]},{'choices':[{'finish_reason':'stop','message':{'content':'{"ok":true}'}}],'model':'eligible'}]
        with patch.object(g,'_physical',side_effect=bodies) as m:
            out,model=g._call(p,'x',{},10,100)
            self.assertEqual(out,{'ok':True});self.assertEqual(model,'eligible');self.assertEqual(m.call_count,2)
            req=m.call_args.args[1];self.assertEqual(json.loads(req.data)['model'],'eligible');self.assertEqual(req.get_header('Authorization'),'Bearer 0000000000')
    def test_restricted_services_disabled(self):
        with patch.dict(os.environ,{'AI_PROVIDERS':'llm7,mlvoca','AI_LLM7_APPROVED':'false','LLM7_API_KEY':'token'}):
            with self.assertRaises(g.GatewayError):g.complete('x',{})
            with self.assertRaises(g.GatewayError):g.research_probe_mlvoca()
        self.assertFalse(any(x['enabled'] for x in g.snapshot() if x['id'] in ('llm7','mlvoca')))
    def test_concurrent_capacity(self):
        p=g.PROVIDERS[0]
        with cf.ThreadPoolExecutor(max_workers=12) as pool:results=list(pool.map(lambda _:g._reserve(p)[0],range(12)))
        self.assertEqual(results.count('ready'),4);self.assertEqual(results.count('busy'),8)
        for _ in range(4):g._release(p,'ok')
    def test_restart_retains_cooldown(self):
        with patch.object(g,'_call',side_effect=[g.GatewayError('limited',status=429,retry_after=120),({'ok':True},'ovh')]):g.complete('x',{})
        with g._LOCK:g._LOADED=None;g._load()
        self.assertGreater(next(x for x in g.snapshot() if x['id']=='kilo')['cooldown_seconds'],100)
    def test_credential_isolation(self):
        with patch.dict(os.environ,{'KILO_API_KEY':'kilo-secret','LLM7_API_KEY':'llm-secret'}):
            headers={p['id']:g._headers(p) for p in g.PROVIDERS}
            self.assertEqual(headers['kilo']['Authorization'],'Bearer kilo-secret');self.assertEqual(headers['llm7']['Authorization'],'Bearer llm-secret')
            for name in ('ovhcloud','grexlabs','pollinations','mlvoca'):self.assertNotIn('Authorization',headers[name])

if __name__=='__main__':unittest.main()
