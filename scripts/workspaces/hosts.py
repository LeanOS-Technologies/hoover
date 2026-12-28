"""Host-native connector, MCP, and visible browser event adapters."""
from model import check,digest,rich,plain,clean
def bind(g,e):
    for k in ('provider','scope','route'):check(e.get(k)==getattr(g,k),'wrong binding')
def tool_read(g,read,roots,budget=500):
    # The host binds read to a reviewed callable, never to an operation in page text.
    todo=list(roots);seen=set()
    if not todo:g.gap('queue','no discovery attempted')
    while todo and g.calls<budget:
        q=todo.pop(0)
        check(q['op'] in ('list','search','get','children','comments','attachments','versions','properties','labels','restrictions','preview'),'not a read')
        k=digest(q)
        if k in seen:g.gap(q['op'],'repeated request');continue
        seen.add(k);g.calls+=1
        e=read(q);bind(g,e)
        check(e['request']==q,'response mismatch')
        if e.get('error'):
            g.gap(q['op'],e['error'])
            if e['error'] in ('login','denied','wrong-scope','retired','site-unavailable'):break
            continue
        for x in e['items']:
            if q['op']=='get':check(str(q['id'])==str(x['id']),'unexpected object')
            if q['op']=='search':g.gap(str(x['id']),'search lead only');continue
            record(g,x)
        if e.get('next'):todo.insert(0,dict(q,cursor=e['next']))
        elif e.get('has_more') or not e.get('exhausted'):g.gap(q['op'],'unknown continuation')
    if todo:g.gap('queue','pending requests')
    return todo

def record(g,x):
    check(x.get('verified') is True,'unverified object')
    k=g.add(x['kind'],x['id'],x.get('title',''),x.get('text',''),x.get('fields'),x.get('version'),x.get('parent'),x.get('coverage','metadata'))
    for rel,target in x.get('links',[]):g.edge(k,rel,target)

def replay(g,doc):
    bind(g,doc)
    if g.route=='browser':
        if doc.get('error'):
            check(not doc.get('items'),'cannot mix failed listing with pages')
            g.gap('browser',doc['error']);return
        for x in doc['items']:
            check(x.get('verified') is True,'wrong page')
            chunks=[];gap=False;seen={};edited=False;previous=[]
            for w in x['windows']:
                check(w['id']==x['id'] and w.get('version')==x.get('version'),'page changed')
                current=w['blocks']
                ids=[b['id'] for b in current]
                check(len(ids)==len(set(ids)) and all(ids),'duplicate or empty block key')
                if chunks and not any(previous[-i:]==ids[:i] for i in range(1,min(len(previous),len(ids))+1)):gap=True
                if any(i in seen and i not in previous for i in ids):gap=True
                previous=ids
                for b in current:
                    if b['id'] in seen:
                        if b['text']!=seen[b['id']]:edited=True;gap=True;g.gap(x['id'],'edited block')
                        continue
                    seen[b['id']]=b['text'];chunks.append(b['text'])
            if edited:continue
            complete=chunks and x.get('start') and x.get('end') and not gap and x.get('continuous') is True
            record(g,dict(x,fields={**x.get('fields',{}),'block_ids':list(seen)},text='\n'.join(chunks),coverage='text' if complete else 'partial-visible'))
        if not doc.get('exhausted'):g.gap('listing','sample or incomplete listing')
    else:
        replies=iter(doc['responses'])
        pending=tool_read(g,lambda q:next(replies),doc['requests'],doc.get('budget',500))
        check(next(replies,None) is None,'unused reply')
        return pending
