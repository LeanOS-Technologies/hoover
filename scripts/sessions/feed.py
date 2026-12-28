"""Browser-visible, numbered feeds. Coordinates are observations, never identities."""
from collections import Counter,defaultdict
from sessions import ident,require
import re

def signature(m):
    # No fuzzy joins. Ignore incidental whitespace only for window alignment.
    return ident([m['role'],' '.join(m['text'].split()),m.get('attachments',[])])

def index_window(e):
    n=e['total']
    require(type(n)==int and 0<n<=1000000 and e.get('verified') is True,'unverified viewport')
    result={}
    for x in e['turns']:
        i=x['position']
        require(type(i)==int and 1<=i<=n and i not in result,'invalid position')
        require(x.get('role') in ('user','assistant','unknown') and isinstance(x.get('text'),str),'unsupported message')
        require(not any(x.get(k) for k in ('hidden','is_hidden','channel','metadata','author')),'private or mixed content')
        m={k:x[k] for k in ('role','text','time','attachments','source_id') if k in x}
        require(isinstance(m.get('attachments',[]),list) and all(isinstance(v,str) and '?' not in v and '/' not in v for v in m.get('attachments',[])),'use safe filenames')
        require('source_id' not in m or isinstance(m['source_id'],str) and m['source_id'].strip(),'bad message key')
        result[i]=m
    require(result,'empty viewport')
    return n,result

def align(old,new,delta):
    pairs=[(v,new[i+delta]) for i,v in old.items() if i+delta in new]
    if not pairs:return False
    counts=[Counter(map(signature,d.values())) for d in (old,new)]
    for a,b in pairs:
        if signature(a)!=signature(b):return False
        if a.get('source_id') and b.get('source_id') and a['source_id']!=b['source_id']:return False
    return any((a.get('source_id') and a['source_id']==b.get('source_id')) or
               (a['text'].strip() and all(c[signature(a)]==1 for c in counts)) for a,b in pairs)

def ranges(xs):
    out=[]
    for i in xs:
        if out and out[-1][1]+1==i:out[-1][1]=i
        else:out.append([i,i])
    return out

def assemble(frames):
    branch=frames[0].get('branch','active')
    data={}; n=0; top=bottom=0;log=[];gaps=set();duplicates=0;stale=0
    for e in frames:
        require(e.get('branch','active')==branch,'changed branch')
        total,new=index_window(e)
        before=len(data)
        if n and total!=n:
            delta=total-n
            if delta>0 and align(data,new,delta):
                data={i+delta:m for i,m in data.items()}
                log.append([n,total,'prepend'])
            else:
                log.append([n,total,'restart'])
                data={}
                gaps.add('count changed without verified overlap')
            top=bottom=0
        n=total
        for i,m in new.items():
            if i in data:
                prev=data[i]
                if signature(prev)!=signature(m) or any(prev.get(k) and m.get(k) and prev[k]!=m[k] for k in ('source_id','time')):
                    gaps.add('conflicting window')
                else:
                    duplicates+=1
                    m={**prev,**m}
            data[i]=m
        if e.get('earlier') is True and e.get('top') is True:top=0
        if e.get('later') is True and e.get('bottom') is True:bottom=0
        if e.get('top') is True and e.get('earlier') is False and 1 in new:top+=1
        if e.get('bottom') is True and e.get('later') is False and n in new:bottom+=1
        stale=stale+1 if len(data)==before and not e.get('top') and not e.get('bottom') else 0
    missing=ranges(i for i in range(1,n+1) if i not in data)
    turns=[];tokens={i:signature(m) for i,m in data.items()}
    freq=Counter(tokens.values());keys=set();unread=[];provisional=0
    for i,m in sorted(data.items()):
        if not m['text'].strip() or m['role']=='unknown':
            unread.append(i);continue
        mid=m.get('source_id')
        if not mid:
            provisional+=1
            sig=tokens[i]
            if freq[sig]>1:
                sig=ident([tokens.get(i-1),sig,tokens.get(i+1)])
            mid='visible-'+ident([branch,sig])
        if mid in keys:gaps.add('ambiguous repeated identity')
        keys.add(mid)
        turns.append(dict(m,id=mid))
    if missing:gaps.add('missing ranges')
    if unread:gaps.add('unread entries')
    if top<2 or bottom<2:gaps.add('unconfirmed boundary')
    if stale>=2 and gaps:gaps.add('stalled')
    conflict=bool(gaps.intersection({'conflicting window','ambiguous repeated identity','count changed without verified overlap'}))
    if conflict:turns=[]
    action=('restart' if conflict else 'stalled' if 'stalled' in gaps else 'seek-start' if top<2 else
            'fill' if missing else 'seek-end' if bottom<2 else 'review' if gaps else 'done')
    return dict(turns=turns,start=top>=2,end=bottom>=2,continuous=not missing and not conflict,
                gaps=sorted(gaps),branch=branch),dict(total=n,observed=len(data),missing=missing,
                unread=unread,changes=log,duplicates=duplicates,provisional=provisional,
                coverage='partial' if gaps else 'full-visible',next=action,target=missing[0] if missing else None)

def rank(text,policy):
    norm=lambda x:' '.join(x.casefold().split())
    body=norm(text)
    def hits(field):
        return [s for s in policy.get(field,[]) if norm(s) and norm(s) in body]
    direct,context,noise=map(hits,('direct','context','noise'))
    label='direct' if direct else 'review' if context and noise else 'related' if context else 'incidental' if noise else 'unknown'
    return dict(label=label,direct=direct,context=context,noise=noise)

def assets(job,frames,events):
    # References, previews and examined bytes have distinct status.
    refs={}
    for f in frames:
        for m in f['turns']:
            for name in m.get('attachments',[]):
                k=(signature(m),name)
                refs.setdefault(k,dict(name=name,parent=k[0],status='reference'))
    for e in events:
        k=e['parent'],e['name']
        require(k in refs and e.get('verified') is True,'unbound asset')
        state=e['status']
        require(state in ('blocked','missing','preview','complete-text','examined-bytes'),'invalid asset state')
        row=dict(name=k[1],parent=k[0],status=state)
        if state in ('preview','complete-text'):
            require(isinstance(e.get('text'),str) and e['text'].strip(),'empty preview')
            require(state!='complete-text' or e.get('boundaries') is True,'unknown preview limits')
            row.update(digest=ident(e['text']),characters=len(e['text']),relevance=rank(e['text'],job.get('topics',{})))
        if state=='examined-bytes':
            require(re.fullmatch('[a-f0-9]{64}',e.get('sha256','')) and type(e.get('bytes'))==int and e['bytes']>=0,'missing byte witness')
            row.update(sha256=e['sha256'],bytes=e['bytes'])
        if refs[k]['status']!='reference':row['prior']=refs[k]
        refs[k]=row
    return list(refs.values())

def normalize(job,events):
    by=defaultdict(list);files=defaultdict(list);legacy=set();out=[];reports={};leads={}
    for e in events:
        kind=e['kind']
        if kind=='page':
            for k,s in e.get('snippets',{}).items():
                require(k in e['keys'],'unbound snippet')
                leads.setdefault(k,[]).append(rank(s,job.get('topics',{})))
        if kind=='asset':require(e['id'] in by,'asset before viewport')
        if kind in ('viewport','asset'):
            (by if kind=='viewport' else files)[e['id']].append(e)
            if kind=='viewport' and len(by[e['id']])==1:out.append(e)
        else:
            if kind=='window':legacy.add(e['id'])
            out.append(e)
    require(not (legacy & by.keys()) and files.keys()<=by.keys(),'mixed format or orphan asset')
    for k,frames in by.items():
        body,stats=assemble(frames)
        stats['assets']=assets(job,frames,files[k])
        stats['asset_counts']=dict(Counter(a['status'] for a in stats['assets']))
        stats['relevance']=rank(' '.join(m['text'] for m in body['turns']),job.get('topics',{}))
        reports[k]=(body,stats)
    return out,reports,leads
