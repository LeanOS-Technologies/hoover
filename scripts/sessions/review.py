"""Compare reviewed evidence in explicitly authorised scopes. No state changes."""
import sys,json,os
from pathlib import Path
from collections import defaultdict
from sessions import decode,require,business,ident

def compare(packet):
    scopes=packet['scopes']
    require(scopes and packet.get('combined_review') is True,'combined review not authorised')
    groups=defaultdict(list);seen=set()
    for source in packet['sources']:
        events={}
        for e in source['evidence']:
            require(e['scope'] in scopes and not e.get('disputed'),'scope or dispute')
            fields={k:e[k] for k in ('scope','thread','message','speaker','time','text','attachments')}
            require(ident(fields)==e['digest'] and ident([e['scope'],e['thread'],e['message']])==e['anchor'],'changed evidence')
            require(e['anchor'] not in events,'duplicate anchor in source')
            events[e['anchor']]=e
        business(events,source['claims'])
        for c in source['claims']:
            e=events[c['anchor']]
            group=tuple(c[k] for k in ('venture','subject','property','interval','unit'))
            require(all(isinstance(v,str) and v.strip() for v in group),'incomplete comparison key')
            stamp=ident([group,c['anchor'],c['digest'],c['status'],c['value'],c['quote'],c.get('exclusive') is True])
            if stamp in seen:continue
            seen.add(stamp)
            groups[group].append(dict(anchor=c['anchor'],thread=e['thread'],scope=e['scope'],digest=c['digest'],
                exclusive=c.get('exclusive') is True,value=c['value'],status=c['status'],speaker=e['speaker'],passage=ident(c['quote'])))
    result=[]
    for group,rows in groups.items():
        owners={r['value'] for r in rows if r['speaker']=='user' and r['status'] in ('user-decision','constraint')}
        rejected={r['value'] for r in rows if r['speaker']=='user' and r['status'] in ('rejected','superseded')}
        flags=[]
        known=all(v.strip().casefold() not in {'unknown','?','unspecified'} for v in group)
        exclusive=all(r['exclusive'] for r in rows if r['status'] in ('constraint','user-decision'))
        if any(r['status']=='conflict' for r in rows) or known and (owners & rejected or len(owners)>1 and exclusive):
            flags.append('conflict')
        elif len(owners)>1 or owners & rejected:flags.append('review-comparability')
        if len(set(r['passage'] for r in rows))<len(rows):flags.append('possible-copy')
        if any(r['status']=='superseded' for r in rows):flags.append('verify-amendment')
        if len(set(r['anchor'] for r in rows))<len(set((r['anchor'],r['digest']) for r in rows)):flags.append('changed-source')
        if not known:flags.append('verify-scope')
        if not owners:flags.append('no-owner-decision')
        if len(set(r['value'] for r in rows))>1:flags.append('different-values')
        result.append(dict(key=group,rows=rows,flags=flags,adopted=False))
    return result

if __name__=='__main__':
    os.umask(0o077)
    rows=compare(decode(Path(sys.argv[1]).read_bytes()))
    with Path(sys.argv[2]).open('x',encoding='utf8') as f:json.dump(rows,f,ensure_ascii=False,indent=2)
