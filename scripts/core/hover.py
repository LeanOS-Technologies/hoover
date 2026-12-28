"""Hover CLI. The launcher supplies an authenticated mandate and protects stdout."""
import sys,argparse,sqlite3
from model import *
from discovery import suggest
from admission import admit
from catalog import compile_csv
OPS=['resolve-scope','derive-needs','extract-observations','resolve-subjects','qualify-claims','project-context','reconcile-uses']
def gate(c):
    admit(c)
    check(all(nonempty(c[k]) for k in ['venture','mandate','purpose','actor']),'scope')
    check(c['actor']==c['grant']['actor'] and c['purpose']==c['grant']['purpose'] and c['venture']==c['grant']['venture'],'grant mismatch')
    check(stamp(c['grant']['start'])<=stamp(c['as_of'])<stamp(c['grant']['end']),'expired mandate')
    check(c['roots'] and all(r['id'] in c['grant']['roots'] for r in c['roots']),'root not granted')
    check(c['mode'] in ('export','installed'),'mode')
    for r in c['roots']:
        check(set(r['for'])<=set(c['grant']['recipients']),'recipient not granted')
def bind(c,base):
    if c['mode']=='export':return {k:'export' for k in c['routes']}
    return installed(plain(base/c['installed_root']),c['routes'])
def execute(c,base,op,inspect=False,collector=None):
    gate(c)
    scope=digest([c[k] for k in ('venture','mandate','purpose','actor')])
    report=dict(scope=scope,as_of=c['as_of'],config=digest(c),effects=[])
    if op=='derive-needs':
        return dict(**report,routes=c['routes'],bindings=bind(c,base),tasks=c['tasks'],review_requests={t['id']:dict(reviewed_needs=digest(t['needs']),reviewed_definition=c['routes'].get(t['route'],{}).get('definition')) for t in c['tasks']})
    cov,units=scan(c,base,collector);report['coverage']=cov
    if op=='resolve-scope':return report
    if inspect:
        report['anchors']=units
        report['discovery']=suggest(units,c['routes'],c.get('cues',{}))
    claims,gaps,left=extract(c,cov,units)
    if any('reader' in root for root in c['roots']):
        from unify import attach,reconcile
        report['lineage']=attach(c,base,units,cov,claims,gaps,left,collector)
    report.update(claims=claims,gaps=gaps,unmapped=left)
    if op=='extract-observations':return report
    ids=subjects(c,claims);report['subjects']=ids;report['relationships']=links(claims)
    if 'lineage' in report:report['cross_source']=reconcile(claims)
    if 'operations' in c:
        from operations import contribute
        contribute(c,report,units)
        ids=subjects(c,claims);report['subjects']=ids;report['relationships']=links(claims)
    if 'presence' in c:
        from presence import contribute
        contribute(c,report,units)
        ids=subjects(c,claims);report['subjects']=ids;report['relationships']=links(claims)
    if 'finance' in c:
        from finance import contribute
        contribute(c,report,units)
        ids=subjects(c,claims);report['subjects']=ids;report['relationships']=links(claims)
    if 'engineering' in c:
        from engineering import contribute
        contribute(c,report,units)
        ids=subjects(c,claims);report['subjects']=ids;report['relationships']=links(claims)
    if op=='resolve-subjects':return report
    bindings=bind(c,base)
    if ('lineage' in report or 'operations' in report or 'engineering' in report or 'presence' in report or 'finance' in report) and c['mode']=='installed':
        from bridge import capabilities
        statuses,_=capabilities(c,base)
        for capability in c.get('capabilities',[]):
            if statuses.get(capability['id'])!='available':
                bindings[capability['route']]=statuses.get(capability['id'],'unavailable')
    pk,uses=qualify(c,claims,ids,bindings)
    report.update(packets=pk,uses=uses,unclaimed=sorted(claims.keys()-uses.keys()),contracts={k:digest(v) for k,v in c['routes'].items()},task_specs={t['id']:digest(t) for t in c['tasks']})
    return report
def store(path,state,expected,clock):
    check(not path.exists() or (path.is_file() and path.stat().st_nlink==1),'unsafe store')
    for suffix in ('-journal','-wal','-shm'):
        side=plain(str(path)+suffix)
        check(not side.exists() or (side.is_file() and side.stat().st_nlink==1),'unsafe journal')
    db=sqlite3.connect(str(path),timeout=2,isolation_level=None)
    try:
        db.execute('BEGIN IMMEDIATE')
        tables={x[0] for x in db.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        check(tables in (set(),{'checkpoint'}),'not a dedicated ledger')
        db.execute('CREATE TABLE IF NOT EXISTS checkpoint (id INTEGER PRIMARY KEY, body TEXT NOT NULL)')
        row=db.execute('SELECT id,body FROM checkpoint ORDER BY id DESC LIMIT 1').fetchone()
        number,old=(row[0],parse(row[1])) if row else (0,{})
        check(not old or old['scope']==state['scope'],'wrong scope')
        check(not old or stamp(clock)>=stamp(old['clock']),'clock rewind')
        pending=(set(old.get('pending_support',[]))|set(old.get('adopted',[])))-set(state['adopted'])
        state=dict(state,pending_support=sorted(pending))
        same=old==state
        check(expected==number or (same and expected==number-1),'stale base')
        delta=diff(old,state)
        if not same:
            number+=1
            db.execute('INSERT INTO checkpoint VALUES (?,?)',(number,json.dumps(state,sort_keys=True)))
        check(parse(db.execute('SELECT body FROM checkpoint WHERE id=?',(number,)).fetchone()[0])==state,'checkpoint readback')
        db.commit()
        return dict(generation=number,reused=same,delta=delta,review_owner_support=sorted(pending))
    finally:db.close()
def main():
    ap=argparse.ArgumentParser()
    ap.add_argument('operation',choices=OPS+['catalog','run'])
    ap.add_argument('input',type=Path)
    ap.add_argument('--venture');ap.add_argument('--inspect',action='store_true')
    ap.add_argument('--task');ap.add_argument('--actor');ap.add_argument('--purpose')
    ap.add_argument('--commit',action='store_true');ap.add_argument('--base',type=int)
    args=ap.parse_args();op=args.operation
    if op=='catalog':
        check(nonempty(args.venture) and not args.commit,'venture required, no commit')
        return compile_csv(args.input,args.venture)
    path=plain(args.input);c=parse(read(path,16000000));base=path.parent
    check(not args.inspect or (op=='extract-observations' and c['grant'].get('inspect') is True),'inspection denied')
    check(not args.commit or (op in ('reconcile-uses','run') and c['grant'].get('checkpoint') is True and args.base is not None),'commit denied')
    if op=='project-context':
        check(args.task and args.actor and args.purpose,'specify task, actor, purpose')
        gate(c)
        target=[t for t in c['tasks'] if t['id']==args.task]
        check(len(target)==1 and target[0]['route'].split('/')[0]==args.actor and target[0]['purpose']==args.purpose and args.actor in c['grant']['recipients'],'recipient or purpose outside mandate')
    report=execute(c,base,op,args.inspect)
    if op=='project-context':
        p=public(report['packets'][args.task],args.actor,args.purpose)
        if any(row[1]=='contract' for row in p['open']):p['fields']={}
        p.update(as_of=c['as_of'],contract=report['contracts'][p['route']])
        return p
    if op in ('run','reconcile-uses'):
        state=checkpoint(report)
        if args.commit:
            p=plain(base/c['checkpoint'])
            check(not overlaps(p,Path(__file__).resolve().parents[1]),'definition frame')
            check(p.suffix=='.sqlite' and p.parent.is_dir() and p!=path and all(not overlaps(p,plain(base/r['path'])) for r in c['roots']),'store frame')
            check(c==parse(read(path,16000000)) and state==checkpoint(execute(c,base,op)),'stale evidence')
            receipt=store(p,state,args.base,c['as_of'])
            report['checkpoint']=receipt
            if not receipt['reused']:report['effects'].append(['checkpoint',receipt['generation']])
        else:report['preview']=state
    return report
if __name__=='__main__':
    os.umask(0o077)
    try:print(json.dumps(main(),indent=2,sort_keys=True,ensure_ascii=False,allow_nan=False))
    except Exception as exc:
        msg=str(exc) if type(exc)==ValueError else type(exc).__name__
        print(json.dumps(dict(tag='Conflict' if msg in ('stale base','stale evidence','wrong scope') else 'Failure',cause=msg,recovery='Recheck binding, grant, input and checkpoint before retry.')))
        sys.exit(2)
