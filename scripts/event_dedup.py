"""Conservative cross-source duplicate detection; no translation or speculative event merging."""
import re, unicodedata, datetime as dt
from collections import defaultdict

VERSION=re.compile(r'(?<!\w)v?\d+(?:\.\d+)+(?:[-+][\w.-]+)?',re.I)
STOP=set('the a an is are has have been for of to and in on with released release releases announces announced update updates now available version'.split())

def signature(title):
    s=unicodedata.normalize('NFKC',title).casefold()
    s=re.sub(r'\s+[—–-]\s+trending github repository$', '',s)
    versions=tuple(sorted(VERSION.findall(s)))
    tokens=frozenset(w for w in re.findall(r'[^\W_]+',s) if w not in STOP and not w.isdecimal())
    normalized=' '.join(re.findall(r'[^\W_]+',s))
    return normalized,versions,tokens

class EventIndex:
    def __init__(self):self.by_token=defaultdict(list);self.exact=defaultdict(list)
    def add(self,title,published):
        n,v,t=signature(title);item=(n,v,t,published)
        if n:self.exact[n].append(item)
        for word in t:self.by_token[word].append(item)
    def matches(self,title,published):
        n,v,t=signature(title)
        def recent(p):return abs((p-published).total_seconds())<=7*86400
        # Generic titles like "New release" must not collapse unrelated projects.
        if len(n)>=24 and len(t)>=3 and any(recent(x[3]) for x in self.exact[n]):return True
        if not v or len(t)<3:return False
        checked=set()
        for word in t:
            for x in self.by_token[word]:
                if id(x) in checked:continue
                checked.add(id(x));_,ov,ot,p=x
                if not recent(p) or v!=ov or len(ot)<3:continue
                # Only merge highly similar titles with identical version tokens.
                if len(t&ot)/len(t|ot)>=.85:return True
        return False

def filter_events(entries,history):
    index=EventIndex()
    for e in history:index.add(e.title,e.published)
    kept=[]
    for e in sorted(entries,key=lambda x:(x.trust,x.score,x.published,x.entry_id),reverse=True):
        if not index.matches(e.title,e.published):
            kept.append(e);index.add(e.title,e.published)
    return kept


