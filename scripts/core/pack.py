"""Immutable private exports, dependency checking and complete-volume recovery."""
import os,tempfile,zipfile,json,hashlib,shutil,stat,unicodedata,re
from pathlib import Path
from sources import digest,plain,check,overlaps,parse
from media import fingerprint
from estate import ident
def encode(x):return (json.dumps(x,ensure_ascii=False,indent=2,sort_keys=True,allow_nan=False)+'\n').encode()
def safe(n):
    check('\\' not in n and ':' not in n and all(x not in ('','.','..') and not x.endswith((' ','.')) for x in n.split('/')),'unsafe archive member')
    return unicodedata.normalize('NFC',n).casefold()
def sheet(b,report):
    lines=['HOOVER    |    PRIVATE BUSINESS REGISTER',report['as_of'],'','WORKER INPUTS']
    for k,p in report['packets'].items():lines.append(f"{k}   {p['tag']}   {p['route']}")
    lines+=['','OBJECTS']
    for name,o in b['objects'].items():lines.append(f"{name}   {', '.join(o['properties'])}")
    lines+=['','ASSETS']
    for key,a in b['assets'].items():lines.append(f"{a['domain']}/{a['proposed_name']}   {a['review']}   {len(a['locations'])} source(s)")
    lines+=['','EVIDENCE FOR REVIEW']
    for key,leads in b['discovery']['index'].items():
        if leads['hints'] or leads['fields']:
            lines.append(key[:12]+'   '+', '.join(leads['fields'])+'   '+', '.join(x['token'] for x in leads['hints'][:8]))
    lines+=['','ACCOUNT MATCHES']
    for row in b['reconciliation']:lines.append(str(row['scope'])+'   '+row['state']+'   '+str(row['residual']))
    lines+=['','REVIEW']
    for g in b['findings']:lines.append(f"{g['status']}   {g['subject']}   {g['request']}   [{g['owner']}]")
    return '\n'.join(lines)+'\n'
def bundle(c,r,b,cl,profile,selection=None):
    if 'finance' in c:
        check(profile in c['grant'].get('financial_exports',[]),'private finance export authority')
    if 'engineering' in c:
        check(profile in c['grant'].get('engineering_exports',[]),'private engineering export authority')
    files={};blobs={};venture=ident(c['venture']);root='venture/'+venture+'/'
    def add(path,x):check(path not in files,'member collision');files[path]=encode(x)
    if profile=='selective' and 'finance' in c:
        from finance import release
        payload=release(c,b,selection)
        check(c['grant'].get('release_finance',{}).get(selection)==digest(payload),'unreviewed finance release')
        add('release.json',payload)
        return files,blobs
    if profile=='selective':
        rule=c['selections'][selection]
        check(selection in c['grant'].get('selections',[]) and rule.get('recipient') and rule.get('purpose'),'selection not granted')
        approved=rule['originals'];check(approved and all(h in cl.assets and h in c['grant'].get('release_originals',[]) for h in approved),'release not granted')
        for h in approved:
            check(h in rule['review'] and rule['review'][h]=='entire-file-cleared','whole-file review')
            blobs['selected/'+h+'.'+ident(cl.assets[h]['extension'])]=h
        add('purpose.json',dict(recipient=rule['recipient'],purpose=rule['purpose']))
        return files,blobs
    if profile in ('portable','full'):
        check(all(x['status'] not in ('missing-root','link-denied','unreadable') for x in r['coverage'].values()),'unresolved portable dependency')
    mode=c.get('storage','hybrid');check(mode in ('hybrid','reference','consolidate'),'storage')
    manifest={}
    for h,a in cl.assets.items():
        include=profile in ('full','portable') or (profile=='venture' and (mode=='consolidate' or mode=='hybrid' and a['size']<=c.get('copy_limit',10000000)))
        name=root+'.assets/originals/'+h+'.'+ident(a['extension'])
        if include:blobs[name]=h
        manifest[h]=dict(**a,local=name if include else None,external=not include)
        if profile!='lightweight':
            for n,x in cl.derivatives.get(h,{}).items():files[root+'.assets/derivatives/'+h+'/'+n]=x
        add(root+'domains/'+a['domain']+'/assets/'+h+'.json',dict(id=h,proposed=a['proposed_name'],classification=a['review']))
    add(root+'.assets/register.json',manifest)
    for name,record in b.items():
        if name!='assets':add(root+'.hoover/'+name+'.json',record)
    for name in ('claims','coverage','unmapped','subjects','uses','gaps','packets','contracts','relationships','unclaimed'):
        add(root+'.hoover/'+name+'.json',r[name])
    if profile!='lightweight':add(root+'.assets/derivatives/observations.json',r['anchors'])
    seed={k:c[k] for k in ['venture','engineering','finance','presence','operations','tables','mappings','identities','types','descriptions','accounts','requirements','relationships','authorities','cues','routes','tasks'] if k in c}
    seed['roots']=[dict(id=x['id'],formats=x['formats'],path='sources/'+x['id'],allow={},**{'for':[]}) for x in c['roots']]
    for grant,stub in zip(c['roots'],seed['roots']):
        if 'reader' not in grant:continue
        spec=grant['reader']
        stub['reader']=spec
        if profile in ('portable','full'):
            check(grant['id'] in c['grant'].get('retain_captures',[]),'explicit full reader evidence retention required')
            check(grant['id'] in cl.captures,'unverified capture')
            for name,raw in cl.captures[grant['id']].items():
                files[root+'.hoover/captures/'+grant['id']+'/'+name]=raw
    seed.update(mode='export',strategy='adaptive',grant={},actor='',mandate='',as_of='',purpose='')
    add(root+'.hoover/rebind.json',seed)
    for k,p in b['projection'].items():
        if p['state'] in ('approved-candidate','native'):
            candidate=p['candidate'];add(root+candidate['target']+'/'+k+'.json',p['record'])
        else:add(root+'fallback/'+k+'.json',dict(subject=p['subject'],property=p['property'],refs=p['refs'],owner=p['owner']))
    files['START.txt']=sheet(b,r).encode()
    return files,blobs
def inventory(files,blobs):
    check(not files.keys()&blobs.keys(),'ambiguous member')
    result={**{n:digest(x) for n,x in files.items()},**blobs}
    check(len({safe(n) for n in result})==len(result),'case collision')
    return result
def streamhash(f):
    h=hashlib.sha256()
    while x:=f.read(1048576):h.update(x)
    return h.hexdigest()
def verify(path):
    with zipfile.ZipFile(plain(path)) as z:
        names=z.namelist()
        check(len(names)==len(set(safe(n) for n in names)) and all(not stat.S_ISLNK(i.external_attr>>16) for i in z.infolist()),'member collision or link')
        check(z.getinfo('manifest.json').file_size<32000000,'manifest size')
        m=parse(z.read('manifest.json'))
        check(set(names)=={'manifest.json'}|set(m['members']),'archive inventory mismatch')
        for n,h in m['members'].items():
            with z.open(n) as f:check(streamhash(f)==h,'damaged member')
        if not m.get('base'):
            check(m['members']==m['complete'],'missing objects')
            if m['profile']!='selective':
                root='venture/'+ident(m['venture'])+'/'
                assets=parse(z.read(root+'.assets/register.json'))
                claims=parse(z.read(root+'.hoover/claims.json'))
                projections=parse(z.read(root+'.hoover/projection.json'))
                loc={s:h for h,a in assets.items() for s in a['locations']}
                for h,a in assets.items():
                    if a['local']:check(m['members'].get(a['local'])==h,'unresolved original')
                    if m['profile'] in ('full','portable'):check(bool(a['local']),'nonportable')
                if m['profile'] in ('full','portable') and root+'.hoover/capture_digests.json' in names:
                    for key,index in parse(z.read(root+'.hoover/capture_digests.json')).items():
                        for file,h in index.items():
                            check(m['members'].get(root+'.hoover/captures/'+key+'/'+file)==h,'broken capture')
                for k,x in claims.items():
                    check(all(loc.get(e['source'])==e['digest'] for e in x['evidence']),'broken witness')
                for x in projections.values():check(set(x['refs'])<=claims.keys(),'dangling claim')
        return m
def put(z,n,body):
    meta=zipfile.ZipInfo(n);meta.compress_type=zipfile.ZIP_DEFLATED
    with z.open(meta,'w',force_zip64=True) as dest:
        if isinstance(body,bytes):dest.write(body)
        else:shutil.copyfileobj(body,dest)
def write_zip(path,files,blobs,cl,profile,venture,prior=None):
    complete=inventory(files,blobs);old={}
    if prior:
        old=verify(prior)
        check(profile!='selective' and old['profile']==profile and old['venture']==venture and not old.get('base'),'wrong base')
    members={k:v for k,v in complete.items() if old.get('members',{}).get(k)!=v}
    m=dict(profile=profile,venture=venture if profile!='selective' else None,complete=complete,members=members,base=digest(old) if prior else None,removed=sorted(old.get('members',{}).keys()-complete.keys()))
    with zipfile.ZipFile(path,'x',allowZip64=True) as z:
        for n,h in sorted(members.items()):
            if n in files:put(z,n,files[n])
            else:
                with z.open(n,'w',force_zip64=True) as f:
                    check(fingerprint(cl.paths[h],cl.assets[h]['size'],f)[0]==h,'changed source')
        put(z,'manifest.json',encode(m))
    check(verify(path)==m,'readback')
    return m
def restore(path,prior,delta):
    a=verify(prior);b=verify(delta)
    check(digest(a)==b['base'] and a['venture']==b['venture'] and a['profile']==b['profile'],'wrong base')
    with zipfile.ZipFile(prior) as before,zipfile.ZipFile(delta) as after,zipfile.ZipFile(path,'x') as z:
        for n in sorted(b['complete']):
            with (after if n in b['members'] else before).open(n) as stream:put(z,n,stream)
        put(z,'manifest.json',encode(dict(b,members=b['complete'],base=None,removed=[])))
    return verify(path)
def volumes(src,dest,size):
    check(size>=1024,'volume too small')
    result=[]
    with src.open('rb') as f:
        while True:
            data=f.read(min(size,1048576))
            if not data:break
            n=f'part-{len(result):06d}';h=hashlib.sha256()
            with (dest/n).open('xb') as to:
                while data:
                    to.write(data);h.update(data)
                    if to.tell()==size:break
                    data=f.read(min(size-to.tell(),1048576))
            result.append([n,h.hexdigest()])
    (dest/'parts.json').write_bytes(encode(result))
def join(parts,dest):
    with dest.open('xb') as target:
        for i,(n,h) in enumerate(parse(plain(parts/'parts.json').read_bytes())):
            check(n==f'part-{i:06d}' and fingerprint(parts/n,2**48,target)[0]==h,'bad volume')
    return verify(dest)
def fresh(dest,writer):
    dest=plain(dest);check(not dest.exists() and dest.parent.is_dir(),'fresh destination required')
    with tempfile.TemporaryDirectory(dir=dest.parent) as tmp:
        path=Path(tmp)/'release.zip'
        result=writer(path)
        os.link(path,dest)
        return result

def unpack(src,dest):
    """Release only integrity-checked venture records. No symlinks or overwritten files."""
    m=verify(src)
    check(not m['base'] and m['profile']!='selective','complete private venture required')
    root='venture/'+ident(m['venture'])+'/'
    check(all(n=='START.txt' or n.startswith(root) for n in m['members']),'invalid package root')
    check(not dest.exists() and dest.parent.is_dir(),'fresh workspace required')
    dest.mkdir(mode=0o700)
    try:
        with zipfile.ZipFile(src) as z:
            for n,h in m['members'].items():
                f=dest/n;f.parent.mkdir(parents=True,exist_ok=True)
                with z.open(n) as inp,f.open('xb') as out:shutil.copyfileobj(inp,out)
                check(fingerprint(f,2**48)[0]==h,'unpack verification')
        (dest/'manifest.json').write_bytes(encode(m))
        (dest/'READY').write_text(digest(m))
    except BaseException:
        shutil.rmtree(dest);raise
    return dict(venture=m['venture'],receipt=digest(m))
