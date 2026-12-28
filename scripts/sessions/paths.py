"""Read public message fields only. Never infer a choice between competing leaves."""
def key(v):
    if isinstance(v,dict):v=v.get('$oid') or v.get('$uuid')
    return v if isinstance(v,str) else None

def grok(row):
    c=row.get('conversation') or row
    turns=[]
    gaps=[]
    for item in row.get('responses',c.get('responses',[])):
        r={**item,**item['response']} if isinstance(item.get('response'),dict) else item
        sender=str(r.get('sender','')).lower()
        role='user' if sender in ('human','user') else 'assistant' if sender=='assistant' or sender=='grok' or sender.startswith('grok-') else None
        if not role:gaps.append('unsupported sender')
        date=r.get('create_time',r.get('created_at'))
        if isinstance(date,dict):date=date.get('$date')
        if isinstance(date,dict):date=date.get('$numberLong')
        message=r.get('message',r.get('text',''))
        files=r.get('file_attachments') or r.get('attachments') or []
        if r.get('generated_image_urls') or r.get('image_urls'):files=list(files)+['image']
        turns.append(dict(id=key(r.get('response_id') or r.get('id') or r.get('_id')),
            parent=key(r.get('parent_response_id')),role=role,time=date,
            text=message if isinstance(message,str) else '',attachments=files,
            metadata={'is_visually_hidden_from_conversation':bool(r.get('is_hidden') or r.get('is_thinking'))}))
    return dict(provider='grok',id=key(c.get('conversation_id') or c.get('id') or c.get('_id')),
                title=c.get('title',''),turns=turns,start=True,end=True,continuous=True,gaps=gaps,
                _tip=key(c.get('leaf_response_id') or row.get('leaf_response_id')),_graph='grok')

def graph(x):
    if 'chat_messages' in x:
        nodes=x['chat_messages']
        parents=[key(m.get('parent_message_uuid') or m.get('parent_uuid')) for m in nodes]
        tip=key(x.get('current_leaf_message_uuid') or x.get('leaf_message_uuid'))
    else:
        nodes=x['turns']
        parents=[m.get('parent') for m in nodes]
        tip=x.get('_tip')
    gaps=list(x.get('gaps',[]))
    ids=[key(m.get('uuid') or m.get('id')) for m in nodes]
    if not any(parents) and not tip:
        if len(nodes)>1 and '_graph' in x:gaps.append('unverified Grok ordering')
        return [(None,m) for m in nodes],gaps,0
    if not all(ids) or len(set(ids))!=len(ids):
        return [],gaps+['missing or repeated graph identity'],len(nodes)
    by=dict(zip(ids,zip(nodes,parents)))
    leaves=set(by)-set(parents)
    if not tip and len(leaves)==1:tip=next(iter(leaves))
    if not tip and len(leaves)>1:
        # A connected rooted tree has a unique path until its first fork.
        children={}
        for k,(_,parent) in by.items():
            if parent in (None,'00000000-0000-0000-0000-000000000000'):parent=None
            if parent is not None and parent not in by:
                return [],gaps+['unresolved branch ancestor'],len(nodes)
            children.setdefault(parent,[]).append(k)
        pending=list(children.get(None,[]))
        seen=set()
        while pending:
            k=pending.pop()
            if k in seen:break
            seen.add(k)
            pending.extend(children.get(k,[]))
        if len(seen)==len(by):
            while len(children.get(tip,[]))==1:
                tip=children[tip][0]
            gaps.append('ambiguous leaf, shared prefix only')
    if not tip or tip not in by:
        return [],gaps+['ambiguous or missing branch tip, require selected transcript'],len(nodes)
    seen=set()
    path=[]
    while tip and tip!='00000000-0000-0000-0000-000000000000':
        if tip in seen:return [],gaps+['cyclic path'],len(nodes)
        if tip not in by:
            gaps.append('missing ancestor')
            break
        seen.add(tip)
        m,parent=by[tip]
        path.append((tip,m))
        tip=parent
    return path[::-1],gaps,len(nodes)-len(path)
