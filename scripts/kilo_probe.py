"""Real JSON checks. Default checks the usable router; --all probes each enabled provider separately."""
import argparse,datetime as dt,time,os
from concurrent.futures import ThreadPoolExecutor
from kilo_gateway import complete,GatewayError,snapshot,research_probe_mlvoca,RequestBudget,bounded
from site_build import ROOT,dump

def exact(obj):return isinstance(obj,dict) and set(obj)=={'ok'} and obj['ok'] is True

def probe(client=complete,provider=None,timeout=45):
    start=time.monotonic();result={'endpoint':provider or 'Free AI priority router','checked_at':dt.datetime.now(dt.timezone.utc).isoformat()}
    try:
        kwargs={'validator':exact,'timeout':timeout} if client is complete else {}
        if provider:kwargs['provider']=provider
        obj=client('Return only the JSON object {"ok":true}. Do not add any other fields.',{'test':'connection'},max_tokens=1000,retries=0,**kwargs)
        result['ok']=exact(obj)
        if not result['ok']:result['error']='JSON contract mismatch'
    except GatewayError as exc:
        result.update(ok=False,error=str(exc),status=exc.status)
        if exc.detail:result['detail']=exc.detail
        if exc.retry_after:result['retry_after_seconds']=round(exc.retry_after)
    result['elapsed_ms']=round((time.monotonic()-start)*1000);return result

def probe_all(workers=3,timeout=45,client=probe):
    """Parallel independent probes; preserve priority order in the report."""
    providers=snapshot();enabled=[r for r in providers if r['enabled']]
    with ThreadPoolExecutor(max_workers=workers) as pool:
        futures={r['id']:pool.submit(client,provider=r['id'],timeout=timeout) for r in enabled}
        rows=[futures[r['id']].result() if r['enabled'] else {'endpoint':r['id'],'ok':None,'status':'disabled','reason':r['requires'] or 'operator selection'} for r in providers]
    passed=sum(r['ok'] is True for r in rows);failed=sum(r['ok'] is False for r in rows)
    return {'ok':passed>0,'all_enabled_ok':bool(enabled) and failed==0,'passed':passed,'failed':failed,'disabled':len(rows)-len(enabled),'results':rows,'providers':snapshot()}


def main():
    p=argparse.ArgumentParser();p.add_argument('--all',action='store_true');p.add_argument('--provider',choices=[x['id'] for x in snapshot() if x['id']!='mlvoca']);p.add_argument('--research-mlvoca',action='store_true');p.add_argument('--workers',type=int,choices=range(1,6),default=3);p.add_argument('--timeout',type=int,choices=range(5,121),default=45,metavar='5..120');a=p.parse_args()
    if a.research_mlvoca:
        try:r={'endpoint':'mlvoca-research-only','ok':exact(research_probe_mlvoca())}
        except GatewayError as exc:r={'endpoint':'mlvoca-research-only','ok':False,'error':str(exc)}
        dump(ROOT/'reports/mlvoca-research-probe.json',r);print(r);return 0 if r['ok'] else 1
    if a.all:r=probe_all(a.workers,a.timeout)
    else:r=probe(provider=a.provider,timeout=a.timeout)
    dump(ROOT/'reports/kilo-probe.json',r);print(r)
    if os.getenv('GITHUB_STEP_SUMMARY'):
        with open(os.environ['GITHUB_STEP_SUMMARY'],'a',encoding='utf8') as f:
            f.write('\nFree AI JSON probe: '+('PASS' if r['ok'] else 'FAIL')+'\n')
            for x in r.get('results',[]):f.write(f"- {x['endpoint']}: {('PASS' if x['ok'] else 'FAIL') if x['ok'] is not None else 'DISABLED'}\n")
    return 0 if r['ok'] else 1
if __name__=='__main__':raise SystemExit(main())
