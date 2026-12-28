"""Structural checks on host-authenticated bindings. Never infer a grant from source content."""
from sources import *
def string(x):return isinstance(x,str) and x.strip()
def strings(xs):return isinstance(xs,list) and all(string(x) for x in xs)
def admit(c):
    g=c['grant']
    check(strings(g['recipients']) and strings(g['roots']),'malformed grant')
    for k in ('max_entries','max_bytes','max_total','max_units'):
        if k in c:check(type(c[k]) is int and c[k]>0,'resource bound')
    for name,r in c['routes'].items():
        check(name.count('/')==1 and all(string(t) and t not in ('.','..') for t in name.split('/')),'route key')
        parts=Path(r['path']).parts
        check(len(parts)>=6 and '..' not in parts and parts[0] in ('venture','workers','workers-domain') and parts[-4] in ('.agents','.claude') and parts[-3]=='skills' and parts[-1]=='SKILL.md','route location')
        check(parts[0]!='venture' or parts[1:3]==(c['venture'],'workers'),'foreign route')
        check(isinstance(r['definition'],str) and len(r['definition'])==64,'contract evidence')
    for r in c['roots']:
        check(strings(r['for']) and strings(r['formats']) and strings(r.get('exclude',[])) and string(r['path']),'source grant')
        check(all(strings(k) for k in r['allow'].values()),'source class')
    reserved={r['id'] for r in c['roots'] if 'reader' in r}
    public_roots={r['id'] for r in c['roots'] if r.get('presence')}
    check(not public_roots or c.get('presence'),'missing presence review')
    money={r['id'] for r in c['roots'] if r.get('finance')}
    check(not money or c.get('finance'),'missing finance review')
    reserved.update(money)
    technical={r['id'] for r in c['roots'] if r.get('engineering')}
    check(not technical or c.get('engineering'),'missing engineering review')
    reserved.update(technical)
    reserved.update(public_roots)
    for source,anchored in [('tables',False),('mappings',True)]:
        for m in c.get(source,[]):
            check(m['source'].split('/')[0] not in reserved,'reader requires reviewed map')
            check(('at' in m)==anchored and strings(m['for']) and m['facts'] and string(m['source']),'mapping method')
            if not anchored:
                check(all(string(item) and item.startswith('$') for item in m['facts'].values()),'unbound table value')
    for k,ids in c.get('identities',{}).items():check(string(k) and strings(ids),'identity alternatives')
    for route,cues in c.get('cues',{}).items():
        check(route in c['routes'] and strings(cues),'undeclared cues')
    for task in c['tasks']:
        check(string(task['purpose']) and task['route'].split('/')[0] in g['recipients'],'undeclared task recipient')
        for n in task['needs'].values():
            check(type(n.get('required',True)) is bool and type(n.get('many',False)) is bool,'invalid cardinality')
            if n.get('guard',True) is True:
                check(string(n['property']) and string(n['subject']) and strings(n['allow']) and n['allow'],'unqualified need')
            else:check(n['guard'] is None or n['guard'] is False,'unknown guard encoding')
