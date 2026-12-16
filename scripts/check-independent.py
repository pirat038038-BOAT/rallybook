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

# Verify direct browser routes as well as the data API.
import hashlib,json
v=runpy.run_path('scripts/verify-independent.py')['verify']
pages=('index.html','style.css','hub.css','sports-research.html','research-source-center.html','rallybook-systems.html','sports-home.html','sport-center.html','basketball-center.html')
assert set(pages)<=required
basketball=('basketball-center.js','basketball-api/league-master-priority-a.json','basketball-api/hourly-health.json','sports-daily/basketball/2026-12-17.json.gz')
assert set(basketball[:2])<=required
plan={'origin':'https://rallybook-sports.example.workers.dev','commit':'a'*40,'runId':'123','samples':{p:hashlib.sha256(p.encode()).hexdigest() for p in (*pages,*basketball)}}
seen=[]
def mock_fetch(origin,route):
 assert origin==plan['origin']
 p=route.split('?')[0];seen.append(p)
 if p=='/api/updates/status':
  return json.dumps({'commit':plan['commit'],'runId':'123','site':origin,'workRequired':False}).encode()
 return p.removeprefix('/api/data/').removeprefix('/').encode()
v.__globals__['fetch']=mock_fetch
v(plan)
assert all('/'+p in seen for p in pages)
assert all('/api/data/'+p in seen for p in basketball)
v.__globals__['time'].sleep=lambda _:None
def must_fail(p,fetcher,message):
 v.__globals__['fetch']=fetcher
 try:v(p)
 except RuntimeError as e:assert message in str(e),str(e)
 else:raise AssertionError('Invalid basketball release accepted')
for missing in ('basketball-center.html',*basketball[:2]):
 bad=dict(plan,samples={k:h for k,h in plan['samples'].items() if k!=missing})
 must_fail(bad,mock_fetch,'Missing required')
for target in ('/basketball-center.html',*('/api/data/'+p for p in basketball)):
 def wrong(origin,route):
  return b'stale bytes' if route.split('?')[0]==target else mock_fetch(origin,route)
 expected=('Readback bytes differ: '+target.removeprefix('/api/data/')) if target.startswith('/api/data/') else ('Browser page readback differs: '+target.removeprefix('/'))
 must_fail(plan,wrong,expected)
v.__globals__['fetch']=mock_fetch
select=m['basketball_readback_names']
names={'basketball-api/league-readiness.json','basketball-api/hourly-health.json','basketball-api/2027-01-01.json.gz','sports-daily/basketball/2026-12-31.json.gz','sports-daily/basketball/2027-01-02.json.gz'}
assert select(names|{'basketball-api/2027-01-03.json.gz','sports-daily/football/2027-01-01.json.gz'},'2026-12-31')==names
assert select({},'2026-12-31')==set()
print('PASS basketball release readback: direct page, JS, master, reports, next 2 days, missing/mismatched assets and year boundary.')
print('PASS research and sports dashboards direct browser route verification.')

# Generated profile gzip must preserve the exact saved source bytes and reject invalid data.
import gzip
with tempfile.TemporaryDirectory() as d:
 public=pathlib.Path(d)
 raw=b'{"players":{"women:1":{"records":{"singles":{"rank":12}}}}}'
 (public/'career-high.json').write_bytes(raw)
 m['stage_profile'](public)
 packed=(public/'career-high.json.gz').read_bytes()
 assert gzip.decompress(packed)==raw
 m['stage_profile'](public)
 assert (public/'career-high.json.gz').read_bytes()==packed
 (public/'career-high.json').write_text('{}')
 try:m['stage_profile'](public)
 except ValueError:pass
 else:raise AssertionError('Invalid career-high snapshot accepted')
print('PASS compressed career-high staging, lossless bytes, determinism and invalid dataset rejection.')
