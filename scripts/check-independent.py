import pathlib,runpy,tempfile
m=runpy.run_path('scripts/prepare-independent.py')
url=m['site_url'];inventory=m['inventory'];required=m['REQUIRED']
assert url('https://rallybook-sports.example.workers.dev/')=='https://rallybook-sports.example.workers.dev'
for bad in ('https://rallybook-wta-th.primebead25.chatgpt.site','http://rallybook-sports.example.workers.dev','https://other.example.workers.dev','https://rallybook-sports.example.workers.dev/path','https://user@rallybook-sports.example.workers.dev'):
 try:url(bad);raise AssertionError('Unsafe URL accepted')
 except ValueError:pass
with tempfile.TemporaryDirectory() as d:
 root=pathlib.Path(d);paths=['dist/'+p for p in required]
 for p in paths+['dist/.tmp.json']:
  f=root/p;f.parent.mkdir(parents=True,exist_ok=True);f.write_text('test')
 files,excluded=inventory(root,paths+['dist/.tmp.json'])
 assert len(files)==len(required) and excluded==['.tmp.json']
 for extra in ('data/private.json','dist/secret.txt','dist/api/key.json','dist/rallybook-connect-r357.zip','dist/other.zip'):
  f=root/extra;f.parent.mkdir(parents=True,exist_ok=True);f.write_text('x')
  try:inventory(root,paths+[extra]);raise AssertionError('Unsafe asset accepted')
  except ValueError:pass
 try:inventory(root,paths[:-1]);raise AssertionError('Missing core asset accepted')
 except ValueError:pass
print('PASS independent origin restriction, public staging, hidden file exclusion and required assets.')

# Research pages must be verified at both browser routes, not merely the data API.
import hashlib
assert {'sports-research.html','research-source-center.html'} <= required
v=runpy.run_path('scripts/verify-independent.py')['verify']
origin='https://rallybook-sports.example.workers.dev'
pages=('sports-research.html','research-source-center.html')
plan={'origin':origin,'commit':'a'*40,'runId':'123','samples':{p:hashlib.sha256(p.encode()).hexdigest() for p in pages}}
seen=[]
def mock_fetch(origin_arg,route):
 assert origin_arg==origin
 p=route.split('?')[0]
 seen.append(p)
 if p=='/api/updates/status':
  import json
  return json.dumps({'commit':plan['commit'],'runId':'123','site':origin,'workRequired':False}).encode()
 name=p.rsplit('/',1)[-1]
 return (name if name.endswith('.html') else name+'.html').encode()
v.__globals__['fetch']=mock_fetch
v(plan)
for p in pages:
 assert '/'+p in seen and '/'+p.removesuffix('.html') in seen
print('PASS research browser route readback.')
