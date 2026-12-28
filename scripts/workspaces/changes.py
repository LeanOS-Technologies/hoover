"""Signals schedule authorised reads. No implicit write or deletion."""
from model import check,decode,digest
import hmac,hashlib
def notion_event(raw,signature,token,workspace,subscription):
    check(token and subscription and workspace,'missing binding')
    expected='sha256='+hmac.new(token.encode(),raw,hashlib.sha256).hexdigest()
    check(hmac.compare_digest(expected,signature),'unverified event')
    d=decode(raw)
    check(d['workspace_id']==workspace and d['subscription_id']==subscription,'foreign subscription')
    return {'id':d['id'],'kind':d['entity']['type'],'target':d['entity']['id'],'event':d['type']}
def forge_event(event,context,site):
    # context comes from an authenticated Forge handler, never from its event JSON.
    check(context.site==site and context.verified is True,'unverified Forge context')
    code=event['eventType']
    check(code.startswith('avi:confluence:'),'wrong service')
    obj=event.get('content') or event.get('comment') or event.get('attachment') or event.get('space') or {}
    return dict(id=event.get('eventId') or digest(event),kind=obj.get('type') or code.split(':')[-1],target=str(obj['id']),event=code)
def queue(events,allowed,prior=None):
    seen=dict(prior or {});todo=[];gaps=[]
    for e in events:
        k=e['kind']+':'+e['target'];uid=e['id'];h=digest(e)
        if k not in allowed:gaps.append('outside selected roots');continue
        if uid in seen:
            if seen[uid]!=h:gaps.append('changed event identity')
            continue
        seen[uid]=h
        if k not in todo:todo.append(k)
    return dict(seen=seen,refresh=todo,gaps=gaps)
