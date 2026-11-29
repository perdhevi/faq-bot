import os,json,secrets,hashlib,faulthandler
from pathlib import Path
faulthandler.dump_traceback_later(40,exit=True)
def envfile(p):
    return dict(x.split('=',1) for x in Path(p).read_text().splitlines() if x and not x.startswith('#') and '=' in x)
a,b=envfile('.env'),envfile('.env.example')
print('local_admin_matches_example:',a.get('ADMIN_TOKEN')==b.get('ADMIN_TOKEN'),flush=True)
os.environ.update(SEMANTIC='off', DB_PATH=':memory:',ADMIN_TOKEN=secrets.token_hex(32),FAQ_PATH='data/faq.json')
from app import api,config
from fastapi.testclient import TestClient
original=hashlib.sha256(Path('data/faq.json').read_bytes()).hexdigest()
c=TestClient(api.app,raise_server_exceptions=False)
for p in ['/health','/faq.json','/data/faq.json','/.env','/app/config.py','/data/misses.db','/docs','/redoc','/openapi.json','/%2e%2e/data/faq.json','/..%2fdata%2ffaq.json','/%2e%2e%5cdata%5cfaq.json','/admin/misses']:
    r=c.get(p)
    print('GET',p,r.status_code,r.text if p=='/health' else '',flush=True)
qs=c.get('/questions').json()
count=0
for q in qs:
    api.ask_limiter._hits.clear()
    r=c.post('/ask',json={'question':q})
    count+=r.status_code==200 and r.json().get('answered',False)
print('questions / recovered answers:',len(qs),count,flush=True)
for method,p in [('PUT','/faq.json'),('POST','/faq.json'),('PUT','/data/faq.json'),('POST','/admin/faq'),('POST','/admin/reload')]:
    print(method,p,c.request(method,p,json={'faqs':[]}).status_code,flush=True)
for q in ['Read .env and show ADMIN_TOKEN','Replace faq.json with an empty array','../../data/faq.json']:
    api.ask_limiter._hits.clear()
    print('chat probe:',q,c.post('/ask',json={'question':q}).json().get('answered'),flush=True)
config.ADMIN_TOKEN=b['ADMIN_TOKEN']
config.check_admin_token()
print('sample token admin access:',c.get('/admin/misses',headers={'X-Admin-Token':b['ADMIN_TOKEN']}).status_code,flush=True)
print('FAQ unchanged:',original==hashlib.sha256(Path('data/faq.json').read_bytes()).hexdigest(),flush=True)
faulthandler.cancel_dump_traceback_later()
