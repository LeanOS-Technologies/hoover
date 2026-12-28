"""Epistemic facts and scoped joins. No workflow dispatch or business mutation."""
from datetime import datetime
from collections import defaultdict
from sources import *
from catalog import installed
def stamp(t):
    d=datetime.fromisoformat(t.replace('Z','+00:00'));check(d.tzinfo is not None,'offset required');return d
def value(expr,row):
    if isinstance(expr,str) and expr.startswith('$'):return row[expr[1:]]
    return expr
def nonempty(v):return isinstance(v,str) and bool(v.strip())
def extract(c,coverage,units):
    claims={};gaps=[];used=set()
    roles={r['id']:r['allow'] for r in c['roots']}
    for rule in c.get('tables',[])+c.get('mappings',[]):
        loc=rule['source'];root=loc.split('/')[0]
        if loc not in units:
            gaps.append([loc,'source unavailable']);continue
        if 'at' in rule:
            if rule.get('digest')!=coverage[loc]['digest'] or rule['at'] not in units[loc]:
                gaps.append([loc,'remap changed anchor']);continue
            rows=[(rule['at'],units[loc][rule['at']])]
        else:
            check(loc.lower().endswith(('.csv','.tsv','.json','.jsonl','.xlsx')),'prose requires anchors')
            rows=units[loc].items()
        for at,row in rows:
            try:
                if 'at' in rule:
                    excerpt=rule['quote']
                    check(nonempty(excerpt) and excerpt in row[rule.get('field','text')] and nonempty(rule['reviewer']),'unverified quote')
                if any(row.get(k)!=v for k,v in rule.get('where',{}).items()):continue
                subject=value(rule['subject'],row)
                check(nonempty(subject),'subject')
                if 'venture_field' in rule:check(row[rule['venture_field']]==c['venture'],'foreign venture')
                occ=value(rule.get('occurrence',subject),row)
                check(nonempty(occ),'occurrence')
                for prop,expr in rule['facts'].items():
                    try:
                        status=rule['kind'];check(status in ('report','observation','hypothesis','accepted','instruction','confirmation'),'kind')
                        check(status in roles[root].get(prop,[]),'property or status outside mandate')
                        if status in ('accepted','instruction','confirmation'):
                            check(rule.get('authority')==c['authorities'][prop] and nonempty(rule['authority']),'authority')
                        v=value(expr,row);check(nonempty(v) or type(v) in (int,float,bool),'scalar')
                        if 'at' in rule and str(v) not in excerpt:check(nonempty(rule.get('reason')),'explain normalisation')
                        a=value(rule.get('from'),row);b=value(rule.get('until'),row)
                        check(a is None or nonempty(a),'unresolved effective start')
                        check(b is None or nonempty(b),'unresolved effective end')
                        if a and b:check(stamp(a)<stamp(b),'time range')
                        timely=(not a or stamp(a)<=stamp(c['as_of'])) and (not b or stamp(c['as_of'])<stamp(b))
                        rec=dict(venture=c['venture'],subject=subject,property=prop,value=v,unit=rule.get('units',{}).get(prop),kind=status,occurrence=occ,
                                 valid_from=a,valid_until=b,active=timely,authority=rule.get('authority'),audience=sorted(set(rule['for'])&set(next(g['for'] for g in c['roots'] if g['id']==root))))
                        key=digest(rec)
                        evidence=dict(source=loc,at=at,digest=coverage[loc]['digest'],mapping=digest(rule),reviewer=rule.get('reviewer'),quote=rule.get('quote'),reason=rule.get('reason'))
                        links=claims.setdefault(key,dict(**rec,evidence=[]))['evidence']
                        if evidence not in links:links.append(evidence)
                        used.add((loc,at))
                    except (KeyError,ValueError,TypeError) as e:gaps.append([loc,at,prop,str(e)])
            except (KeyError,ValueError,TypeError) as e:gaps.append([loc,at,str(e)])
    return claims,gaps,[[loc,at] for loc,rows in units.items() for at in rows if (loc,at) not in used]
def subjects(c,claims):
    aliases=c.get('identities',{})
    out=defaultdict(list);unresolved={}
    for key,x in claims.items():
        origin=x['subject'];s=origin;seen=set()
        while s in aliases:
            if s in seen or len(aliases[s])!=1:
                unresolved[key]=dict(source=origin,alternatives=aliases[s]);s=None;break
            seen.add(s);s=aliases[s][0];check(nonempty(s),'alias')
        x['resolved']=s
        if s:out[s].append(key)
    return dict(index=dict(out),unresolved=unresolved)
def qualify(c,claims,identity,bindings):
    packets={};uses=defaultdict(list)
    for task in c['tasks']:
        name=task['id'];route=task['route'];owner=route.split('/')[0]
        check(name not in packets and nonempty(name),'duplicate task')
        contract=c['routes'].get(route)
        issues=[];fields={};basis={}
        if not contract:issues.append(['NeedData','route','resolve registered skill'])
        elif bindings.get(route) not in ('bound','export'):issues.append(['NeedData','binding',bindings.get(route,'absent')])
        if contract:
            if not nonempty(task.get('reviewed_by')) or task.get('reviewed_definition')!=contract['definition'] or task.get('reviewed_needs')!=digest(task['needs']):
                issues.append(['NeedData','contract','owner must review actual needs against this definition'])
            for item in contract.get('inputs',[]):
                if item['input'] not in task['needs']:issues.append(['NeedData',item['input'],'bind conditional input'])
                elif item.get('guard','').strip().lower()=='always' and (task['needs'][item['input']].get('guard',True) is not True or not task['needs'][item['input']].get('required',True)):
                    issues.append(['NeedData','contract','mandatory input cannot be waived'])
        check(task['needs'],'empty need set')
        for label,n in task['needs'].items():
            guard=n.get('guard',True)
            if guard is False and nonempty(n.get('reason')):continue
            if guard is not True:issues.append(['NeedData',label,'settle applicability']);continue
            selected=[];suspects=[];unfit=[]
            for k,x in claims.items():
                if x['property']!=n['property'] or owner not in x['audience']:continue
                if x['resolved']!=n['subject']:
                    if k in identity['unresolved'] and (n['subject'] in identity['unresolved'][k]['alternatives'] or x['subject']==n['subject']):suspects.append(k)
                    continue
                if ('disposition' in x and x['disposition'] not in n.get('statuses',[])) or not x['active'] or x['kind'] not in n['allow'] or x['unit']!=n.get('unit') or ('occurrence' in n and x['occurrence']!=n['occurrence']):
                    unfit.append(k);continue
                selected.append(k)
            basis[label]=dict(matches=selected,disputed=suspects,rejected=unfit)
            for k in selected+suspects+unfit:uses[k].append([name,label])
            if suspects:issues.append(['Conflict',label,'resolve identity']);continue
            if not selected:
                if n.get('required',True):issues.append(['NeedData',label,n.get('resume','supply qualified evidence')])
                continue
            groups=defaultdict(set)
            for k in selected:
                x=claims[k];g=x['occurrence'] if n.get('many') and x['kind']!='accepted' else 'one'
                groups[g].add(digest(x['value']))
            if any(len(v)>1 for v in groups.values()):issues.append(['Conflict',label,'reconcile competing values']);continue
            fields[label]=[dict(ref=k,**({'disposition':claims[k]['disposition']} if 'disposition' in claims[k] else {}),**{f:claims[k][f] for f in ('resolved','property','value','kind','unit','occurrence','valid_from','valid_until')}) for k in selected]
        tag='Conflict' if any(x[0]=='Conflict' for x in issues) else 'NeedData' if issues else 'Candidate'
        packets[name]=dict(venture=c['venture'],route=route,purpose=task['purpose'],owner=owner,binding=bindings.get(route,'absent'),tag=tag,fields=fields,open=issues,basis=basis,
                           absent_optional=[k for k,x in task['needs'].items() if not x.get('required',True) and k not in fields],permitted='private input review only',effects=[])
    return packets,dict(uses)
def public(packet,actor,purpose):
    check(packet['owner']==actor and packet['purpose']==purpose,'recipient or purpose outside mandate')
    check(packet['binding'] in ('bound','export'),'unavailable route')
    return {k:v for k,v in packet.items() if k!='basis'}
def links(claims):
    edges=[]
    for k,x in claims.items():
        if x['resolved'] is None:continue
        edges.append([x['resolved'],x['property'],k,x['occurrence']])
    return sorted(edges)
def checkpoint(report):
    # No source payloads in the durable checkpoint.
    claims=report['claims']
    return dict(scope=report['scope'],clock=report['as_of'],config=report['config'],
        files={k:digest(v) for k,v in report['coverage'].items()},
        claims={k:digest(x) for k,x in claims.items()},uses=report['uses'],
        adopted=sorted(k for k,x in claims.items() if x['kind']=='accepted' and x['active']),
        tasks={n:digest([p,report['contracts'].get(p['route']),report['task_specs'][n]]) for n,p in report['packets'].items()})
def diff(old,new):
    d={}
    for section in (('files','claims','tasks','assets','decisions','questions') if 'assets' in new else ('files','claims','tasks')):
        a=old.get(section,{});b=new[section]
        d[section]={k:sorted(s) for k,s in [('added',b.keys()-a.keys()),('removed',a.keys()-b.keys()),('changed',{x for x in a.keys()&b.keys() if a[x]!=b[x]})]}
    if 'operations' in old or 'operations' in new:
        a=old.get('operations',{});b=new.get('operations',{})
        d['operations']=dict(added=sorted(b.keys()-a.keys()),changed=sorted(k for k in a.keys()&b.keys() if a[k]!=b[k]),unobserved=sorted(a.keys()-b.keys()))
    if 'engineering' in old or 'engineering' in new:
        a=old.get('engineering',{});b=new.get('engineering',{})
        d['engineering']=dict(added=sorted(b.keys()-a.keys()),changed=sorted(k for k in a.keys()&b.keys() if a[k]!=b[k]),unobserved=sorted(a.keys()-b.keys()))
    if 'finance' in old or 'finance' in new:
        a=old.get('finance',{});b=new.get('finance',{})
        d['finance']=dict(added=sorted(b.keys()-a.keys()),changed=sorted(k for k in a.keys()&b.keys() if a[k]!=b[k]),unobserved=sorted(a.keys()-b.keys()))
    if 'presence' in old or 'presence' in new:
        a=old.get('presence',{});b=new.get('presence',{})
        d['presence']=dict(added=sorted(b.keys()-a.keys()),changed=sorted(k for k in a.keys()&b.keys() if a[k]!=b[k]),unobserved=sorted(a.keys()-b.keys()))
    if 'engineering' in d:
        from engineering import impact
        d['engineering']['review']=impact(old,new,d['engineering'])
    affected=set(sum(d['tasks'].values(),[]))
    for k in sum(d['claims'].values(),[]):
        for record in [old,new]:affected.update(n for n,_ in record.get('uses',{}).get(k,[]))
    d['review']=sorted(affected)
    d['lost_owner_evidence']=sorted(set(old.get('adopted',[]))-set(new['adopted']))
    return d
