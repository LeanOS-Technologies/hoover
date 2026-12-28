"""Discovery leads limited to observed values. No automatic owner assertions."""
import re
from collections import defaultdict
PATTERNS={
'email':r'(?i)\b[\w.+-]+@[\w.-]+\.[a-z]{2,}\b',
'date':r'\b\d{4}-\d{2}-\d{2}\b|\b\d{1,2}\s+[A-Za-z]{3,9}\s+\d{4}\b',
'money':r'\b[A-Z]{3}\s*\d[\d,.]*\b|\b\d[\d,.]*\s+(?:USD|EUR|GBP|AED)\b',
'identifier':r'\b[A-Z]{1,8}-[A-Z0-9-]*[0-9]\b',
'decision-language':r'(?i)\b(?:signed|accepted|rejected|approved|declined|cancelled|not accepted|not signed)\b',
'obligation-language':r'(?i)\b(?:due|expiry|renewal|deadline|shall|must|expires|by)\b'}
def discover(rows,assets):
    out={};shared=defaultdict(set)
    for h,a in assets.items():
        loc=a['locations'][0];doc=rows.get(loc,{})
        fields={};finds=[]
        for at,row in doc.items():
            for key,v in row.items():
                if not isinstance(v,(float,int,str)):continue
                if key!='text':
                    col=fields.setdefault(key,dict(present=0,samples=[]))
                    col['present']+=1
                    if str(v) and len(col['samples'])<3:col['samples'].append([at,str(v)[:120]])
                for kind,pattern in PATTERNS.items():
                    for match in re.finditer(pattern,str(v)[:12000]):
                        if len(finds)>=120:break
                        token=match.group()
                        finds.append(dict(at=at,field=key,token=token,span=list(match.span()),kind=kind))
                        if kind in ('identifier','email'):shared[(kind,token)].add(h)
        out[h]=dict(fields=fields,hints=finds,domain_candidates=a['suggestions'],limit=120)
    return dict(index=out,possible_links=[dict(kind=k,token=t,assets=sorted(s)) for (k,t),s in shared.items() if len(s)>1],status='review only')
