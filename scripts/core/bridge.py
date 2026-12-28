"""One decision per subject property. Native bindings are public, reviewed and local."""
from estate import ident,check,digest,plain,read,finding,stamp
from catalog import installed
from collections import defaultdict
from decimal import Decimal
from pathlib import PurePosixPath
def slot(s,p):return digest([s,p])
def pathcheck(path):
    parts=path.split('/')
    check(all(ident(x) and not x.startswith('.') for x in parts) and parts[0] not in ('assets','originals','manifest.json','fallback'),'invalid native location')
    return path
def convert(x,adapter):
    value=x['value']
    if adapter=='identity':return value
    if adapter=='iso-date':
        from datetime import date
        return date.fromisoformat(value).isoformat()
    if adapter=='decimal-string':
        q=Decimal(str(value));check(q.is_finite() and abs(q)<10**18 and q.as_tuple().exponent>=-6,'decimal')
        return format(q,'f')
    raise ValueError('unapproved conversion')
def capabilities(c,base):
    status={};bindings={}
    if c.get('strategy','adaptive')=='standalone':return status,bindings
    for capability in c.get('capabilities',[]):
        owner=ident(capability['owner']);key=ident(capability['id'])
        check(key not in status,'duplicate adapter')
        status[key]='unavailable'
        try:
            check(c['mode']=='installed' and owner in c['grant']['recipients'],'no installation')
            root=plain(base/c['installed_root'])
            route=capability['route'];check(route.split('/')[0]==owner,'owner mismatch')
            item=c['routes'][route]
            bound=installed(root,{route:item})[route]
            if bound!='bound':status[key]=bound;continue
            p=plain(root/item['path']).parents[3];contract=PurePosixPath(capability['contract'])
            check(not contract.is_absolute() and contract.parts[0]=='contracts' and '..' not in contract.parts,'contract frame')
            actual=digest(read(p/contract,4000000))
            if actual!=capability['contract_digest']:status[key]='contract-changed';continue
            pathcheck(capability['target'])
            check(capability.get('reviewer') and capability['reviewed_map']==digest(capability['map']),'mapping review required')
            status[key]='available';bindings[key]=capability
        except Exception:status[key]='unavailable'
    return status,bindings
def project(c,r,b,base):
    strategy=c.get('strategy','adaptive');check(strategy in ('integrated','adaptive','standalone'),'strategy')
    status,bindings=capabilities(c,base)
    projections={};plans={};grants=c.get('ownership',{})
    tasks=r['packets']
    for subject,obj in b['objects'].items():
        for prop,ids in obj['properties'].items():
            key=slot(subject,prop);existing=grants.get(key,{});authority=existing.get('owner','venture-owner')
            choices=[];residue=[]
            for cid,cap in bindings.items():
                for rule in cap['map']:
                    if prop!=rule['property'] or rule['subject']!=subject:continue
                    t=tasks.get(rule['task'])
                    if not t or t['route']!=cap['route'] or t['tag']!='Candidate' or t['binding']!='bound':
                        residue.append([cid,'needs qualified task']);continue
                    selected=[x['ref'] for x in t['fields'].get(rule['input'],[]) if x['ref'] in ids]
                    active=[i for i in ids if r['claims'][i]['active'] and r['claims'][i]['kind'] in rule['allow']]
                    if not selected or set(selected)!=set(active) or any(r['claims'][i]['unit']!=rule.get('unit') for i in selected):
                        residue.append([cid,'loss, audience, unit or status mismatch']);continue
                    try:
                        mapped=[dict(ref=i,**({'disposition':r['claims'][i]['disposition']} if 'disposition' in r['claims'][i] else {}),value=convert(r['claims'][i],rule.get('adapter','identity')),occurrence=r['claims'][i]['occurrence'],kind=r['claims'][i]['kind'],unit=r['claims'][i]['unit']) for i in selected]
                        choices.append(dict(id=cid,owner=cap['owner'],target=cap['target'],field=ident(rule['field']),values=mapped,task=rule['task'],contract=cap['contract_digest'],definition=c['routes'][cap['route']]['definition'],mapping=cap['reviewed_map']))
                    except Exception:residue.append([cid,'conversion rejected'])
            state='standalone' if strategy!='integrated' else 'unbound'
            entry=dict(subject=subject,property=prop,refs=ids,owner=authority,residue=residue)
            if len(choices)>1:state='conflict'
            elif len(choices)==1:
                match=choices[0];entry['candidate']=match;state='compatible'
                # Exact review is invalidated by changed support or contract.
                proof=digest([r['scope'],subject,prop,authority,match,existing,r['task_specs'][match['task']],[r['claims'][i] for i in ids]])
                if authority==match['owner'] and existing.get('receipt') and existing.get('contract')==match['contract'] and native_receipt(c,base,key,entry):state='native'
                else:
                    plans[key]=dict(proof=proof,source=authority,destination=match['owner'],target=match['target'],contract=match['contract'],subject=subject,property=prop)
                    decision=c.get('approvals',{}).get(key,{})
                    if decision and decision.get('proof')==proof and decision.get('by')==authority and decision.get('accepted_by')==match['owner'] and c['grant'].get('adopt') is True:
                        state='approved-candidate'
                    elif decision:state='stale-approval'
            if existing and state not in ('native','approved-candidate'):
                entry['preserve_owner']=True
            if state in ('approved-candidate','native'):
                v=entry['candidate']
                entry['record']=dict(key=key,venture=c['venture'],subject=subject,property=prop,field=v['field'],values=v['values'],contract=v['contract'],owner=v['owner'])
            entry['state']=state;projections[key]=entry
    for key,record in grants.items():
        if key not in projections:finding(b['findings'],'ownership',key,'undiscovered',record['owner'],'Recheck prior obligation without deleting its record')
    used=defaultdict(list)
    for k,x in projections.items():
        if 'candidate' in x:
            v=x['candidate'];used[(v['target'].casefold(),x['subject'],v['field'].casefold())].append(k)
    for group in used.values():
        if len(group)>1:
            for k in group:projections[k]['state']='conflict';projections[k].pop('record',None);plans.pop(k,None)
    for key,x in projections.items():
        if x['state'] in ('conflict','stale-approval','unbound') or x.get('preserve_owner'):
            finding(b['findings'],'capability',key,x['state'],x['owner'],'Resolve installed authority and compatible representation')
    b.update(strategy=strategy,capabilities=status,projection=projections,adoption=plans)

def native_receipt(c,base,key,entry):
    """Compare an already adopted record at an independently bound read target."""
    current=c.get('ownership',{}).get(key,{})
    v=entry['candidate']
    expected=dict(key=key,venture=c['venture'],subject=entry['subject'],property=entry['property'],field=v['field'],values=v['values'],contract=v['contract'],owner=v['owner'])
    try:
        directory=plain(base/c['adopted_root'])
        location=plain(directory/v['target']/(key+'.json'))
        check(directory in location.parents and current['receipt']==digest(expected),'receipt mismatch')
        from sources import parse
        check(parse(read(location,4000000))==expected,'native mismatch')
        return True
    except Exception:return False
