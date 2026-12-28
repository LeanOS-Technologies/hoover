"""Local owner entry. The caller chooses the exact folders and a fresh private output."""
import argparse,sys,os,json,uuid
from datetime import datetime,timezone,timedelta
from pathlib import Path
from sources import check,plain,overlaps
from hoover import build,observe
from pack import fresh,write_zip,bundle
from media import FORMATS
from estate import ident
def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('venture')
    parser.add_argument('folders',nargs='+',type=Path)
    parser.add_argument('--out',required=True,type=Path)
    parser.add_argument('--profile',choices=['portable','full','venture','lightweight'],default='portable')
    parser.add_argument('--ocr',action='store_true')
    parser.add_argument('--sample-media',action='store_true')
    a=parser.parse_args()
    out=plain(a.out);home=Path(__file__).resolve().parents[1]
    check(out.suffix=='.zip' and not overlaps(home,out),'fresh output ZIP outside worker required')
    start=datetime.now(timezone.utc)
    roots=[]
    for i,item in enumerate(a.folders):
        path=plain(item)
        check(path.is_dir() and path!=path.parent and not overlaps(out,path) and not overlaps(home,path),'separate evidence folders and output')
        roots.append(dict(id='collection'+str(i+1),path=str(path),formats=FORMATS,allow={},exclude=['*.key','*.pem','*.sqlite','*.env','credentials*','password*'],**{'for':[]}))
    c=dict(venture=ident(a.venture),actor='local-owner',purpose='private-inventory',mandate=str(uuid.uuid4()),mode='export',strategy='standalone',
           roots=roots,as_of=start.isoformat(),routes={},tasks=[],media=dict(frames=a.sample_media,audio=a.sample_media,ocr=a.ocr),
           grant=dict(actor='local-owner',purpose='private-inventory',venture=a.venture,roots=[r['id'] for r in roots],recipients=[],inspect=True,start=start.isoformat(),end=(start+timedelta(hours=2)).isoformat()))
    def write(path):
        cl,r,b=build(c,Path.cwd())
        files,blobs=bundle(c,r,b,cl,a.profile)
        m=write_zip(path,files,blobs,cl,a.profile,c['venture'])
        _,second,enterprise=build(c,Path.cwd())
        check(observe(c,r,b)==observe(c,second,enterprise),'collection changed')
        check(datetime.now(timezone.utc)<start+timedelta(hours=2),'renew collection mandate')
        return dict(assets=len(cl.assets),review=len(b['findings']),profile=a.profile,members=len(m['members']),excluded=[k for k,v in r['coverage'].items() if v['status'] in ('excluded','outside-format','unreadable','link-denied')])
    print(json.dumps(fresh(out,write),indent=2))
if __name__=='__main__':
    os.umask(0o077)
    try:main()
    except Exception as exc:print('Collection stopped:',exc,file=sys.stderr);sys.exit(2)
