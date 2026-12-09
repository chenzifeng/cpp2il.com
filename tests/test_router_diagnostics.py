import os, socket, ssl, sys, tempfile, threading, unittest, urllib.error
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
import kilo_gateway as g
from kilo_probe import probe,probe_all

class RouterDiagnostics(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory();self.addCleanup(tmp.cleanup)
        env=patch.dict(os.environ,{'AI_ROUTER_STATE_FILE':str(Path(tmp.name)/'state.json'),'AI_PROVIDERS':'kilo,ovhcloud,grexlabs','AI_LLM7_APPROVED':'false'});env.start();self.addCleanup(env.stop)
    def test_network_classification(self):
        for exc,expected in [(socket.gaierror(-2,'secret'),'dns'),(TimeoutError('secret'),'timeout'),(ssl.SSLCertVerificationError('secret'),'tls_certificate'),(ssl.SSLError('secret'),'tls_handshake'),(ConnectionRefusedError(),'connection_refused'),(ConnectionResetError(),'connection_reset')]:
            self.assertEqual(g.network_detail(urllib.error.URLError(exc)),expected)
    def test_physical_diagnostic_no_secret(self):
        with patch.object(g.urllib.request,'build_opener') as opener:
            opener.return_value.open.side_effect=urllib.error.URLError(socket.gaierror(-2,'private URL'))
            r=probe(provider='kilo')
        self.assertFalse(r['ok']);self.assertEqual(r['detail'],'dns');self.assertNotIn('private URL',str(r));self.assertEqual(g.snapshot()[0]['last_detail'],'dns')
    def test_long_retry_after_respected(self):
        with patch.object(g,'_call',side_effect=g.GatewayError('HTTP 429',status=429,retry_after=1922463)) as call:
            r=probe(provider='ovhcloud');r2=probe(provider='ovhcloud')
            self.assertEqual(call.call_count,1)
        self.assertGreater(r['retry_after_seconds'],1900000);self.assertGreater(r2['retry_after_seconds'],1900000)
        self.assertEqual(g.snapshot()[1]['retry_after_seconds'],1922463)
    def test_parallel_probe_and_partial_health(self):
        barrier=threading.Barrier(3,timeout=3)
        def fake(provider,timeout):
            barrier.wait();return {'endpoint':provider,'ok':provider!='kilo'}
        r=probe_all(3,45,fake)
        self.assertTrue(r['ok']);self.assertFalse(r['all_enabled_ok']);self.assertEqual(r['passed'],2);self.assertEqual(r['failed'],1);self.assertEqual(r['disabled'],4)
        self.assertEqual([x['endpoint'] for x in r['results'][:3]],['kilo','ovhcloud','grexlabs'])

if __name__=='__main__':unittest.main()
