"""Scoped offline chat reader. No network, browser, credential or installation access."""
import argparse, json, hashlib, re, sys, zipfile, os, tempfile, shutil
from pathlib import Path
from paths import grok,graph
LIMIT=192*1024*1024
def require(x,why):
    if not x: raise ValueError(why)
def canonical(data):
    return json.dumps(data,ensure_ascii=False,sort_keys=True,separators=(',',':'),allow_nan=False)
def ident(data):
    return hashlib.sha256(canonical(data).encode()).hexdigest()
def pairs(rows):
    d=dict(rows);require(len(d)==len(rows),'duplicate JSON key');return d
def decode(b):
    return json.loads(b.decode('utf-8-sig'),object_pairs_hook=pairs)
def documents(p):
    require(p.is_file() and not p.is_symlink(),'regular input required')
    if zipfile.is_zipfile(p):
        with zipfile.ZipFile(p) as z:
            members=[m for m in z.infolist() if re.fullmatch(r'(?:conversations(?:[-_]\d+)?|prod-grok-backend)\.json',m.filename.split('/')[-1],re.I)]
            require(members and len(set(x.filename for x in members))==len(members),'missing or duplicate conversation members')
            require(sum(m.file_size for m in members)<=LIMIT,'use smaller exported batches')
            for m in sorted(members,key=lambda m:m.filename):
                yield decode(z.read(m))
    else:
        require(p.stat().st_size<=LIMIT,'use smaller batches')
        yield decode(p.read_bytes())
def threads(p):
    for data in documents(p):
        if isinstance(data,dict): data=data.get('conversations',[data])
        require(isinstance(data,list),'expected a conversation list')
        for x in data:
            require(isinstance(x,dict),'unsupported item')
            if 'responses' in x or isinstance(x.get('conversation'),dict) and 'responses' in x['conversation']:
                x=grok(x)
                provider='grok'
            elif isinstance(x.get('mapping'),dict): provider='chatgpt'
            elif isinstance(x.get('chat_messages'),list):provider='claude'
            elif isinstance(x.get('turns'),list):provider=x.get('provider','browser')
            else:raise ValueError('unrecognized thread schema')
            key=x.get('conversation_id') or x.get('uuid') or x.get('id')
            require(isinstance(key,str) and key and isinstance(provider,str),'missing provider or stable thread ID')
            yield provider+'/'+key,x
def unpack(x):
    if 'chat_messages' in x or x.get('_graph')=='grok':return graph(x)
    issues=[];items=[];other=0
    if 'mapping' in x:
        m=x['mapping'];cur=x.get('current_node');seen=set()
        if not cur:issues.append('unknown active branch')
        while cur:
            if cur in seen or cur not in m:
                issues.append('cycle or missing parent');break
            seen.add(cur);n=m[cur];msg=n.get('message')
            if msg:items.append((cur,msg))
            cur=n.get('parent')
        items.reverse()
        other=sum(bool(v.get('message')) for k,v in m.items() if k not in seen)
    else:
        items=[(None,v) for v in x.get('chat_messages',x.get('turns',[]))]
        if 'turns' in x:
            if not (x.get('start') is True and x.get('end') is True and x.get('continuous') is True):
                issues.append('visible boundaries or continuity not established')
            issues.extend(str(y) for y in x.get('gaps',[]))
        elif any(v.get('parent_message_uuid') or v.get('parent_uuid') for _,v in items):
            issues.append('check Claude parent relationships before merging alternatives')
    return items,issues,other
def extract(m):
    role=(m.get('author') or {}).get('role') if isinstance(m.get('author'),dict) else None
    role=role or m.get('sender') or m.get('role')
    if role=='human':role='user'
    if m.get('is_hidden') or m.get('is_visually_hidden_from_conversation'):return None
    meta=m.get('metadata') or {}
    if role not in ('user','assistant') or meta.get('is_visually_hidden_from_conversation') or m.get('channel') in ('analysis','thoughts','commentary'):return None
    parts=m.get('content')
    unresolved=False
    if isinstance(parts,dict):
        if parts.get('content_type','text') not in ('text','multimodal_text'):return (role,'',[],True)
        parts=parts.get('parts',[])
    if isinstance(parts,str):parts=[parts]
    text=[]
    for part in parts or []:
        if isinstance(part,str):text.append(part)
        elif isinstance(part,dict) and part.get('type') in ('text','output_text') and isinstance(part.get('text'),str):text.append(part['text'])
        elif isinstance(part,dict) and part.get('type') in ('thinking','redacted_thinking','tool_use','tool_result'):continue
        else:unresolved=True
    body='\n'.join(text) if parts else m.get('text') or ''
    require(isinstance(body,str),'invalid message text')
    refs=[]
    for label in (m.get('attachments'),m.get('files'),meta.get('attachments')):
        for f in label or []:
            if isinstance(f,dict):f=f.get('file_name') or f.get('name') or 'unnamed attachment'
            refs.append(str(f).split('/')[-1].split('?')[0][:240])
    return role,body,refs,unresolved
def collect(paths,scope,selected,all_threads=False):
    inventory={};events={};duplicates=0
    for path in paths:
        for key,x in threads(path):
            if not all_threads and key not in selected:continue
            items,gaps,branches=unpack(x)
            row=inventory.setdefault(key,dict(title=x.get('title') or x.get('name') or '',issues=[],alternate_nodes=0,turns=[]))
            row['issues'].extend(gaps);row['alternate_nodes']=max(row['alternate_nodes'],branches)
            if branches:row['issues'].append('alternate nodes excluded')
            for position,(node,m) in enumerate(items,1):
                content=extract(m)
                if content is None:continue
                role,body,refs,unknown=content
                mid=m.get('id') or m.get('uuid') or node
                if not mid:
                    mid='local-'+str(position)+'-'+ident([role,body])[:12]
                    row['issues'].append('local fallback ID, review overlap')
                if not body.strip() or unknown:row['issues'].append('missing or non-text content at '+str(mid))
                if refs:row['issues'].append('unread attachment references at '+str(mid))
                anchor=ident([scope,key,mid])
                e=dict(scope=scope,thread=key,message=str(mid),speaker=role,time=m.get('create_time',m.get('created_at',m.get('time'))),text=body,attachments=refs)
                h=ident(e)
                if anchor in events:
                    if events[anchor]['digest']==h:duplicates+=1;continue
                    row['issues'].append('changed message identity '+str(mid)+' requires separate review')
                    events[anchor]['disputed']=True
                    anchor=ident([anchor,h]);e['disputed']=True
                    if anchor in events:duplicates+=1;continue
                events[anchor]=dict(**e,anchor=anchor,digest=h)
                row['turns'].append(anchor)
    for k,r in inventory.items():
        if not r['turns']:r['issues'].append('no readable messages')
        r['issues']=sorted(set(r['issues']))
        r['coverage']='partial' if r['issues'] else 'supplied-text-only'
    return dict(scope=scope,threads=inventory,not_found=sorted(set(selected)-inventory.keys()),duplicates=duplicates),events
def reconcile(old,index,events):
    require(not old or old['scope']==index['scope'],'scope mismatch')
    before=old.get('observed',{});now={k:v['digest'] for k,v in events.items()}
    diff=dict(added=sorted(now.keys()-before.keys()),changed=sorted(k for k in now.keys()&before.keys() if now[k]!=before[k]),unobserved=sorted(before.keys()-now.keys()))
    prior=old.get('threads',{})
    current={k:ident(v['turns']) for k,v in index['threads'].items()}
    changed_order=[k for k in current if k in prior and prior[k]!=current[k]]
    return dict(scope=index['scope'],observed={**before,**now},delta=diff,threads={**prior,**current},changed_paths=changed_order)
def business(events,claims):
    rows=[];ids=set()
    for x in claims:
        k=x['id'];require(isinstance(k,str) and k and k not in ids,'duplicate record')
        ids.add(k)
        require(all(isinstance(x.get(v),str) and x[v].strip() for v in ('subject','property','value','status','quote','anchor','digest')),'missing record fields')
        e=events[x['anchor']]
        require(e['digest']==x['digest'] and x['quote'] in e['text'] and not e.get('disputed'),'stale or disputed passage')
        require(x['status'] in ('proposal','user-decision','reported-event','reported-result','rejected','superseded','gap','conflict','commitment-candidate','open-question','constraint','proposed-action'),'unknown disposition')
        require(x['status']!='user-decision' or e['speaker']=='user','assistant cannot decide for owner')
        rows.append({**{f:x[f] for f in ('id','subject','property','value','status','anchor','digest','quote')},'thread':e['thread'],'speaker':e['speaker'],'message':e['message'],'kind':'report'})
    return rows
def main():
    a=argparse.ArgumentParser()
    a.add_argument('inputs',nargs='+',type=Path);a.add_argument('--scope',required=True)
    s=a.add_mutually_exclusive_group(required=True)
    s.add_argument('--find',action='append',help='authorised title/body substring, OR across repeats')
    s.add_argument('--list',action='store_true');s.add_argument('--thread',action='append');s.add_argument('--all-in-scope',action='store_true')
    a.add_argument('--prior',type=Path);a.add_argument('--claims',type=Path);a.add_argument('--out',type=Path)
    q=a.parse_args()
    require(q.scope.strip(),'empty scope')
    if q.find:require(all(v.strip() for v in q.find),'empty search')
    if q.list or q.find:
        for p in q.inputs:
            for k,x in threads(p):
                title=x.get('title') or x.get('name') or ''
                if q.find:
                    items,gaps,other=unpack(x)
                    public=[t[1] for _,m in items if (t:=extract(m))]
                    if not any(term.casefold() in value.casefold() for value in [title,*public] for term in q.find if term.strip()):
                        if gaps or other or not public:print(canonical(dict(key=k,review='coverage gap')),file=sys.stderr)
                        continue
                print(canonical(dict(key=k,title=title)))
        return
    require(q.out and q.out.parent.is_dir() and not q.out.exists(),'fresh private output required')
    index,events=collect(q.inputs,q.scope,q.thread or [],q.all_in_scope)
    checkpoint=reconcile(decode(q.prior.read_bytes()) if q.prior else {},index,events)
    records=business(events,decode(q.claims.read_bytes())) if q.claims else []
    q.out.mkdir(mode=0o700)
    try:
        for name,data in [('inventory',index),('progress',checkpoint),('evidence',list(events.values())),('records',records)]:
            with (q.out/(name+'.json')).open('x',encoding='utf8') as f:json.dump(data,f,ensure_ascii=False,indent=2,allow_nan=False)
        (q.out/'READY').write_text(ident(index))
    except BaseException:
        shutil.rmtree(q.out);raise
    print(canonical(dict(threads=len(index['threads']),messages=len(events),missing=len(index['not_found']),partial=sum(bool(x['issues']) for x in index['threads'].values()),validated_records=len(records))))
if __name__=='__main__':
    os.umask(0o077)
    try:main()
    except Exception as e:
        print('Stopped:',type(e).__name__,str(e) if type(e)==ValueError else 'check authorised input and output',file=sys.stderr)
        sys.exit(2)
