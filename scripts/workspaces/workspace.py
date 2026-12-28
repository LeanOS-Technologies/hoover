import argparse,json,sys,os,tempfile,shutil
from pathlib import Path
from model import Graph,decode,check,digest
from files import files
from api import http,scan
from hosts import replay
from changes import notion_event,queue
def main():
    p=argparse.ArgumentParser()
    p.add_argument('route',choices=['native','mcp','browser','api','export','local','events'])
    p.add_argument('--provider',required=True,choices=['confluence','notion'])
    p.add_argument('--scope',required=True)
    p.add_argument('--input',type=Path)
    p.add_argument('--out',type=Path,required=True)
    p.add_argument('--root',action='append')
    p.add_argument('--site',default='')
    p.add_argument('--budget',type=int,default=500)
    p.add_argument('--minimal',action='store_true')
    for x in ['prior','claims']:p.add_argument('--'+x,type=Path)
    a=p.parse_args()
    check(not a.out.exists() and a.out.parent.is_dir(),'use a new output path')
    if a.input:
        check(a.input.is_dir() or a.input.is_file(),'invalid input')
        check(not a.out.resolve().is_relative_to(a.input.resolve()),'keep output outside source')
    g=Graph(a.provider,a.scope,a.route)
    prior=decode(a.prior.read_bytes()) if a.prior else None
    if a.route=='events':
        check(a.root and a.input,'missing authorised objects or input')
        binding=[a.provider,a.scope,a.route]
        check(not prior or prior['binding']==binding,'wrong queue')
        if a.provider=='notion':
            events=[notion_event(a.input.read_bytes(),os.environ['HOOVER_SIGNATURE'],os.environ['HOOVER_VERIFICATION'],a.scope,os.environ['HOOVER_SUBSCRIPTION'])]
        else:
            # Offline queue replay only. No network calls from imported events.
            src=decode(a.input.read_bytes());check(src['site']==a.scope,'wrong site')
            events=src['events']
        data=queue(events,a.root,(prior or {}).get('seen'))
        data.update(binding=binding,mode='verified-notion' if a.provider=='notion' else 'offline-advisory')
    else:
        pending=None
        if a.route=='api':
            check(a.root and a.budget>0,'explicit roots and budget required')
            if a.provider=='confluence':check(a.site==a.scope,'site mismatch')
            scan(g,http(a.provider,a.site,os.environ['HOOVER_AUTH']),a.root,a.budget,not a.minimal)
        else:
            check(a.input and not a.input.is_symlink(),'regular input required')
            if a.route in ('export','local'):files(g,a.input)
            else:pending=replay(g,decode(a.input.read_bytes()))
        data=g.finish(prior,decode(a.claims.read_bytes()) if a.claims else [])
        if pending:data['pending']=pending
    tmp=Path(tempfile.mkdtemp(dir=a.out.parent))
    try:
        for name,v in [('result',data),('progress',data.get('progress',data)),('records',data.get('records',[]))]:
            (tmp/(name+'.json')).write_text(json.dumps(v,ensure_ascii=False,indent=2),encoding='utf8')
        (tmp/'READY').write_text(digest(data));tmp.rename(a.out)
    except BaseException:
        shutil.rmtree(tmp);raise
    print(json.dumps({k:len(data.get(k,[])) for k in ('nodes','edges','gaps','refresh','records')}))
if __name__=='__main__':
    os.umask(0o077)
    try:main()
    except Exception as e:sys.exit('Stopped: '+type(e).__name__+' — check binding, input, credentials and destination')
