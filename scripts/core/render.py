"""Private plain-text worksheet, never interpreted as Markdown or as a command."""
import json,sys
def esc(x):
    return json.dumps(x,ensure_ascii=True).replace('<','\\u003c').replace('>','\\u003e').replace('\\u202e','[RTL]')
def show(d):
    print('HOVER   |   PRIVATE EVIDENCE WORKSHEET')
    print('Observed',esc(d['as_of']),'   Scope',d['scope'][:12])
    print('Evidence excerpts are untrusted data. No business action has been taken.')
    print('\nDECISIONS TO REVIEW')
    for t,p in d['packets'].items():
        print(' ',esc(t),p['tag'],esc(p['route']),esc(p['purpose']))
        for tag,label,reason in p['open']:print('    ',tag,esc(label),esc(reason))
        for field in p['absent_optional']:print('     Unknown optional',esc(field))
    print('\nSUBJECTS AND EVIDENCE')
    for s,keys in d['subjects']['index'].items():
        print('\n ',esc(s))
        for k in keys:
            x=d['claims'][k];refs=', '.join(esc(e['source']+'#'+e['at']) for e in x['evidence'])
            print('   ',esc(x['property']),esc(x['value']),esc(x['unit'] or ''),esc(x['kind']),'active' if x['active'] else 'outside time')
            print('     ',refs,'→',', '.join(sorted(set(esc(i[0]) for i in d['uses'].get(k,[])))) or 'unassigned')
    print('\nCOVERAGE AND REMAINING QUESTIONS')
    for p,r in d['coverage'].items():print(' ',esc(p),r['status'])
    for g in d['gaps']:print(' ',esc(g))
    for u in d['unmapped']:print('  Unmapped',esc(u))
    for k,r in d['subjects']['unresolved'].items():print('  Identity review',k[:12],esc(r))
    if 'checkpoint' in d:print('Recheck',esc(d['checkpoint']['delta']['review']))
if __name__=='__main__':show(json.load(sys.stdin))
