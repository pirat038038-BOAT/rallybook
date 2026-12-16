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
basketball=('basketball-center.js','basketball-api/league-master-priority-a.json','basketball-api/hourly-health.json','sports-daily/basketball/2026-12-17.json.gz','basketball-api/forward-column-targets.json','basketball-api/active-column-targets.json','basketball-api/refresh-integrity.json','sports-detail/basketball/form/2026-12-17.json.gz')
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
coverage={'basketball-api/forward-column-targets.json','basketball-api/active-column-targets.json','basketball-api/refresh-integrity.json',
          'sports-daily/basketball/2026-12-29.json.gz','sports-detail/basketball/form/2026-12-30.json.gz',
          'sports-detail/basketball/form/2027-01-02.json.gz','sports-detail/basketball/form/2027-01-07.json.gz'}
assert select(names|coverage|{'sports-daily/basketball/2026-12-28.json.gz','sports-detail/basketball/form/2027-01-08.json.gz','sports-detail/football/form/2026-12-31.json.gz'},'2026-12-31')==names|coverage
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

# Weekly football staging must work without any fresh provider request.
import datetime as dt
weekly=runpy.run_path('scripts/football-weekly-standings.py')
with tempfile.TemporaryDirectory() as d:
 public=pathlib.Path(d);base=public/'sports-detail/football';base.mkdir(parents=True)
 table={'key':'ESPN|soccer/eng.1|2026','provider':'ESPN','leagueName':'Test','source':'https://example.com','checkedAt':'2026-01-04T18:00:00Z','rows':[{'season':'2026','rank':1}]}
 source=base/'tables.json.gz';target=base/'weekly-standings'
 weekly['write'](source,{'sport':'football','tables':[table]})
 assert m['stage_football_weekly'](public,1)['status']=='skipped_file_limit'
 assert not target.exists()
 result=m['stage_football_weekly'](public,2)
 assert result['status']=='ready' and result['addedFiles']==2 and result['latestWeek']=='2026-01-05'
 assert weekly['read'](target/'2026-01-05.json.gz')['tables']==[table]
 before={p.name:p.read_bytes() for p in target.iterdir()}
 assert m['stage_football_weekly'](public,0)['addedFiles']==0
 assert before=={p.name:p.read_bytes() for p in target.iterdir()}
 newer=dict(table,checkedAt='2026-01-12T00:00:00Z')
 weekly['write'](source,{'sport':'football','tables':[newer]})
 assert m['stage_football_weekly'](public,0)['status']=='skipped_file_limit'
 assert before=={p.name:p.read_bytes() for p in target.iterdir()}
 assert m['stage_football_weekly'](public,1)['weeks']==2
 assert (target/'2026-01-05.json.gz').read_bytes()==before['2026-01-05.json.gz']
 (target/'2026-01-05.json.gz').write_bytes(b'corrupt')
 assert m['stage_football_weekly'](public,5)['status']=='unavailable'
 assert (target/'2026-01-05.json.gz').read_bytes()==b'corrupt'
print('PASS football weekly staging: 404 bootstrap, retained history, deterministic bytes, capacity and corruption safeguards.')

weekly_names=('football-standings.html','sports-detail/football/weekly-standings/index.json.gz','sports-detail/football/weekly-standings/2026-01-05.json.gz')
weekly_plan=dict(plan,samples={**plan['samples'],**{p:hashlib.sha256(p.encode()).hexdigest() for p in weekly_names}})
def weekly_fetch(origin,route):
 if route.split('?')[0]=='/api/updates/status':
  status=json.loads(mock_fetch(origin,route))
  status['footballWeeklyStandings']={'status':'ready','latestWeek':'2026-01-05'}
  return json.dumps(status).encode()
 return mock_fetch(origin,route)
v.__globals__['fetch']=weekly_fetch
v(weekly_plan)
assert '/football-standings.html' in seen
for missing in weekly_names:
 bad=dict(weekly_plan,samples={k:h for k,h in weekly_plan['samples'].items() if k!=missing})
 must_fail(bad,weekly_fetch,'Missing required football weekly readback')
print('PASS football weekly release readback: direct page, index, latest shard and missing evidence rejection.')
