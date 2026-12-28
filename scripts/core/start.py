"""Make an unprivileged inventory plan on stdout. Host must add the actual mandate."""
import argparse,json
from media import FORMATS
from sources import plain,check
from catalog import compile_csv
p=argparse.ArgumentParser()
p.add_argument('venture');p.add_argument('root',nargs='+');p.add_argument('--catalog')
a=p.parse_args()
roots=[]
for i,s in enumerate(a.root):
    f=plain(s);check(f.is_dir() and f!=f.parent,'choose an approved business folder')
    roots.append(dict(id='source'+str(i+1),path=str(f),formats=FORMATS,exclude=['*.key','*.pem','*.sqlite','*.env','credentials*','password*'],allow={},**{'for':[]}))
print(json.dumps(dict(venture=a.venture,mode='export',roots=roots,routes=compile_csv(a.catalog,a.venture)['routes'] if a.catalog else {},tables=[],mappings=[],identities={},tasks=[],authorities={},
    actor='',purpose='',mandate='',as_of='',grant=dict(actor='',purpose='',venture=a.venture,start='',end='',roots=[],recipients=[],inspect=False,checkpoint=False)),indent=2,ensure_ascii=False))
