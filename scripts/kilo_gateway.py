"""Free-route priority router with provider-local cooldown. Only public content may be sent."""
import json
import datetime as dt
import email.utils
import threading
from contextlib import contextmanager
import os
import re
import time
import urllib.error
import urllib.request
from pathlib import Path
import tempfile
import math
import socket
import ssl

ENDPOINT = 'https://ai-gateway.kilo.ai/api/v1/chat/completions'
MODEL = 'kilo-auto/free'

class GatewayError(RuntimeError):
    def __init__(self, message, *, status=None, retry_after=0, detail=None):
        super().__init__(message); self.status=status; self.retry_after=retry_after; self.detail=detail


def retry_delay(headers):
    value=headers.get('Retry-After','2') if headers else '2'
    try:
        parsed=float(value)
        return max(2,parsed) if math.isfinite(parsed) else 60
    except (ValueError,TypeError):
        try:return max(2,(email.utils.parsedate_to_datetime(value)-dt.datetime.now(dt.timezone.utc)).total_seconds())
        except (ValueError,TypeError,OverflowError):return 2


class RequestBudget:
    """Shared physical-attempt cap and circuit breaker for one scheduled run."""
    def __init__(self, limit, seconds):
        self.limit=limit; self.deadline=time.monotonic()+seconds; self.calls=0
        self.until=0; self.stopped=False; self.lock=threading.Lock()
    def reserve(self):
        with self.lock:
            if self.stopped or time.monotonic()<self.until:
                raise GatewayError('Gateway cooldown',status=429,retry_after=max(0,self.until-time.monotonic()))
            if self.calls>=self.limit or time.monotonic()>=self.deadline:
                raise GatewayError('Physical request budget exhausted',status='budget')
            self.calls+=1
    def rate_limited(self,delay):
        with self.lock:
            self.until=max(self.until,time.monotonic()+delay);self.stopped=True

_BUDGET=None
@contextmanager
def bounded(budget):
    global _BUDGET
    if _BUDGET is not None:raise RuntimeError('Nested gateway budget')
    _BUDGET=budget
    try:yield budget
    finally:_BUDGET=None

class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None

# Compatibility module name retained: every existing AI caller uses this router.
ROOT = Path(__file__).resolve().parents[1]
PROVIDERS = json.loads((ROOT/'config/ai-providers.json').read_text(encoding='utf8'))
POLICY_VERSION = 'free-router-v1'
_LOCK = threading.RLock()
_STATE = {}
_ACTIVE = {}
_MODELS = {}
_LOADED = None
_PROCESS_CALLS = 0


def _state_path():
    value = os.getenv('AI_ROUTER_STATE_FILE')
    return None if value == '' else Path(value) if value else ROOT/'reports/ai-router-state.json'


def _load():
    global _LOADED, _PROCESS_CALLS
    path = _state_path()
    if _LOADED == str(path): return
    _STATE.clear(); _ACTIVE.clear(); _MODELS.clear(); _LOADED = str(path); _PROCESS_CALLS=0
    if path:
        try:
            data=json.loads(path.read_text(encoding='utf8'))
            for p in PROVIDERS:
                row=data.get('providers',{}).get(p['id'],{})
                if isinstance(row,dict):
                    _STATE[p['id']]={k:v for k,v in row.items() if k in ('until','last_start','last_status','model','successes','failures','attempts','last_detail','retry_after_seconds') and isinstance(v,(str,int,float))}
        except (OSError,ValueError,TypeError,AttributeError):pass


def _save():
    path=_state_path()
    if not path:return
    try:
        path.parent.mkdir(parents=True,exist_ok=True)
        with tempfile.NamedTemporaryFile(mode='w',encoding='utf8',dir=path.parent,delete=False) as f:
            temp=Path(f.name);json.dump({'version':1,'providers':_STATE},f,indent=2,sort_keys=True)
        try:os.replace(temp,path)
        finally:temp.unlink(missing_ok=True)
    except OSError:pass  # Persistence is optional; in-memory breaker remains active.


def _enabled(p):
    name=p['id']
    if name=='mlvoca':return False  # Noncommercial research only; never used for site publishing.
    selected=os.getenv('AI_PROVIDERS','').strip()
    if selected and name not in {x.strip() for x in selected.split(',')}:return False
    if name=='llm7':return os.getenv('AI_LLM7_APPROVED','').lower()=='true' and bool(os.getenv('LLM7_API_KEY'))
    return p['enabled']


def _reserve(p):
    with _LOCK:
        _load();name=p['id'];row=_STATE.setdefault(name,{})
        now=time.time();wait=max(float(row.get('until',0)),float(row.get('last_start',0))+p['interval'])-now
        if wait>0:return 'cooldown',wait
        if _ACTIVE.get(name,0)>=p['workers']:return 'busy',0
        _ACTIVE[name]=_ACTIVE.get(name,0)+1;row['last_start']=now;_save()
        return 'ready',0


def _release(p, status, delay=0, model=None, detail=None, retry_after=0):
    with _LOCK:
        name=p['id'];row=_STATE.setdefault(name,{})
        _ACTIVE[name]=max(0,_ACTIVE.get(name,1)-1)
        row['last_status']=str(status)
        if detail:row['last_detail']=detail
        else:row.pop('last_detail',None)
        if status in (429,402):row['retry_after_seconds']=round(retry_after)
        else:row.pop('retry_after_seconds',None)
        if model:row['model']=str(model)[:160]
        if status=='ok':row['successes']=int(row.get('successes',0))+1
        elif status!='budget':
            row['failures']=int(row.get('failures',0))+1
            row['until']=max(float(row.get('until',0)),time.time()+delay)
        _save()


def network_detail(error):
    """Classify transport errors without logging URLs, credentials or exception text."""
    reason=error.reason if isinstance(error,urllib.error.URLError) else error
    if isinstance(reason,ssl.SSLCertVerificationError):return 'tls_certificate'
    if isinstance(reason,ssl.SSLError):return 'tls_handshake'
    if isinstance(reason,socket.gaierror):return 'dns'
    if isinstance(reason,TimeoutError):return 'timeout'
    if isinstance(reason,ConnectionRefusedError):return 'connection_refused'
    if isinstance(reason,ConnectionResetError):return 'connection_reset'
    if isinstance(reason,ConnectionAbortedError):return 'connection_aborted'
    code=getattr(reason,'winerror',None) or getattr(reason,'errno',None)
    if isinstance(code,int):return f'os_error_{code}'
    return 'transport_unknown'


def _physical(p, req, timeout):
    global _PROCESS_CALLS
    with _LOCK:
        try:cap=max(1,min(600,int(os.getenv('AI_MAX_PHYSICAL_REQUESTS','96'))))
        except ValueError:raise GatewayError('Invalid AI_MAX_PHYSICAL_REQUESTS',status='budget') from None
        # Bootstrap has its own explicit physical cap; other entry points share a per-process cap.
        if _BUDGET is None and _PROCESS_CALLS>=cap:raise GatewayError('Physical request budget exhausted',status='budget')
        if _BUDGET is not None:
            _BUDGET.reserve();timeout=min(timeout,max(.1,_BUDGET.deadline-time.monotonic()))
        _PROCESS_CALLS+=1
        row=_STATE.setdefault(p['id'],{});row['attempts']=int(row.get('attempts',0))+1;_save()
    try:
        with urllib.request.build_opener(NoRedirect()).open(req,timeout=timeout) as r:raw=r.read(512001)
        if len(raw)>512000:raise GatewayError('Oversized gateway response',status='invalid')
        return json.loads(raw)
    except urllib.error.HTTPError as e:
        # Never forward credentials, response bodies or prompts into logs.
        raise GatewayError(f'HTTP {e.code}',status=e.code,retry_after=retry_delay(e.headers)) from None
    except OSError as e:
        detail=network_detail(e)
        raise GatewayError('Network unavailable: '+detail,status='network',detail=detail) from None
    except (ValueError,TypeError):raise GatewayError('Invalid gateway JSON',status='invalid') from None


def _headers(p):
    h={'Content-Type':'application/json','Accept':'application/json','User-Agent':'CPP2IL-SEO/5.1'}
    key = {'kilo':os.getenv('KILO_API_KEY'),'llm7':os.getenv('LLM7_API_KEY'),'aihorde':'0000000000'}.get(p['id'])
    if key:h['Authorization']='Bearer '+key
    if p['id']=='aihorde':h['X-Title']='CPP2IL SEO public content'
    return h


def _horde_model(p, timeout, max_tokens, chars):
    # Worker availability changes; discover current model cards. Count GET in the physical budget.
    required=max_tokens+chars//3+512
    cached=_MODELS.get('aihorde')
    if not cached or cached[0]<time.monotonic():
        obj=_physical(p,urllib.request.Request('https://oai.aihorde.net/v1/models',headers=_headers(p)),timeout)
        if not isinstance(obj,dict) or not isinstance(obj.get('data'),list):raise GatewayError('Invalid Horde model catalog',status='invalid')
        cached=(time.monotonic()+300,obj['data']);_MODELS['aihorde']=cached
    candidates=[]
    for x in cached[1]:
        if not isinstance(x,dict):continue
        mid=x.get('id');ctx=x.get('context_length');top=x.get('top_provider') or {};out=top.get('max_completion_tokens') if isinstance(top,dict) else None
        if isinstance(mid,str) and ':' not in mid and type(ctx) is int and ctx>=required and type(out) is int and out>=max_tokens:
            candidates.append((ctx,mid))
    if not candidates:raise GatewayError('No eligible Horde worker',status=503)
    return max(candidates)[1]


def _call(p,system,payload,timeout,max_tokens,validator=None):
    model=p['model'];text=json.dumps(payload,ensure_ascii=False)
    if p['id']=='aihorde':model=_horde_model(p,timeout,max_tokens,len(system)+len(text))
    if p['id']=='mlvoca':
        body={'model':model,'system':system,'prompt':text,'format':'json','stream':False,'options':{'num_predict':min(max_tokens,256)}}
    else:
        body={'model':model,'messages':[{'role':'system','content':system},{'role':'user','content':text}],'stream':False,'max_tokens':max_tokens}
        if p['id']=='ovhcloud':body['reasoning_effort']='low'
    req=urllib.request.Request(p['endpoint'],data=json.dumps(body,ensure_ascii=False).encode(),headers=_headers(p),method='POST')
    result=_physical(p,req,timeout)
    try:
        if not isinstance(result,dict):raise ValueError()
        error=result.get('error')
        if isinstance(error,dict):
            code=error.get('code')
            if str(code) in ('402','429'):raise GatewayError('Provider quota exhausted',status=int(code),retry_after=60)
            if str(code) in ('content_filter','safety','moderation','403','451'):raise GatewayError('Provider refused content',status='refused')
            raise GatewayError('Provider error response',status='invalid')
        usage=result.get('usage') or {}
        cost=usage.get('cost') if isinstance(usage,dict) else None
        if cost is not None and (not math.isfinite(float(cost)) or float(cost)!=0):raise GatewayError('Nonzero reported cost; route halted',status='cost')
        if p['id']=='mlvoca':
            if result.get('done') is not True or result.get('done_reason')=='length':raise ValueError()
            content=result['response']
        else:
            choice=result['choices'][0];msg=choice['message']
            if msg.get('refusal') or choice.get('finish_reason') in ('content_filter','safety','refusal'):
                raise GatewayError('Provider refused content; no fallback',status='refused')
            if choice.get('finish_reason')!='stop':raise ValueError()
            content=msg['content']
        if not isinstance(content,str):raise ValueError()
        content=re.sub(r'\A```(?:json)?\s*|\s*```\Z','',content.strip(),flags=re.I)
        obj=json.loads(content,parse_constant=lambda x: (_ for _ in ()).throw(ValueError(x)))
        if not isinstance(obj,dict) or (validator and not validator(obj)):raise ValueError()
        return obj,result.get('model',model)
    except (KeyError,IndexError,TypeError,ValueError,AttributeError):raise GatewayError('Incomplete or invalid structured response',status='invalid') from None


def complete(system,payload,*,model=MODEL,timeout=40,max_tokens=1800,retries=1,validator=None,provider=None):
    """Priority failover, no repeated same-provider attempts after errors. `retries` kept for API compatibility.
    A valid reject/hold is returned unchanged. Explicit refusals and unexpected charges stop the task.
    """
    if model!=MODEL:raise GatewayError('Only the configured free routes are permitted')
    if not 1<=max_tokens<=12000 or not 0<timeout<=300:raise GatewayError('Invalid request bounds')
    routes=[p for p in PROVIDERS if _enabled(p) and (provider is None or p['id']==provider)]
    if not routes:raise GatewayError('No enabled provider',status='network')
    waits=[];errors=[];busy=False;last_error=None;deadline=time.monotonic()+min(180,timeout*len(routes))
    for p in routes:
        remaining=deadline-time.monotonic()
        if remaining<=0:break
        state,wait=_reserve(p)
        if state=='busy':busy=True;continue
        if state=='cooldown':waits.append(wait);continue
        name=p['id'];status='invalid';delay=60;actual=None;detail=None;retry_after=0
        try:
            obj,actual=_call(p,system,payload,min(timeout,remaining),max_tokens,validator)
            status='ok';delay=0;return obj
        except GatewayError as exc:
            status=exc.status or 'invalid';errors.append(f'{name}:{status}');last_error=exc;detail=exc.detail;retry_after=exc.retry_after
            if status=='budget':delay=0;raise
            if status in ('refused','cost',403,451):delay=86400 if status=='cost' else 0;raise
            if status in (429,402):delay=max(60,exc.retry_after);waits.append(delay)
            elif status in (401,404,410):delay=3600
            elif status=='network' or isinstance(status,int) and status>=500:delay=max(60,exc.retry_after)
            else:delay=60
        finally:_release(p,status,delay,actual,detail,retry_after)
    if busy:raise GatewayError('Provider capacity busy; resume next batch',status='busy')
    # A provider's 429 must never stop other eligible providers. Stop shared bootstrap only once all routes are unavailable.
    if waits and not any(x.endswith(':network') or x.endswith(':invalid') or x.rsplit(':',1)[-1] in ('500','502','503','504') for x in errors):
        delay=max(1,min(waits))
        if _BUDGET is not None:_BUDGET.rate_limited(delay)
        raise GatewayError('All eligible providers cooling down: '+','.join(errors),status=429,retry_after=delay)
    raise GatewayError('AI routes exhausted: '+','.join(errors),status='network' if errors else 'busy',detail=last_error.detail if last_error else None)


def snapshot():
    with _LOCK:
        _load();now=time.time()
        return [{'id':p['id'],'enabled':_enabled(p),'requires':p.get('requires',''),'cooldown_seconds':max(0,round(max(float(_STATE.get(p['id'],{}).get('until',0)),float(_STATE.get(p['id'],{}).get('last_start',0))+p['interval'])-now)),**{k:v for k,v in _STATE.get(p['id'],{}).items() if k not in ('until','last_start')}} for p in PROVIDERS]


def research_probe_mlvoca():
    """Explicit synthetic, non-commercial contract check only. Never a production route."""
    if os.getenv('AI_MLVOCA_RESEARCH','')!='true':raise GatewayError('MLVoca research probe not enabled')
    p=next(x for x in PROVIDERS if x['id']=='mlvoca');state,_=_reserve(p)
    if state!='ready':raise GatewayError('MLVoca cooling or busy')
    status='invalid'
    try:
        obj,_=_call(p,'Return only {"ok":true}',{'test':'connection'},30,128,lambda v:v=={'ok':True} and type(v.get('ok')) is bool);status='ok';return obj
    finally:_release(p,status,60 if status!='ok' else 0)
