"""Hoover. All plan and filesystem permissions are supplied by a trusted local host."""
import argparse,os,sys,json,tempfile,shutil
from pathlib import Path
from sources import read,plain,check,parse,digest,overlaps
from hover import execute,store,checkpoint
from estate import Collection,organize,requirements,accounts,ident
from bridge import project
from model import public
from leads import discover
from media import fingerprint,FORMATS
from pack import unpack,bundle,write_zip,restore,verify,volumes,join,fresh,encode,sheet
OPS=['inspect-assets','model-business','check-completeness','resolve-capabilities','prepare-adoption','export-venture','refresh-venture']
OPERATION_VIEWS=['discover-operational-sources', 'assess-history', 'acquire-work-records', 'extract-events', 'resolve-operational-objects', 'correlate-executions', 'recover-transitions', 'recover-dependencies', 'discover-processes', 'identify-variants', 'recover-decisions', 'recover-responsibilities', 'reconstruct-automations', 'recover-exceptions', 'measure-operations', 'check-conformance', 'recover-open-work', 'identify-operational-gaps', 'prepare-workflow-inputs', 'compare-operations']
VIEW_FIELDS=[['inventory'], ['inventory', 'gaps'], ['inventory', 'gaps', 'duplicates'], ['events', 'gaps', 'duplicates'], ['objects'], ['instances', 'status_only'], ['transitions', 'exceptions'], ['dependencies', 'exceptions'], ['patterns', 'metrics'], ['patterns'], ['rules'], ['actors', 'handoffs'], ['automation_definitions', 'automations'], ['exceptions'], ['metrics','cashflows','allocation_coverage'], ['conformance'], ['open_work', 'status_only'], ['questions', 'gaps'], ['workflows', 'patterns', 'dependencies', 'open_work'], ['delta']]
PRESENCE_VIEWS=['discover-external-identifiers', 'resolve-external-identity', 'discover-external-surfaces', 'assess-presence-coverage', 'recover-official-properties', 'recover-public-offers', 'extract-public-claims', 'recover-social-presence', 'recover-directory-presence', 'recover-institutional-presence', 'recover-geographic-presence', 'recover-search-presence', 'recover-ai-representation', 'recover-public-reputation', 'recover-public-relationships', 'trace-content-propagation', 'inspect-attribution', 'recover-external-journeys', 'verify-external-availability', 'reconcile-public-claims', 'assess-commercial-access', 'recover-historical-presence', 'identify-presence-gaps', 'prepare-presence-inputs', 'compare-presence']
PRESENCE_FIELDS=[['identifiers'], ['counts', 'observations'], ['surfaces'], ['coverage', 'gaps'], ['official'], ['offers', 'history'], ['claims', 'observations'], ['social', 'post'], ['directory'], ['institution'], ['geography'], ['search', 'visibility'], ['answer', 'visibility'], ['review', 'themes'], ['relationships'], ['propagation'], ['attribution'], ['journeys'], ['availability'], ['discrepancies'], ['access', 'journeys'], ['history', 'changes'], ['gaps'], ['products', 'gaps'], ['delta']]
FINANCE_VIEWS=['discover-financial-sources', 'resolve-economic-entities', 'discover-financial-accounts', 'assess-financial-coverage', 'acquire-financial-records', 'normalise-financial-evidence', 'resolve-financial-counterparties', 'reconstruct-financial-transactions', 'recover-financial-agreements', 'recover-economic-events', 'identify-financial-duplicates', 'recover-internal-transfers', 'reconcile-account-balances', 'allocate-payments', 'reconcile-processors', 'reconcile-revenue-delivery', 'reconcile-procurement', 'reconcile-registers', 'reconstruct-fx', 'recover-liquidity', 'recover-receivables-payables', 'recover-financial-positions', 'recover-capital-structure', 'recover-statutory-evidence', 'recover-revenue-mechanisms', 'recover-cost-structure', 'measure-economics', 'recover-commitments', 'identify-financial-gaps', 'reconcile-economic-operations', 'prepare-finance-inputs', 'compare-finance']
FINANCE_FIELDS=[['sources'], ['entity'], ['accounts'], ['coverage', 'gaps'], ['sources', 'coverage'], ['observations'], ['parties'], ['movements'], ['agreements'], ['events'], ['duplicates', 'conflicts'], ['transfers'], ['balances'], ['invoices', 'unallocated'], ['batches'], ['performance'], ['payables', 'costs'], ['journals', 'gaps'], ['fx'], ['liquidity'], ['receivables', 'payables'], ['positions'], ['capital'], ['statutory'], ['revenue', 'performance'], ['costs', 'allocations'], ['metrics','cashflows','allocation_coverage'], ['schedule','exposure','projection_schedule'], ['gaps', 'coverage'], ['operations'], ['products', 'gaps'], ['delta']]
ENGINEERING_VIEWS=['discover-technical-sources', 'resolve-technical-systems', 'inventory-technical-assets', 'assess-technical-coverage', 'acquire-technical-evidence', 'normalise-technical-observations', 'recover-software-projects', 'recover-application-components', 'recover-technical-dependencies', 'recover-builds-releases', 'recover-deployments', 'recover-infrastructure', 'recover-technical-interfaces', 'recover-system-integrations', 'recover-data-structures', 'recover-data-lineage', 'resolve-data-authority', 'recover-implemented-rules', 'recover-saas-configuration', 'recover-low-code', 'recover-agent-systems', 'recover-technical-workflows', 'recover-administrative-control', 'recover-technical-rights', 'identify-technical-capabilities', 'compose-technical-routes', 'reconcile-deployed-implementations', 'verify-technical-effects', 'measure-technical-capacity', 'recover-technical-continuity', 'measure-technical-economics', 'identify-technical-constraints', 'reconcile-technical-reality', 'identify-engineering-gaps', 'prepare-engineering-inputs', 'compare-engineering']
ENGINEERING_FIELDS=[['sources'], ['systems'], ['inventory'], ['coverage', 'gaps'], ['coverage', 'sources'], ['observations'], ['projects'], ['components'], ['dependencies', 'unresolved'], ['builds'], ['deployments'], ['resources'], ['interfaces'], ['integrations','compatibility'], ['datasets'], ['lineage'], ['authority'], ['rules'], ['services'], ['automations'], ['agents','skills','bindings'], ['workflows'], ['control'], ['rights'], ['capabilities', 'candidates'], ['routes', 'availability'], ['drift', 'deployments'], ['outcomes', 'cases'], ['capacity'], ['recovery', 'reliability'], ['economics'], ['constraints', 'gaps'], ['business'], ['gaps', 'unresolved'], ['products', 'gaps'], ['delta']]
def load(path):return parse(read(plain(path),16000000))
def build(c,base):
    check(c['grant'].get('inspect') is True,'private inspection required')
    ident(c['venture'])
    cl=Collection(c)
    r=execute(c,base,'run',False,cl)
    r['anchors']=cl.rows
    b=organize(c,cl,r)
    if 'lineage' in r:
        b.update(lineage=r['lineage'],cross_source=r['cross_source'],capture_digests={k:{n:digest(v) for n,v in files.items()} for k,files in cl.captures.items()})
        from estate import finding
        for gap in r['gaps']:
            if gap[0].endswith('/records.json'):
                finding(b['findings'],'reader',gap[0],str(gap[1]),'source-owner','Review coverage, verified records and mapping',gap[2:])
    if 'operations' in r:
        b['operations']=r['operations']
        from estate import finding
        for v in r['operations']['conformance']:
            finding(b['findings'],'operations',v['instance'],'unverified',v['owner'],'Check '+v['missing']+' evidence before inferring breach',[v['trigger']])
    if 'presence' in r:
        from estate import finding
        b['presence']=r['presence']
        for g in r['presence']['gaps']:
            finding(b['findings'],'presence',g['source'],'unverified',g['owner'],g['reason'])
    if 'finance' in r:
        from estate import finding
        b['finance']=r['finance']
        for g in r['finance']['gaps']:
            finding(b['findings'],'finance',g['source'],'unverified',g['owner'],g['reason'])
    if 'engineering' in r:
        from estate import finding
        b['engineering']=r['engineering']
        for g in r['engineering']['gaps']:
            finding(b['findings'],'engineering',g['source'],'unverified',g['owner'],g['reason'])
    b['discovery']=discover(cl.rows,cl.assets)
    accounts(c,r,b);requirements(c,r,b);project(c,r,b,base)
    # Local evidence links are valid only if the same bytes remain available.
    for h,p in cl.paths.items():check(fingerprint(p,cl.assets[h]['size'])[0]==h,'changed evidence')
    return cl,r,b
def allowed(c,base,dest):
    check(dest is not None and c['grant'].get('output_root'),'missing output grant')
    root=plain(base/c['grant']['output_root']);target=plain(dest)
    check(target.parent==root and root.is_dir(),'destination not in output root')
    check(not overlaps(root,Path(__file__).resolve().parents[1]),'worker frame')
    check(all(not overlaps(root,plain(base/r['path'])) for r in c['roots']),'source frame')
    if c.get('installed_root'):check(not overlaps(root,plain(base/c['installed_root'])/'workers'),'installed frame')
    return target
def observe(c,r,b):
    state=checkpoint(r)
    state['assets']={h:digest(a) for h,a in b['assets'].items()}
    state['decisions']={k:digest(a) for k,a in b['projection'].items()}
    state['questions']={a['id']:digest(a) for a in b['findings']}
    if 'operations' in b:
        from operations import index
        state['operations']=index(b['operations'])
    if 'presence' in b:
        from presence import index
        state['presence']=index(b['presence'])
    if 'finance' in b:
        from finance import index
        state['finance']=index(b['finance'])
    if 'engineering' in b:
        from engineering import index
        state['engineering'],state['engineering_edges']=index(b['engineering'])
    state['enterprise']=digest([b,r['anchors']])
    return state
def publish(c,source,dest,cl,r,b,args):
    profile=args.profile
    check(profile in c['grant'].get('exports',[]) and dest.suffix=='.zip','export not permitted')
    if args.prior:check(plain(args.prior).parent==dest.parent,'prior outside private frame')
    files,blobs=bundle(c,r,b,cl,profile,args.selection)
    def writer(tmp):
        m=write_zip(tmp,files,blobs,cl,profile,c['venture'],args.prior)
        check(load(source)==c,'case changed')
        _,r2,b2=build(c,source.parent)
        check(observe(c,r,b)==observe(c,r2,b2),'source or capability changed')
        return m
    result=fresh(dest,writer)
    return dict(result='created',members=len(result['members']),base=result['base'],sha256=fingerprint(dest,2**48)[0])
def main():
    p=argparse.ArgumentParser()
    p.add_argument('operation',choices=OPS+ENGINEERING_VIEWS+FINANCE_VIEWS+PRESENCE_VIEWS+OPERATION_VIEWS+['packet','worksheet','verify','restore','split','join','unpack','formats'])
    p.add_argument('input',type=Path,nargs='?')
    p.add_argument('--out',type=Path);p.add_argument('--prior',type=Path)
    p.add_argument('--size',type=int,default=100000000);p.add_argument('--selection')
    p.add_argument('--profile',choices=['venture','full','portable','lightweight','selective'],default='venture')
    p.add_argument('--base',type=int);p.add_argument('--commit',action='store_true')
    p.add_argument('--task');p.add_argument('--actor');p.add_argument('--purpose')
    args=p.parse_args();op=args.operation
    if op=='formats':return FORMATS
    check(args.input,'input required')
    path=plain(args.input)
    if op=='verify':
        m=verify(path);return dict(profile=m['profile'],count=len(m['members']),requires_base=m['base'])
    if op in ('restore','join','split','unpack'):
        check(args.out,'destination required')
        dest=plain(args.out)
        check(not overlaps(dest,Path(__file__).resolve().parents[1]) and dest.parent.is_dir(),'destination frame')
        if op=='unpack':return unpack(path,dest)
        if op=='split':
            verify(path)
            check(not dest.exists(),'fresh destination required')
            dest.mkdir(mode=0o700)
            try:
                volumes(path,dest,args.size)
                with tempfile.TemporaryDirectory(dir=dest.parent) as td:
                    check(join(dest,Path(td)/'test.zip')==verify(path),'parts readback')
                (dest/'READY').write_text('verified')
            except BaseException:
                shutil.rmtree(dest);raise
            return dict(parts=len(list(dest.glob('part-*'))))
        if op=='restore':check(args.prior,'base archive required')
        if op=='join':check(plain(path/'READY').is_file(),'incomplete set')
        m=fresh(dest,lambda t:join(path,t) if op=='join' else restore(t,args.prior,path))
        return dict(members=len(m['members']))
    c=load(path);base=path.parent
    check(not args.commit or op=='refresh-venture','unexpected mutation')
    check(all(not overlaps(path,plain(base/x['path'])) for x in c['roots']),'move plan outside evidence roots')
    if op=='packet':
        check(any(t['id']==args.task and t['route'].split('/')[0]==args.actor and t['purpose']==args.purpose for t in c['tasks']),'wrong recipient')
    cl,r,b=build(c,base)
    if op in PRESENCE_VIEWS:
        check('presence' in b,'missing presence plan')
        if op=='compare-presence':
            from model import diff
            prior=load(args.prior) if args.prior else {}
            check(not prior or (prior['scope']==r['scope'] and 'presence' in prior),'foreign state')
            return diff(prior,observe(c,r,b))
        book=b['presence']
        return {k:book[k] if k in book else book['groups'][k] for k in PRESENCE_FIELDS[PRESENCE_VIEWS.index(op)]}
    if op in FINANCE_VIEWS:
        check('finance' in b,'missing finance plan')
        if op=='compare-finance':
            from model import diff
            prior=load(args.prior) if args.prior else {}
            check(not prior or (prior['scope']==r['scope'] and 'finance' in prior),'foreign state')
            return diff(prior,observe(c,r,b))
        book=b['finance']
        return {k:book[k] for k in FINANCE_FIELDS[FINANCE_VIEWS.index(op)]}
    if op in ENGINEERING_VIEWS:
        check('engineering' in b,'missing engineering plan')
        if op=='compare-engineering':
            from model import diff
            prior=load(args.prior) if args.prior else {}
            check(not prior or (prior['scope']==r['scope'] and 'engineering' in prior),'foreign state')
            return diff(prior,observe(c,r,b))
        book=b['engineering']
        return {k:book[k] for k in ENGINEERING_FIELDS[ENGINEERING_VIEWS.index(op)]}
    if op in OPERATION_VIEWS:
        check('operations' in b,'missing operational source plan')
        if op=='compare-operations':
            from model import diff
            prior=load(args.prior) if args.prior else {}
            check(not prior or (prior['scope']==r['scope'] and 'operations' in prior),'foreign state')
            return diff(prior,observe(c,r,b))
        return {k:b['operations'].get(k,[]) for k in VIEW_FIELDS[OPERATION_VIEWS.index(op)]}
    if op=='packet':
        check(args.actor in c['grant']['recipients'] and args.task in r['packets'],'recipient or task')
        result=public(r['packets'][args.task],args.actor,args.purpose)
        if any(row[1]=='contract' for row in result['open']):result['fields']={}
        result.update(as_of=c['as_of'],contract=r['contracts'][result['route']])
        return result
    if op=='export-venture':return publish(c,path,allowed(c,base,args.out),cl,r,b,args)
    if op=='worksheet':return sheet(b,r)
    if op=='inspect-assets':return dict(assets=b['assets'],discovery=b['discovery'],coverage=r['coverage'],anchors=r['anchors'],unmapped=r['unmapped'])
    if op=='check-completeness':return {k:b[k] for k in ('requirements','reconciliation','findings')}
    if op=='resolve-capabilities':return dict(status=b['capabilities'],properties=b['projection'],tasks=r['packets'])
    if op=='prepare-adoption':return dict(plans=b['adoption'],properties=b['projection'])
    if op=='refresh-venture':
        state=observe(c,r,b)
        if not args.commit:return state
        check(c['grant'].get('checkpoint') is True and args.base is not None,'checkpoint authority')
        ledger=allowed(c,base,base/c['ledger']);check(ledger.suffix=='.sqlite' and ledger!=path,'ledger frame')
        _,r2,b2=build(c,base)
        check(load(path)==c and observe(c,r2,b2)==state,'stale evidence')
        return store(ledger,state,args.base,c['as_of'])
    return dict(business=b,evidence={k:r[k] for k in ('claims','coverage','packets','uses','unmapped','unclaimed','gaps')})
if __name__=='__main__':
    os.umask(0o077)
    try:
        result=main()
        print(result if isinstance(result,str) else json.dumps(result,sort_keys=True,indent=2,ensure_ascii=False,allow_nan=False))
    except Exception as e:
        print(json.dumps(dict(tag='Conflict' if str(e) in ('stale evidence','stale base','wrong scope') else 'Failure',reason=str(e) if type(e)==ValueError else type(e).__name__,recovery='Inspect grant, actual bindings, evidence, last generation and destination before retry.')))
        sys.exit(2)
