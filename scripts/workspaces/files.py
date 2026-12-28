"""Bounded, in-place export reader. No archive extraction or external resolution."""
import csv,io,zipfile,hashlib,re,posixpath,stat
from pathlib import Path,PurePosixPath
from html.parser import HTMLParser
from urllib.parse import urlsplit,unquote
from xml.etree import ElementTree as ET
from model import check,decode
from hosts import record
class Parser(HTMLParser):
    def __init__(self):
        super().__init__();self.skip=0;self.parts=[];self.links=[]
    def handle_starttag(self,tag,attrs):
        a=dict(attrs)
        if tag in ('script','style','noscript'):self.skip+=1
        if self.skip:return
        if tag in ('p','div','tr','br','li','h1','h2','h3'):self.parts.append('\n')
        if tag in ('td','th'):self.parts.append('\t')
        for name,rel in [('href','link'),('src','asset'),('ri:content-title','page-title'),('ri:filename','attachment'),('ac:name','macro')]:
            if a.get(name):self.links.append((rel,a[name]))
    def handle_endtag(self,t):
        if t in ('script','style','noscript'):self.skip=max(0,self.skip-1)
    def handle_data(self,s):
        if not self.skip:self.parts.append(s)
def markup(s):
    p=Parser();p.feed(s);p.close()
    return ''.join(p.parts).strip(),p.links
def xml(g,b):
    s=b.decode('utf-8-sig')
    check('\x00' not in s and not re.search(r'<!\s*(DOCTYPE|ENTITY)',s,re.I),'unsupported XML')
    root=ET.fromstring(s)
    kinds={'Page':'page','BlogPost':'blog','Comment':'comment','Attachment':'attachment','Space':'space','BodyContent':'body'}
    rows=[];bodies={}
    for el in root.iter('object'):
        kind=kinds.get(el.get('class','').split('.')[-1]);id=el.findtext('id')
        if not kind or not id:continue
        values={p.get('name'):p.findtext('id') or p.text or '' for p in el.findall('property') if p.get('name')}
        if kind=='body':bodies[values.get('content')]=values.get('body','')
        else:rows.append((kind,id,values))
    if not rows:g.gap('xml','unrecognised entity layout')
    for kind,id,p in rows:
        parent=next((g.ref(t,p[f]) for f,t in [('parent','page' if kind=='page' else 'comment'),('containerContent','page'),('content','page'),('space','space')] if p.get(f)),None)
        src=bodies.get(id,'');text,links=markup(src)
        k=g.add(kind,id,p.get('title') or p.get('name'),text,{a:p[a] for a in ('version','contentStatus','creationDate','lastModificationDate','fileName') if a in p},p.get('version'),parent,'text' if text else 'metadata')
        for rel,dst in links:g.edge(k,rel,dst)
    g.gap('xml','selected entities only, verify history and restrictions')
def parse(g,name,b):
    ext=PurePosixPath(name).suffix.lower()
    if ext=='.xml' and name.split('/')[-1]=='entities.xml':return xml(g,b)
    if ext=='.json' and name.endswith('.hoover.json'):
        d=decode(b);check(d['provider']==g.provider and d['scope']==g.scope,'foreign snapshot')
        for x in d['items']:record(g,x)
        return
    if ext not in ('.md','.html','.htm','.txt','.csv'):
        g.add('asset',name,name,fields={'bytes':len(b),'sha256':hashlib.sha256(b).hexdigest()},coverage='bytes inventoried, content unread');return
    s=b.decode('utf-8-sig')
    if ext=='.csv':
        rows=csv.reader(io.StringIO(s));header=next(rows,[])
        k=g.add('table',name,name,fields={'columns':header},coverage='exported view')
        for i,row in enumerate(rows,1):
            if i>50000:g.gap(k,'row cap');break
            if len(row)!=len(header):g.gap(k,'row width mismatch')
            g.add('row',name+'#'+str(i),row[0] if row else '', '\n'.join(str(a)+' = '+str(v) for a,v in zip(header,row)),{'cells':row},parent=k)
        return
    text,links=markup(s) if ext.startswith('.ht') else (s,[('asset' if a else 'link',x) for a,x in re.findall(r'(!?)\[[^\]]*\]\(([^)]+)\)',s)])
    m=re.search(r'([0-9a-fA-F]{32})(?=\.[^.]+$)',name)
    k=g.add('page',m[1] if m and g.provider=='notion' else name,PurePosixPath(name).stem,text,{'path':name})
    for rel,url in links:
        u=urlsplit(url)
        if not u.scheme and not u.netloc and u.path and rel in ('asset','link'):
            dest=posixpath.normpath(posixpath.join(posixpath.dirname(name),unquote(u.path)))
            target=re.search(r'([0-9a-fA-F]{32})(?=\.[^.]+$)',dest)
            url=g.ref('page',target[1] if target and g.provider=='notion' else dest) if dest.lower().endswith(('.md','.htm','.html','.txt')) else g.ref('table' if dest.endswith('.csv') else 'asset',dest)
        g.edge(k,rel,url)
def files(g,p):
    check(not p.is_symlink(),'symlink input')
    seen=set();total=0
    def take(name,size,read):
        nonlocal total
        check(not name.startswith('/') and '..' not in PurePosixPath(name).parts and chr(92) not in name and name not in seen,'unsafe or duplicate member')
        seen.add(name);total+=size
        check(len(seen)<=20000 and total<=256*1024**2,'split large input')
        if size>32*1024**2:g.gap(name,'oversized member');return
        try:parse(g,name,read())
        except (UnicodeError,ET.ParseError,csv.Error):g.gap(name,'unreadable encoding or layout')
    if p.is_dir():
        for f in sorted(p.rglob('*')):
            if f.is_symlink():g.gap(f.name,'symlink skipped')
            elif f.is_file():take(f.relative_to(p).as_posix(),f.stat().st_size,f.read_bytes)
    elif zipfile.is_zipfile(p):
        with zipfile.ZipFile(p) as z:
            for m in z.infolist():
                if m.is_dir():continue
                check(not stat.S_ISLNK(m.external_attr>>16) and not m.flag_bits&1,'link or encrypted member')
                take(m.filename,m.file_size,lambda:z.read(m))
    else:take(p.name,p.stat().st_size,p.read_bytes)
    g.gap('snapshot','source permissions, deleted items and omitted views unknown')
