"""Reconstruct a venture independently of its installed consumers."""
from media import *
from sources import units
from model import stamp
from collections import defaultdict
from decimal import Decimal
from datetime import date
PRIMITIVES='Entity Asset Resource Offering Relationship Agreement Obligation Transaction Activity Event Decision Objective Observation Claim Evidence Constraint Opportunity Risk'.split()
def ident(s):
    check(isinstance(s,str) and re.fullmatch('[A-Za-z0-9][A-Za-z0-9_.-]{0,79}',s),'invalid identity')
    return s
def classification(loc,rows,kind):
    text=' '.join([loc]+[str(x)[:512] for x in list(rows.values())[:8]]).casefold()
    pairs=[('corporate','formation','incorporation|trade licence|trade license|memorandum of association|shareholder|manager appointment'),
           ('accounting','invoice','invoice|tax receipt|credit note'),('accounting','bank','bank statement|bank transaction'),
           ('agreements','instrument','agreement|signed contract'),('marketing','campaign','campaign|sponsor'),('editorial','issue','newsletter|editorial')]
    possible=[(d,t) for d,t,terms in pairs if any(w in text for w in terms.split('|'))]
    return possible or [('media' if kind in ('image','audio','video','captions','media') else 'unclassified',kind)]
class Collection:
    def __init__(self,c):
        self.captures={};self.rows={};self.c=c;self.opt=c.get('media',{});self.assets={};self.paths={};self.derivatives={};self.total=0;self.decoded=0
        check(0<self.opt.get('seconds',180)<=600 and 1<=self.opt.get('max_frames',8)<=20 and 1<=self.opt.get('pdf_pages',3)<=30,'media bounds')
    def ingest(self,loc,f,ext,cov,records):
        self.rows=records
        c=self.c
        try:
            maxsize=min(c.get('asset_limit',2000000000),c.get('collection_limit',8000000000)-self.total)
            h,n=fingerprint(f,maxsize);self.total+=n
            if h in self.assets:
                self.assets[h]['locations'].append(loc)
                cov[loc]=dict(cov[self.assets[h]['locations'][0]])
                if cov[loc]['status']=='read':records[loc]=records[self.assets[h]['locations'][0]]
                return
            info=dict(id=h,locations=[loc],size=n,extension=ext,rights='unknown',publication=False,review='unverified')
            self.assets[h]=info;self.paths[h]=f
            rows,files=describe(f,ext,self.opt,info)
            if ext in TEXT:
                try:
                    check(n<=c.get('max_bytes',4000000),'parse limit')
                    data={}
                    for a,x in units(ext,read(f,n)):
                        check(a not in data and len(data)<c.get('max_units',10000),'unit limit')
                        data[a]=x
                    rows=data
                except Exception as e:
                    info['adapter_gap']=type(e).__name__
                    if ext=='pdf' and self.opt.get('ocr'):
                        try:
                            rows=pdf_text(f,self.opt)
                            if rows:info['adapter_gap']='partial OCR, verify all pages'
                        except Exception:pass
            self.decoded+=sum(len(json.dumps(v)) for v in rows.values())+sum(map(len,files.values()))
            check(self.decoded<=c.get('derived_limit',64000000),'derivative bound')
            self.derivatives[h]=files
            if rows:records[loc]=rows
            info['suggestions']=classification(loc,rows,info['kind'])
            info['domain'],info['type']=info['suggestions'][0]
            info['units']=len(rows)
            cov[loc]=dict(status='read' if rows else 'opaque',digest=h,units=len(rows))
        except Exception as e:
            if loc in [a['locations'][0] for a in self.assets.values()]:raise
            cov[loc]=dict(status='unreadable',error=type(e).__name__)
def finding(g,reason,subject,state,owner,request,evidence=None):
    g.append(dict(id=digest([reason,subject,owner,request])[:20],basis=reason,subject=subject,status=state,owner=owner,request=request,evidence=evidence or []))
def organize(c,cl,report):
    assets=cl.assets;g=[];edges=[];objects={};now=stamp(c['as_of']).date()
    for loc,x in report['coverage'].items():
        if x['status'] not in ('read','enumerated','opaque','excluded','outside-format'):
            finding(g,'coverage',loc,'inaccessible' if x['status']!='missing-root' else 'undiscovered','source-owner','Supply an authorised readable source')
    for k,a in assets.items():
        if 'adapter_gap' in a:finding(g,'extraction',k,'incomplete' if a['units'] else 'unreadable','source-owner','Inspect original or provide an authorised text alternative')
        a['review']='suggested'
        meta=c.get('descriptions',{}).get(k)
        if meta:
            check(meta.get('reviewer') and meta.get('domain') and meta.get('type'),'reviewed asset metadata required')
            for field in ('domain','type','reviewer','rights','licence','expiry','entity','classification','lifecycle','topics','description','segments','uses','author','language','brand','consent','quality','effective','document_id'):
                if field in meta:a[field]=meta[field]
            a['review']='reviewed'
            for s in a.get('segments',[]):
                check(0<=s['start']<s['end']<=a['seconds'],'invalid segment')
            for relation,targets in meta.get('links',{}).items():
                for target in targets:
                    if target in assets and target!=k:edges.append([k,relation,target])
                    else:finding(g,'relationship',k,'missing','source-owner','Verify '+relation+' target '+target)
            if a.get('expiry'):
                days=(date.fromisoformat(a['expiry'])-now).days;a['days_remaining']=days
                if days<=c.get('notice_days',30):finding(g,'temporal',k,'outdated' if days<0 else 'due','record-owner','Check renewal and supersession', [k])
        ident(a['domain']);ident(a['type'])
        if a['kind'] in ('image','audio','video','media') and (a.get('rights')!='verified' or not a.get('licence')):
            finding(g,'rights',k,'unverified','asset-owner','Establish licence, consent and intended channel before reuse',[k])
        if a['domain']=='unclassified':finding(g,'classification',k,'unknown','operator','Review object purpose and test a new domain')
        a['proposed_name']=a['type']+'-'+k[:16]+'.'+ident(a['extension'])
    photos=[(k,int(a['dhash'],16)) for k,a in assets.items() if 'dhash' in a]
    for i,(k,x) in enumerate(photos[:500]):
        for j,y in photos[:i]:
            if (x^y).bit_count()<=5:edges.append([k,'visually-similar-review',j])
    locs={loc:k for k,a in assets.items() for loc in a['locations']}
    for subject,refs in report['subjects']['index'].items():
        obj=objects.setdefault(subject,dict(id=subject,properties={},types=[],domains=[]))
        for ref in refs:
            claim=report['claims'][ref]
            prop=claim['property']
            obj['properties'].setdefault(prop,[]).append(ref)
            for witness in claim['evidence']:
                h=locs[witness['source']]
                edges.append([ref,'evidenced-by',h])
                domain=assets[h]['domain']
                if domain not in obj['domains']:obj['domains'].append(domain)
        obj['types']=c.get('types',{}).get(subject,['Claim'])
    for e in c.get('relationships',[]):
        if all(x in objects for x in [e['from'],e['to']]) and e['basis'] in assets:edges.append([e['from'],e['kind'],e['to'],e['basis']])
        else:finding(g,'relationship',e['from'],'unverified','object-owner','Rebind '+e['kind'])
    for subject,r in report['subjects']['unresolved'].items():finding(g,'identity',subject,'contradictory','identity-owner','Disambiguate scoped identifier')
    for gap in report['gaps']:finding(g,'extraction',gap[0],'unverified','reviewer','Requalify '+str(gap[1:]))
    for p in report['packets'].values():
        for tag,label,req in p['open']:finding(g,'professional',p['route']+' / '+label,'contradictory' if tag=='Conflict' else 'incomplete',p['owner'],req)
    return dict(assets=assets,objects=objects,edges=edges,findings=g,primitives=PRIMITIVES,similarity_limit=500)
def accounts(c,r,book):
    """Reconcile explicit statement and invoice events by scoped key, never by amount alone."""
    items=defaultdict(dict);g=book['findings'];results=[]
    for feed in c.get('accounts',[]):
        loc=feed['source'];kind=feed['kind'];check(kind in ('invoice','payment','credit'),'unknown event')
        if loc not in r['anchors']:finding(g,'document',loc,'undiscovered','accounting','Supply readable '+kind+' register');continue
        for at,row in r['anchors'][loc].items():
            try:
                x={key:row[v] for key,v in feed['columns'].items()}
                check(all(str(x[v]).strip() and isinstance(x[v],str) for v in ('entity','party','currency','direction','id','invoice')),'identity')
                check(x['direction'] in ('in','out') and re.fullmatch('[A-Z]{3}',x['currency']),'units')
                amt=Decimal(str(x['amount']));check(amt.is_finite() and amt>=0 and amt.as_tuple().exponent>=-6 and amt<10**18,'amount')
                date.fromisoformat(x['date'])
                scope=tuple(x[v] for v in ('entity','party','direction','currency'))
                key=(scope,kind,x['id'])
                check(kind!='invoice' or x['invoice']==x['id'],'invoice ID')
                record=dict(kind=kind,id=x['id'],invoice=x['invoice'],amount=str(amt.normalize()),date=x['date'])
                items[key].setdefault(digest(record),dict(**record,evidence=[]))['evidence'].append([loc,at,r['coverage'][loc]['digest']])
            except Exception:finding(g,'schema',loc+'#'+at,'incomplete','accounting','Verify date, amount, reference, direction, currency and parties')
    groups=defaultdict(list);blocked=set()
    for (scope,kind,key),variants in items.items():
        for x in variants.values():
            z=scope+(x['invoice'],);groups[z].append(x)
            if len(variants)>1:blocked.add(z)
    for key,events in groups.items():
        total=lambda k:sum((Decimal(x['amount']) for x in events if x['kind']==k),Decimal('0'))
        due=total('invoice')-total('credit')-total('payment')
        status='contradictory' if key in blocked else 'unmatched' if not any(x['kind']=='invoice' for x in events) else 'over-applied' if due<0 else 'open' if due>0 else 'matched'
        rec=dict(scope=list(key),events=events,state=status,residual=format(due,'f') if status in ('over-applied','open','matched') else None)
        results.append(rec)
        if status!='matched':finding(g,'relationship',str(key),status,'accounting','Verify allocation, reference, missing register, fees or settlement lag',sum([x['evidence'] for x in events],[]))
    book['reconciliation']=results
def requirements(c,r,b):
    g=b['findings'];out=[]
    for n in c.get('requirements',[]):
        role=n['owner'];criterion=n['test'];state='unknown';evidence=[]
        guard=n.get('applies')
        if guard is False and n.get('reason'):state='not-applicable'
        elif guard is True:
            scope=n.get('subject')
            if 'property' in n:
                check(scope and n.get('allow'),'scope and accepted kinds required')
                ids=b['objects'].get(scope,{}).get('properties',{}).get(n['property'],[])
                evidence=[i for i in ids if r['claims'][i]['active'] and ('disposition' not in r['claims'][i] or r['claims'][i]['disposition'] in n.get('statuses',[])) and r['claims'][i]['kind'] in n['allow'] and r['claims'][i]['unit']==n.get('unit')]
                vals={digest(r['claims'][i]['value']) for i in evidence}
                state='contradictory' if len(vals)>1 and not n.get('many') else 'supported' if vals else 'unverified' if ids else 'missing'
            elif 'document' in n:
                check(scope,'document entity required')
                for period in n.get('periods',[None]):
                    matched=[h for h,a in b['assets'].items() if a.get('entity')==scope and a['type']==n['document'] and a.get('review')=='reviewed' and (period is None or a.get('effective')==period)]
                    evidence.extend(matched)
                    if not matched:finding(g,criterion,n['id']+' '+str(period or ''),'missing',role,n['request'])
                state='supported' if evidence and not any(x['subject'].startswith(n['id']+' ') for x in g) else 'incomplete'
            elif n.get('edge'):
                evidence=[x for x in b['edges'] if x[:2]==[scope,n['edge']]]
                state='supported' if evidence else 'missing'
            else:raise ValueError('unsupported requirement')
        if state in ('missing','incomplete') and n.get('absence_proof') in b['assets'] and n.get('coverage_attested') and not evidence:
            state='confirmed-absent';evidence=[n['absence_proof']]
        if state not in ('supported','not-applicable') and not ('document' in n and state=='incomplete'):
            finding(g,criterion,n['id'],state,role,n['request'],evidence)
        out.append(dict(id=n['id'],status=state,evidence=evidence,rule=n))
    b['requirements']=out
    # Search permitted material for leads only. Limit aliases and never promote a hit.
    for issue in g:
        rule=next((n for n in c.get('requirements',[]) if issue['subject']==n['id'] or issue['subject'].startswith(n['id']+' ')),{})
        terms=rule.get('search',[])
        hits=[]
        if terms:
            for loc,rows in r['anchors'].items():
                for anchor,row in rows.items():
                    if any(t.casefold() in str(row).casefold() for t in terms):hits.append([loc,anchor])
                    if len(hits)>=8:break
                if len(hits)>=8:break
        issue['leads']=hits;issue['next']='review located spans' if hits else 'request from '+issue['owner']
        issue['suggested_request']=f"Regarding {issue['subject']}, {issue['request']}."
