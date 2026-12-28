"""Evidence model. A scan observes, it cannot adopt or execute."""
import json,hashlib,re
from collections import Counter
from urllib.parse import urlsplit,urlunsplit

def check(ok,message):
    if not ok:raise ValueError(message)
def digest(v):
    return hashlib.sha256(json.dumps(v,sort_keys=True,ensure_ascii=False,allow_nan=False,separators=(',',':')).encode()).hexdigest()
def pairs(p):
    check(len(dict(p))==len(p),'duplicate key')
    return dict(p)
def decode(b):return json.loads(b,object_pairs_hook=pairs)
def clean(v):
    if isinstance(v,dict):
        return {k:clean(x) for k,x in v.items() if k.lower() not in ('authorization','cookie','access_token','refresh_token','verification_token','password','secret')}
    if isinstance(v,list):return [clean(x) for x in v]
    if isinstance(v,str):
        def safe(m):
            u=urlsplit(m[0])
            return urlunsplit((u.scheme,u.netloc.split('@')[-1],u.path,'',''))
        return re.sub(r'https?://[^\s<>"\]]+',safe,v)
    return v
def rich(r):return ''.join(x.get('plain_text',x.get('text',{}).get('content','')) for x in r)
def plain(x):
    if isinstance(x,str):return x
    if isinstance(x,list):return '\n'.join(map(plain,x))
    if not isinstance(x,dict):return ''
    if 'text' in x and isinstance(x['text'],str):return x['text']
    sep='' if x.get('type') in ('paragraph','heading') else '\n'
    return sep.join(plain(y) for y in x.get('content',[]))
class Graph:
    def __init__(self,provider,scope,route):
        check(provider in ('notion','confluence') and scope.strip(),'invalid scope')
        self.provider=provider;self.scope=scope;self.route=route
        self.nodes={};self.gaps=[];self.links=[];self._edges=set();self.duplicates=0;self.calls=0
    def gap(self,key,why):
        item=[str(key),why]
        if item not in self.gaps:self.gaps.append(item)
    def ref(self,kind,id):
        check(id is not None and str(id).strip() and kind,'missing identity')
        id=str(id)
        if self.provider=='notion' and re.fullmatch('[a-fA-F0-9-]{32,36}',id):id=id.lower().replace('-','')
        return kind+':'+id
    def add(self,kind,id,title='',body='',fields=None,version=None,parent=None,coverage='text'):
        k=self.ref(kind,id)
        v=clean(dict(title=str(title or ''),text=body,fields=fields or {},version=version,coverage=coverage,parent=parent))
        check(isinstance(body,str),'invalid text')
        h=digest([self.provider,self.scope,k,v])
        if k in self.nodes:
            prev=self.nodes[k]
            if h in [prev['digest'],*prev.get('variants',{})]:self.duplicates+=1
            else:
                prev.setdefault('variants',{})[h]=v
                self.gap(k,'multiple observations, resolve before reliance')
        else:self.nodes[k]=dict(v,digest=h)
        if parent:self.edge(k,'inside',parent)
        if coverage!='text':self.gap(k,coverage)
        return k
    def edge(self,source,relation,target):
        e=[source,str(relation),clean(target)]
        check(all(isinstance(s,str) and s for s in e),'invalid edge')
        if tuple(e) not in self._edges:
            self._edges.add(tuple(e));self.links.append(e)
    def finish(self,prior=None,claims=None):
        key=[self.provider,self.scope,self.route]
        prior=prior or {}
        check(not prior or prior['binding']==key,'scope or route mismatch')
        index={}
        for edge in self.links:index.setdefault(edge[0],[]).append(edge)
        now={k:digest([v['digest'],sorted(v.get('variants',{})),sorted(index.get(k,[]))]) for k,v in self.nodes.items()}
        old=prior.get('seen',{})
        delta=dict(added=sorted(now.keys()-old.keys()),unobserved=sorted(old.keys()-now.keys()),
                   changed=sorted(k for k in now.keys()&old.keys() if old[k]!=now[k]))
        rows=[];seen=set()
        for c in claims or []:
            check(all(isinstance(c.get(k),str) and c[k].strip() for k in ('id','key','digest','quote','subject','property','value','status','authority','interval','owner','next')),'incomplete claim')
            n=self.nodes[c['key']]
            check(c['id'] not in seen and n['digest']==c['digest'] and not any(x in c['quote'] for x in ('?token=','?signature=')) and not n.get('variants') and c['quote'] in n['text'],'stale, disputed or unquoted evidence')
            check(c['status'] in ('reported','proposed','decision-candidate','obligation-candidate','rejected','conflict','gap','superseded'),'invalid disposition')
            seen.add(c['id']);rows.append(dict(c,kind='report',adopted=False))
        groups={}
        for r in rows:groups.setdefault((r['subject'],r['property'],r['interval']),[]).append(r)
        review=[[r['id'] for r in group] for group in groups.values() if len(set(r['value'] for r in group))>1]
        for node in self.nodes:
            seen_parents=set()
            while node in self.nodes:
                if node in seen_parents:
                    self.gap(node,'containment cycle');break
                if len(seen_parents)>100:
                    self.gap(node,'verify deep ancestry');break
                seen_parents.add(node);node=self.nodes[node]['parent']
        unresolved=sorted({e[2] for e in self.links if e[2] not in self.nodes})
        access=any(v in ('site-unavailable','login','retired','denied','wrong-scope','HTTP 403','HTTP 401') for _,v in self.gaps)
        state='access-blocked' if access else 'observed' if self.nodes else 'unknown' if self.gaps else 'empty-returned-scope'
        return dict(binding=key,state=state,inventory=dict(Counter(k.split(':',1)[0] for k in self.nodes)),nodes=self.nodes,edges=self.links,unresolved=unresolved,gaps=self.gaps,duplicates=self.duplicates,
                    calls=self.calls,account_total=None,delta=delta,progress=dict(binding=key,seen={**old,**now}),records=rows,review=review)
