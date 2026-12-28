"""Compile an authorised LeanOS skill export. Source paths are hints, never commands."""
from sources import *
from pathlib import PurePosixPath
def compile_csv(path,venture):
    out={};excluded=0
    for r in csv.DictReader(io.StringIO(read(path,64000000).decode('utf-8-sig'))):
        p=PurePosixPath(r['Source']);t=p.parts
        check(not p.is_absolute() and '..' not in t and len(t)>=6 and t[-4] in ('.claude','.agents') and t[-3]=='skills' and t[-1]=='SKILL.md','invalid skill locator')
        check(t[0] in ('workers','workers-domain','venture'),'unknown shelf')
        if t[0]=='venture' and t[1:3]!=(venture,'workers'):excluded+=1;continue
        name=r['Worker']+'/'+r['Skill'];check(name not in out,'ambiguous worker/skill')
        text=r['Full skill text'];needs=[]
        header='| Input ID | Required iff | Qualification / conversion | Missing or conflicting |'
        if header in text:
            for line in text.split(header,1)[1].strip().splitlines()[1:]:
                if not line.startswith('|'):break
                parts=[x.strip() for x in line.split('|')[1:-1]]
                if len(parts)==4:needs.append(dict(zip(('input','guard','qualification','recovery'),parts)))
        out[name]=dict(path=str(p),definition=digest(text),inputs=needs,admission='verify extracted clauses' if needs else 'manual contract binding',purpose=r['Purpose'])
    return dict(routes=out,excluded=excluded)
def installed(root,bindings):
    # Each binding comes from an authenticated host resolution, not directory inference.
    ans={}
    for name,x in bindings.items():
        try:
            path=PurePosixPath(x['path'])
            check(not path.is_absolute() and '..' not in path.parts and path.name=='SKILL.md' and path.parts[-3]=='skills','invalid route')
            f=plain(root/path);p=f.parents[3]
            check(root in p.parents and path.parts[-4] in ('.claude','.agents'),'invalid package')
            for leaf in ('AGENTS.md','PROFILE.md','INVARIANTS.md'):check(read(p/leaf,4000000).strip(),'empty entry')
            s=read(f,4000000).decode('utf-8-sig').replace('\r\n','\n')
            ans[name]='bound' if digest(s)==x['definition'] else 'changed'
        except Exception as e:ans[name]='missing' if isinstance(e,FileNotFoundError) else 'invalid'
    return ans
