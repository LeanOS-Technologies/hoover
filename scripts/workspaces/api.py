"""Bound REST reads. No redirects, mutation methods, credential discovery or URL following."""
from urllib.request import build_opener,HTTPRedirectHandler,Request
from urllib.error import HTTPError,URLError
from urllib.parse import quote,unquote,urlencode,urlsplit,parse_qs
import re,os,json,time
from model import check,decode,rich,plain
from files import markup

class StopRedirect(HTTPRedirectHandler):
    def redirect_request(self,*a):return None
def http(provider,site,auth):
    if provider=='notion':
        base='https://api.notion.com/v1'
        headers={'Notion-Version':'2026-12-01'}
    else:
        check(re.fullmatch('[a-z0-9-]+[.]atlassian[.]net',site),'expected tenant host')
        base='https://'+site+'/wiki/api/v2'
        headers={}
    check(auth and '\n' not in auth and '\r' not in auth,'missing host authorization')
    headers.update({'Authorization':auth,'Accept':'application/json','Content-Type':'application/json'})
    op=build_opener(StopRedirect())
    def read(path,params,post):
        check(path.startswith('/') and not path.startswith('//') and '..' not in path,'invalid route')
        if post:check(provider=='notion' and re.fullmatch('/data_sources/[a-zA-Z0-9-]+/query',path),'unsupported POST')
        req=Request(base+path+('?' + urlencode(params) if params and not post else ''),json.dumps(params).encode() if post else None,headers)
        for attempt in range(3):
            try:
                with op.open(req,timeout=20) as res:
                    b=res.read(16777217);check(len(b)<=16777216,'split oversized response')
                    d=decode(b)
                    link=re.search(r'<([^>]+)>;\s*rel="?next',res.headers.get('Link',''))
                    if link:d['_continuation']=link[1]
                    return d
            except HTTPError as e:
                if e.code not in (429,529) or attempt==2:raise
                wait=e.headers.get('Retry-After','2')
                if not wait.isdigit() or int(wait)>20:raise
                time.sleep(int(wait))
    return read

def scan(g,read,roots,budget=500,extras=True):
    notion=g.provider=='notion';done=set()
    def get(path,params,post=False):
        if g.calls>=budget:g.gap(path,'budget exhausted');return
        g.calls+=1
        try:return read(path,params,post)
        except HTTPError as e:
            g.gap(path,'HTTP '+str(e.code))
            if e.code==401:raise ValueError('authorization expired')
        except (URLError,TimeoutError):g.gap(path,'network unavailable')
    def many(path,**filters):
        post=path.endswith('/query')
        q=dict(filters,**({'page_size':100} if notion else {'limit':50}))
        seen=set();count=0
        while True:
            d=get(path,q,post)
            if d is None:return
            check(isinstance(d.get('results'),list),'missing results')
            count+=len(d['results'])
            yield from d['results']
            if notion:
                if (d.get('request_status') or {}).get('incomplete_reason') or post and count>=10000:g.gap(path,'check query cap or partition')
                if d.get('has_more') is False:return
                cursor=d.get('next_cursor');param='start_cursor'
            else:
                link=d.get('_continuation') or d.get('_links',{}).get('next')
                if not link:return
                cursor=parse_qs(urlsplit(link).query).get('cursor',[None])[0];param='cursor'
            if not cursor or cursor in seen:g.gap(path,'missing or repeated cursor');return
            seen.add(cursor);q[param]=cursor
    def conf(kind,x,parent=None):
        id=x['id'];body=x.get('body',{});s=body.get('storage',{}).get('value','')
        text,links=markup(s) if s else ('',[])
        if not s and body.get('atlas_doc_format'):
            adf=body['atlas_doc_format']['value'];text=plain(decode(adf) if isinstance(adf,str) else adf)
        fields={k:v for k,v in x.items() if k not in ('body','_links','downloadLink')}
        if s:fields['storage']=s
        elif body:fields['source_body']=body
        if kind=='page' and x.get('parentId'):parent=g.ref(x.get('parentType') or 'page',x['parentId'])
        elif kind=='page' and x.get('spaceId'):parent=g.ref('space',x['spaceId'])
        k=g.add(kind,id,x.get('title',''),text,fields,x.get('version',{}).get('number'),parent,'text' if text or kind in ('space','label','version') else 'reference' if kind=='attachment' else 'body unavailable')
        for rel,dest in links:g.edge(k,rel,dest)
        if x.get('parentCommentId'):g.edge(k,'reply',g.ref(kind,x['parentCommentId']))
        if kind!='page' or not extras:return
        for category in ('footer-comments','inline-comments','attachments','labels','versions'):
            path='/pages/'+str(int(id))+'/'+category
            for row in many(path,**({'body-format':'storage'} if category.endswith('comments') else {})):
                if category=='versions':row=dict(row,id=str(id)+'@'+str(row['number']))
                if category=='labels':
                    tag=g.add('label',row['id'],row.get('name',''));g.edge(k,'tag',tag)
                else:conf(category[:-1],row,k)
    def notion_obj(kind,x,parent=None,depth=0):
        if depth>60:g.gap(kind,'depth limit');return
        id=x['id'];key=g.ref(kind,id);sid=quote(id,safe='')
        if key in done:
            if parent:g.edge(parent,'refers',key)
            return
        done.add(key)
        if depth>60:g.gap(key,'depth limit');return
        typ=x.get('type','');content=x.get(typ,{}) or {}
        props=x.get('properties',{})
        title=rich(x.get('title',[])) or next((rich(v['title']) for v in props.values() if isinstance(v.get('title'),list)),'')
        text=rich(x.get('rich_text',[]) or content.get('rich_text',[]) or content.get('caption',[]))
        if typ=='table_row':text=' | '.join(rich(cell) for cell in content['cells'])
        if not parent:
            p=x.get('parent',{});pt=p.get('type','')
            if pt.endswith('_id') and p.get(pt):parent=g.ref(pt[:-3],p[pt])
        fields=dict(x)
        if kind=='data_source':
            for name,v in props.items():
                dest=v.get('relation',{}).get('data_source_id')
                if dest:g.edge(key,'schema:'+name,g.ref('data_source',dest))
        if kind=='page':
            lines=[]
            for name,v in props.items():
                t=v.get('type');value=v.get(t)
                if v.get('has_more') or t in ('title','rich_text','people','relation') and isinstance(value,list) and len(value)>=25:
                    pid=quote(unquote(v['id']),safe='')
                    items=list(many('/pages/'+sid+'/properties/'+pid))
                    fields.setdefault('expanded',{})[name]=items
                    if items:value=[a[t] for a in items if t in a]
                if t=='files':
                    for file in value or []:g.edge(key,'file:'+name,'filename:'+file.get('name','unknown'))
                if t=='relation':
                    for dest in value or []:g.edge(key,'relation:'+name,g.ref('page',dest['id']))
                if t=='rollup' and isinstance(value,dict) and value.get('type') in ('incomplete','unsupported'):g.gap(key,'incomplete rollup '+name)
                if t in ('title','rich_text'):lines.append(name+' = '+rich(value or []))
                elif t in ('number','checkbox','date','status','select','multi_select','formula','rollup'):lines.append(name+' = '+json.dumps(value,ensure_ascii=False))
            text='\n'.join(lines)
        if typ in ('child_page','child_database'):
            child=typ[6:];g.edge(key,'child',g.ref(child,id))
            if extras:root(child,id,depth+1)
        if typ=='link_to_page':
            for name,target in content.items():
                if name.endswith('_id'):g.edge(key,'link',g.ref(name[:-3],target))
        if typ=='synced_block' and content.get('synced_from'):g.edge(key,'sync',g.ref('block',content['synced_from']['block_id']))
        for rt in content.get('rich_text',[]) or x.get('rich_text',[]):
            if rt.get('href'):g.edge(key,'link',rt['href'])
            mention=rt.get('mention',{})
            for mt in ('page','database','data_source'):
                if mention.get(mt):g.edge(key,'mention',g.ref(mt,mention[mt]['id']))
        media=typ in ('file','image','video','audio','pdf','embed')
        g.add(kind,id,title or content.get('title',''),text,fields,x.get('last_edited_time'),parent,'reference' if media else 'unsupported' if typ=='unsupported' else 'text')
        if kind=='database':
            for source in x.get('data_sources',[]):root('data_source',source['id'],depth+1)
        if kind=='data_source':
            for item in many('/data_sources/'+sid+'/query'):
                if item.get('object')=='page':notion_obj('page',item,key,depth+1)
                else:g.gap(key,'non-page query result')
        if kind=='page' or kind=='block' and x.get('has_children') and typ not in ('child_page','child_database'):
            for ix,b in enumerate(many('/blocks/'+sid+'/children')):
                g.edge(key,'position:'+str(ix),g.ref('block',b['id']))
                notion_obj('block',b,key,depth+1)
        if extras and kind in ('page','block'):
            for c in many('/comments',block_id=id):notion_obj('comment',c,key,depth+1)
    def root(kind,id,depth=0):
        check(re.fullmatch(r'[A-Za-z0-9-]+',id),'invalid root')
        if notion:
            check(kind in ('page','block','database','data_source'),'invalid notion type')
            if g.ref(kind,id) in done:return
            d=get('/'+kind+'s/'+id,{})
            if d:
                check(g.ref(kind,d['id'])==g.ref(kind,id),'unexpected root')
                notion_obj(kind,d,depth=depth)
        else:
            check(kind in ('space','page') and id.isdigit(),'invalid confluence type')
            if kind=='space':
                space=get('/spaces/'+id,{})
                if not space:return
                check(str(space['id'])==id,'wrong space')
                conf(kind,space)
                for page in many('/spaces/'+id+'/pages',**{'body-format':'storage','depth':'all','status':'current'}):
                    check(str(page['spaceId'])==id,'page outside scope')
                    conf('page',page)
            else:
                d=get('/pages/'+id,{'body-format':'storage'})
                if d:
                    check(str(d['id'])==id,'wrong page')
                    conf(kind,d)
    g.gap('scope','effective permissions unknown, attachment bytes not acquired')
    if not extras:g.gap('scope','minimal scan omits related collections')
    for item in roots:root(*item.split(':',1))
