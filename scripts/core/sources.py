"""Read local evidence without following links. Only explicitly granted roots."""
import os,stat,hashlib,json,io,csv,unicodedata,zipfile
from pathlib import Path
from email import policy
from email.parser import BytesParser
from html.parser import HTMLParser
from xml.etree import ElementTree as ET
def check(x,msg):
    if not x: raise ValueError(msg)
def digest(x):
    if not isinstance(x,bytes):x=json.dumps(x,sort_keys=True,ensure_ascii=False,allow_nan=False,separators=(',',':')).encode()
    return hashlib.sha256(x).hexdigest()
def pairs(items):
    d=dict(items);check(len(d)==len(items),'duplicate fields');return d
def parse(s):
    return json.loads(s,object_pairs_hook=pairs,parse_constant=lambda x:check(False,'invalid constant'))
def plain(p):
    p=Path(os.path.abspath(p))
    check(not any(z.is_symlink() for z in (p,*p.parents)),'link in binding')
    return p
def read(p,limit):
    p=plain(p)
    with os.fdopen(os.open(p,os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK),'rb') as f:
        a=os.fstat(f.fileno())
        check(stat.S_ISREG(a.st_mode) and a.st_nlink==1,'not a unique regular file')
        check(a.st_size<=limit,'byte limit')
        b=f.read(limit+1);z=p.stat(follow_symlinks=False)
        check(len(b)==a.st_size and (a.st_dev,a.st_ino,a.st_mtime_ns,a.st_ctime_ns)==(z.st_dev,z.st_ino,z.st_mtime_ns,z.st_ctime_ns),'changed while reading')
        return b
class Visible(HTMLParser):
    def __init__(self):super().__init__();self.hide=0;self.out=[]
    def handle_starttag(self,t,a):
        if t in ('script','style','head','template'):self.hide+=1
    def handle_endtag(self,t):
        if t in ('script','style','head','template'):self.hide=max(0,self.hide-1)
    def handle_data(self,s):
        if not self.hide and s.strip():self.out.append(s.strip())
def html(s):
    h=Visible();h.feed(s);h.close();return h.out
def units(ext,b):
    if ext in ('csv','tsv'):
        rows=csv.reader(io.StringIO(b.decode('utf-8-sig'),newline=''),delimiter=',' if ext=='csv' else '\t',strict=True)
        head=next(rows);check(head and all(head) and len(set(head))==len(head),'headers')
        for i,row in enumerate(rows,2):
            if row:
                check(len(row)==len(head),'ragged');yield 'row:'+str(i),dict(zip(head,row))
    elif ext in ('json','jsonl'):
        o=parse(b.decode('utf-8-sig')) if ext=='json' else [parse(s) for s in b.splitlines() if s.strip()]
        for i,item in enumerate(o if isinstance(o,list) else [o]):
            check(isinstance(item,dict),'object expected');yield 'item:'+str(i),item
    elif ext=='eml':
        mail=BytesParser(policy=policy.default).parsebytes(b)
        for k in ['From','To','Date','Subject','Message-ID']:
            if k in mail:yield 'header:'+k,{'text':str(mail[k])}
        body=mail.get_body(preferencelist=('plain','html'))
        check(body is not None,'body unavailable')
        s=body.get_content()
        for i,t in enumerate(html(s) if body.get_content_type()=='text/html' else s.splitlines(),1):
            if t.strip():yield 'body:'+str(i),{'text':t}
    elif ext in ('docx','xlsx'):
        with zipfile.ZipFile(io.BytesIO(b)) as z:
            check(sum(i.file_size for i in z.infolist())<=16000000 and len(z.namelist())==len(set(z.namelist())),'archive bound')
            if ext=='docx':
                from docx import Document
                d=Document(io.BytesIO(b))
                for i,p in enumerate(d.paragraphs,1):
                    if p.text.strip():yield 'paragraph:'+str(i),{'text':p.text}
                for j,t in enumerate(d.tables):
                    for i,r in enumerate(t.rows):yield f'table:{j}:{i}',{'text':' | '.join(c.text for c in r.cells)}
            else:
                import openpyxl
                w=openpyxl.load_workbook(io.BytesIO(b),read_only=True,data_only=False,keep_links=False)
                for sheet in w:
                    check((sheet.max_row or 0)*(sheet.max_column or 0)<=200000,'sheet bound')
                    for i,r in enumerate(sheet.values,1):
                        if any(x is not None for x in r):yield f'{sheet.title}:{i}',{str(n):str(x) for n,x in enumerate(r,1) if x is not None}
                w.close()
    elif ext=='pdf':
        import pypdf
        for i,page in enumerate(pypdf.PdfReader(io.BytesIO(b)).pages,1):
            t=page.extract_text()
            check(t.strip(),'needs OCR');yield 'page:'+str(i),{'text':t}
    elif ext in ('txt','md','html','htm'):
        s=b.decode('utf-8-sig');check('\0' not in s,'binary')
        for i,t in enumerate(html(s) if ext.startswith('ht') else s.splitlines(),1):
            if t.strip():yield 'line:'+str(i),{'text':t}
    else:raise NotImplementedError()
def scan(config,base,collector=None):
    coverage={};records={};seen=set();total=0;count=0;roots=[]
    for grant in config['roots']:
        key=grant['id'];check(key.isidentifier() and key not in seen,'duplicate root');seen.add(key)
        path=plain(base/grant['path'])
        check(path!=Path('/') and all(not overlaps(path,x) for x in roots),'overlapping roots');roots.append(path)
        if not path.is_dir():coverage[key]={'status':'missing-root'};continue
        todo=[path];names=set()
        while todo:
            here=todo.pop()
            try:entries=sorted(plain(here).iterdir())
            except OSError:coverage[key+'/'+str(here.relative_to(path))]={'status':'unreadable'};continue
            for f in entries:
                count+=1;check(count<=config.get('max_entries',5000),'entry limit')
                rel=f.relative_to(path).as_posix();loc=key+'/'+rel
                norm=unicodedata.normalize('NFC',rel).casefold()
                check(norm not in names,'ambiguous locator');names.add(norm)
                if 'reader' in grant and rel!='records.json':continue
                if f.name.startswith('.') or any(f.relative_to(path).match(g) for g in grant.get('exclude',[])):
                    coverage[loc]={'status':'excluded'};continue
                if f.is_symlink():coverage[loc]={'status':'link-denied'};continue
                if f.is_dir():todo.append(f);continue
                ext=f.suffix.lower()[1:]
                if ext not in grant['formats']:coverage[loc]={'status':'outside-format'};continue
                if collector is not None:
                    collector.ingest(loc,f,ext,coverage,records)
                    continue
                try:
                    b=read(f,config.get('max_bytes',4000000))
                    total+=len(b)
                    if total>config.get('max_total',30000000):raise OverflowError()
                    data={}
                    for anchor,obj in units(ext,b):
                        check(anchor not in data and len(data)<config.get('max_units',10000),'unit limit')
                        data[anchor]=obj
                    check(sum(len(json.dumps(x)) for x in data.values())<24000000,'decoded bound')
                    coverage[loc]={'status':'read' if data else 'empty','digest':digest(b),'units':len(data)}
                    records[loc]=data
                except Exception as e:
                    coverage[loc]={'status':{NotImplementedError:'unsupported',ImportError:'adapter-unavailable',ModuleNotFoundError:'adapter-unavailable',OverflowError:'total-limit',PermissionError:'denied'}.get(type(e),'unreadable'),'error':type(e).__name__}
        coverage[key]={'status':'enumerated','entries':len(names)}
    return coverage,records
def overlaps(a,b):return a==b or a in b.parents or b in a.parents
