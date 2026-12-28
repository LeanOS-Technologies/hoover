"""Read-only native/browser adapter. Host carries out the requested operation.
No network, page scripts, credentials or dynamic plugin loading.
"""
import argparse, json, os, sys, tempfile, shutil
from pathlib import Path
from sessions import require, decode, collect, reconcile, extract, ident

from feed import normalize

ROUTES={'native','plugin','browser'}
STOP={'denied','login','unavailable','stalled','wrong-scope','error'}
def check_scope(job,event):
    for field in ('scope','provider','route','tool'):
        require(isinstance(job.get(field),str) and job[field].strip() and job[field]==event.get(field),'binding mismatch')

def compile_log(job,events):
    check_scope(job,job)
    require(job['route'] in ROUTES and job['provider'] in ('chatgpt','claude','grok','other'),'unsupported route/provider')
    require(job.get('mode') in ('search','enumerate','selected'),'missing scope mode')
    selected=job.get('selected',[])
    require(job['mode']!='selected' or selected,'empty selection')
    stopped=False
    for e in events:
        check_scope(job,e)
        require(not stopped,'event after route stop')
        stopped=e['kind']=='stop' or e['kind']=='asset' and e.get('status')=='blocked' or e['kind']=='gap' and e.get('reason') in ('denied','login','wrong-scope')
    events,feeds,leads=normalize(job,events)
    candidates={}
    pages=set()
    closed=None
    cursor=None
    repeats=0
    duplicates=0
    def row(k):
        require(isinstance(k,str) and k.strip() and (not selected or k in selected),'outside selection')
        return candidates.setdefault(k,dict(id=k,provider=job['provider'],turns=[],gaps=[],start=False,end=False,continuous=True))
    for k in selected:row(k)
    for e in events:
        check_scope(job,e)
        kind=e['kind']
        require(not closed,'event after route stop')
        if kind=='stop':
            require(e['reason'] in STOP,'bad reason')
            closed=e['reason']
            continue
        if kind=='page':
            require(job['mode']!='selected' and cursor is not False,'unexpected page')
            keys=e['keys']
            require(isinstance(keys,list),'invalid keys')
            for k in keys:row(k)
            repeats=repeats+1 if ident(keys) in pages else 0
            pages.add(ident(keys))
            cursor=False if e.get('end') is True else e.get('cursor') or 'repeat-with-overlap'
            if repeats>=2 and cursor is not False:cursor='stalled'
            continue
        k=e['id']
        require(k in candidates,'undiscovered key')
        r=row(k)
        if kind=='viewport':
            body,stats=feeds[k]
            r.update(body)
            duplicates+=stats['duplicates']
            continue
        if kind=='gap':
            require(e['reason'] in STOP|{'summary','no-fetch','missing','branch','attachment','truncated'},'bad gap')
            r['gaps'].append(e['reason'])
            if e['reason'] in ('denied','login','wrong-scope'):closed=e['reason']
            continue
        require(kind=='window' and e.get('verified') is True and e.get('format')=='messages','unverified or summary input')
        require(not r['end'],'window after end')
        turns=e['turns']
        require(isinstance(turns,list) and turns,'missing turns')
        safe=[]
        for m in turns:
            require(m.get('role') in ('assistant','user') and isinstance(m.get('text'),str) and isinstance(m.get('id'),str) and m['id'] and extract(m),'invalid visible message')
            safe.append({a:m[a] for a in ('id','role','text','time','attachments') if a in m})
        prev=r['turns']
        if not prev:
            r['start']=e.get('start') is True
            r['branch']=e.get('branch','active')
        require(r['branch']==e.get('branch','active'),'branch changed')
        if e.get('stable') is not True:r['gaps'].append('provisional locator')
        if e.get('continuous') is not True:r['continuous']=False
        if e.get('end') is not True and prev and safe==prev[-len(safe):]:
            r['gaps'].append('stalled')
        overlap=0
        if prev:
            for n in range(min(len(prev),len(safe)),0,-1):
                if prev[-n:]==safe[:n]:
                    overlap=n
                    break
            if not overlap:
                r['continuous']=False
                r['gaps'].append('overlap missing or changed')
        duplicates+=overlap
        prev.extend(safe[overlap:])
        r['end']=e.get('end') is True
    if stopped and closed is None:closed='denied'
    work=[]
    for k,r in candidates.items():
        a=r['turns']
        status='unvisited'
        if a:
            clean=r['start'] and r['end'] and r['continuous'] and not r['gaps']
            if len({m['id'] for m in a})!=len(a) or any((k not in feeds and m.get('attachments')) or not m['text'].strip() for m in a):
                clean=False
                r['gaps'].append('duplicate ID or incomplete message')
            status='full-visible' if clean else 'partial'
        elif r['gaps'] or closed:status='inaccessible' if r['gaps'] else 'unvisited'
        work.append(dict(id=k,status=status,first=a[0]['id'] if a else None,last=a[-1]['id'] if a else None,
                         gaps=r['gaps'],resume=None if status=='full-visible' else ('restart' if r['gaps'] and set(r['gaps'])-{'provisional locator'} or not a or not r['continuous'] or r['end'] else a[-1]['id'])))
        if k in leads:work[-1]['discovery']=leads[k]
        if k in feeds:
            info=feeds[k][1]
            work[-1]['feed']=info
            work[-1]['resume']=None if info['next']=='done' else info['next']
            if status=='unvisited':work[-1]['status']='partial'
    counts={s:sum(w['status']==s for w in work) for s in ('full-visible','partial','inaccessible','unvisited')}
    return list(candidates.values()),dict(binding={a:job[a] for a in ('scope','provider','route','tool','mode')},
        discovered=len(work),counts=counts,duplicates=duplicates,work=work,stop=closed,
        next_page=None if job['mode']=='selected' or cursor is False else cursor or 'first',
        account_total=None,enumerated=bool(job['mode']=='enumerate' and cursor is False and not closed))

def drive(job,read,budget=50,history=()):
    """For an approved read-only host callback. Replay the returned events to resume."""
    events=list(history)
    for _ in range(budget):
        _,state=compile_log(job,events)
        if state['stop']:break
        item=next((w for w in state['work'] if
            ((w['feed']['next'] in ('seek-start','seek-end','fill') and not set(w['gaps']) & (STOP|{'no-fetch','truncated','missing'}))
             if 'feed' in w else w['status']=='unvisited' or w['status']=='partial' and w['resume']!='restart')),None)
        if item:
            req=dict(op='read',id=item['id'],after=item['last'])
            if 'feed' in item:req.update(direction=item['feed']['next'],target=item['feed']['target'])
        elif job.get('inspect_assets') is True and (pending:=next(((w['id'],a)
                for w in state['work'] for a in w.get('feed',{}).get('assets',[])
                if a['status']=='reference' and a['name'] in job.get('asset_names',[])),None)):
            k,asset=pending
            req=dict(op='preview',id=k,name=asset['name'],parent=asset['parent'])
        elif state['next_page'] not in (None,'stalled'):
            req=dict(op=job['mode'],cursor=state['next_page'],query=job.get('query'))
        else:break
        result=read(req)
        check_scope(job,result)
        if result['kind']!='stop':
            if item:require(result.get('id')==item['id'] and result['kind'] in ('gap','window','viewport'),'wrong thread response')
            elif req['op']=='preview':
                require(result['kind']=='asset' and all(result.get(k)==req[k] for k in ('id','name','parent')),'wrong preview response')
            else:require(result['kind']=='page','expected page')

        events.append(result)
    return events,compile_log(job,events)[1]

def main():
    a=argparse.ArgumentParser()
    a.add_argument('log',type=Path)
    a.add_argument('--out',type=Path,required=True)
    a.add_argument('--prior',type=Path)
    args=a.parse_args()
    doc=decode(args.log.read_bytes())
    captures,state=compile_log(doc['job'],doc['events'])
    require(not args.out.exists() and args.out.parent.is_dir(),'fresh output required')
    tmp=Path(tempfile.mkdtemp(dir=args.out.parent))
    try:
        def save(name,data):
            (tmp/(name+'.json')).write_text(json.dumps(data,ensure_ascii=False,indent=2),encoding='utf8')
        save('capture',captures)
        save('coverage',state)
        index,events=collect([tmp/'capture.json'],doc['job']['scope'],[],True)
        progress=reconcile(decode(args.prior.read_bytes()) if args.prior else {},index,events)
        save('inventory',index)
        save('progress',progress)
        save('evidence',list(events.values()))
        (tmp/'READY').write_text(ident(index))
        tmp.rename(args.out)
    except BaseException:
        shutil.rmtree(tmp)
        raise
    print(json.dumps(state['counts']))
if __name__=='__main__':
    os.umask(0o077)
    try:main()
    except Exception as e:sys.exit(str(e) if type(e)==ValueError else 'Stopped. Check authorised input, scope and output.')
