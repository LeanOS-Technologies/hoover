"""Recover original relative locators under fresh roots. Never import permissions."""
from pathlib import Path
from pack import *
import sys
def reopen(src,dest):
    m=verify(src)
    check(not m['base'] and m['profile'] in ('portable','full'),'closed archive required')
    root='venture/'+ident(m['venture'])+'/'
    check(not overlaps(dest,Path(__file__).resolve().parents[1]) and dest.parent.is_dir(),'source frame')
    with zipfile.ZipFile(src) as z:
        seed=parse(z.read(root+'.hoover/rebind.json'))
        assets=parse(z.read(root+'.assets/register.json'))
        names=set();ok=set()
        for r in seed['roots']:
            key=r['id'];check(key.isidentifier() and r['path']=='sources/'+key and key not in ok,'root binding')
            ok.add(key);r['allow']={};r['for']=[]
        seed={k:v for k,v in seed.items() if k in ('venture','engineering','finance','presence','operations','tables','mappings','identities','types','descriptions','accounts','requirements','relationships','authorities','cues','routes','tasks','roots')}
        seed.update(actor='',purpose='',mandate='',as_of='',grant={},strategy='standalone',mode='export')
        dest.mkdir(mode=0o700)
        try:
            for k in ok:(dest/'sources'/k).mkdir(parents=True)
            for r in seed['roots']:
                if 'reader' not in r:continue
                key=r['id']
                nameset=['READY']+(['inventory.json','evidence.json'] if r['reader']['family']=='sessions' else ['result.json'])
                for name in nameset:
                    with (dest/'sources'/key/name).open('xb') as out:
                        out.write(z.read(root+'.hoover/captures/'+key+'/'+name))
            for h,a in assets.items():
                for loc in a['locations']:
                    normal=safe(loc);check(normal not in names and loc.split('/')[0] in ok,'source collision')
                    names.add(normal)
                    path=dest/'sources'/loc
                    path.parent.mkdir(exist_ok=True,parents=True)
                    with path.open('xb') as out,z.open(a['local']) as f:shutil.copyfileobj(f,out)
                    check(fingerprint(path,2**48)[0]==h,'source mismatch')
            (dest/'inert.json').write_bytes(encode(seed))
            (dest/'READY').write_text(digest(m))
            return len(names)
        except BaseException:
            shutil.rmtree(dest);raise
if __name__=='__main__':
    os.umask(0o077)
    check(len(sys.argv)==3,'usage: reopen.py ARCHIVE FRESH_FOLDER')
    print(reopen(plain(sys.argv[1]),plain(sys.argv[2])))
