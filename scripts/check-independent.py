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
 for extra in ('dist/_rb-set-v1/tt-0.json','data/private.json','dist/secret.txt','dist/api/key.json','dist/rallybook-connect-r357.zip','dist/other.zip'):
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
plan={'origin':'https://rallybook-sports.example.workers.dev','commit':'a'*40,'runId':'123','samples':{p:hashlib.sha256(p.encode()).hexdigest() for p in (*pages,*basketball,'sports-center.html')}}
seen=[]
def mock_fetch(origin,route):
 assert origin==plan['origin']
 p=route.split('?')[0];seen.append(p)
 if p=='/api/updates/status':
  return json.dumps({'commit':plan['commit'],'runId':'123','site':origin,'workRequired':False}).encode()
 if p in ('/football-standings.html','/basketball-center.html'):return b'sports-center.html'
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
forward={'sports-daily/basketball/2027-01-07.json.gz','sports-detail/basketball/form/2027-01-07.json.gz'}
assert select(forward|{'sports-daily/basketball/2027-01-08.json.gz'},'2026-12-31')==forward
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

# A missing form is recoverable only from an exact identity and earlier,
# non-conflicting final results in the very same public release.
import gzip
recover=m['prior_form']
day='2026-12-20'
target={'provider':'Scores24','id':'f1','date':day,'aId':'14','bId':'21','a':'First','b':'Second',
        'start':'2026-12-19T18:00:00Z','aKey':'Scores24|football|||14','bKey':'Scores24|football|||21'}
prior={**target,'id':'old','checkedAt':'2026-12-19T17:00:00Z','source':'https://scores24.live/old','date':'2026-12-19','start':'2026-12-19T14:00:00Z',
       'status':'completed','score':[0,2],'winner':2,'bId':'22','bKey':'Scores24|football|||22'}
board={'sport':'football','date':day,'matches':[target]}
history={'sport':'football','lookup':{'f1':'f1'},'matches':[target,prior]}
assert recover('football',day,board,history,{})['f1']['records']==[[0,0,1],None]
assert not recover('football',day,board,history,{'f1':{}})
assert not recover('football',day,board,{**history,'lookup':{'f1':'other'}},{})
assert not recover('football',day,board,{**history,'matches':[target,prior,prior]},{})
for change in ({'checkedAt':None},{'checkedAt':target['start']},{'score':[2,0]},{'score':[None,2]},{'winner':None},{'status':'live'},
               {'sourceConflicts':True},{'date':day},{'start':'2026-12-19T18:05:00Z'}):
 assert not recover('football',day,board,{**history,'matches':[target,{**prior,**change}]},{})
for change in ({'aId':'22'},{'aKey':target['bKey']},{'provider':'Other'},{'kickoffConfirmed':False}):
 assert not recover('football',day,board,{**history,'matches':[{**target,**change},prior]}, {})
with tempfile.TemporaryDirectory() as folder:
 public=pathlib.Path(folder)
 name='sports-detail/football/form/'+day+'.json.gz'
 for path,doc in [(name,{'matches':{'keep':{'evidence':'retained'}},'checkedAt':'original'}),
                  ('sports-daily/football/'+day+'.json.gz',board),
                  ('sports-detail/football/history.json.gz',history)]:
  file=public/path
  file.parent.mkdir(exist_ok=True,parents=True)
  file.write_bytes(gzip.compress(json.dumps(doc).encode()))
 assert m['stage_prior_forms'](public,[day])=={name:{'fixtures':1,'sides':1}}
 restored=json.loads(gzip.decompress((public/name).read_bytes()))
 assert restored['checkedAt']=='original' and restored['matches']['keep']=={'evidence':'retained'}
 assert m['stage_prior_forms'](public,[day])=={}
print('PASS staged prior form, strict Bangkok cutoff, ordered identity, null sides and no overwrites')

# A new retained board and a new profile flow through the existing staging step.
import gzip
profiles=runpy.run_path('scripts/tennis_daily_profiles.py')
with tempfile.TemporaryDirectory() as d:
 root=pathlib.Path(d)
 def put(name,data):
  path=root/(name+'.json.gz')
  path.parent.mkdir(parents=True,exist_ok=True)
  path.write_bytes(gzip.compress(json.dumps(data).encode()))
 def person(slug,name):
  return {'url':'https://www.tennisexplorer.com/player/'+slug+'/','name':name}
 def board(day,a,b):
  put('live-tennis-daily/tennis/'+day,{'date':day,'matches':[{'a':a,'b':b}]})
 for path in ('careers/index','doubles-data/index','singles-data/women'):
  put(path,{'players':{}})
 put('ranking-bios',{})
 put('singles-data/men',{'players':[person('alpha','Alpha One'),person('twin','One Alpha')]})
 first,second='2026-12-21','2026-12-22'
 board(first,'One Alpha','A. Lee')
 build=lambda day:profiles['build'](root,day)
 before=build(first)
 assert before['byName']=={'alpha one':None}
 board(second,"René O’Neal / One Alpha",'New Person / Unverified Player')
 put('doubles-data/index',{'players':{'n':dict(person('new','Person New'),gender='men')}})
 week='2026-12-14'
 source='https://www.tennisexplorer.com/ranking/atp-men/?date='+week
 edition=dict(date=week,complete=True,source=source,gender='men',discipline='singles',
              players={person('oneal','')['url']:{'name':"O'Neal Rene"}})
 put('daily/rankings/'+week+'-men-singles',edition)
 after=build(second)
 assert after['version']!=before['version'] and after==build(second)
 assert after['byName']=={'alpha one':None,'new person':'new','oneal rene':'oneal'}
 assert after['weeks']=={'oneal':week} and after['byId']['new']=='men'
 put('daily/rankings/'+week+'-men-singles',dict(edition,complete=False))
 assert 'oneal rene' not in build(second)['byName']
print('PASS Tennis Daily roll forward, new profile, ambiguous name, complete archive and doubles members')


# Check both direct URLs and /api/data aliases after the real deployment.
archive={'members':42,'assets':2,'saved':40}
member='set-details/matches/tt-123.json.gz'
packed=dict(plan,setArchive=archive,samples={**plan['samples'],member:hashlib.sha256(member.encode()).hexdigest()})
def packed_fetch(origin,route):
 raw=mock_fetch(origin,route)
 if route.startswith('/api/updates/status'):
  return json.dumps({**json.loads(raw),'setArchive':archive}).encode()
 return raw
v.__globals__['fetch']=packed_fetch
v(packed)
assert '/'+member in seen and '/api/data/'+member in seen
must_fail(packed,mock_fetch,'Set archive inventory mismatch')
must_fail(dict(packed,samples=plan['samples']),packed_fetch,'Missing set archive readback')
must_fail(packed,lambda o,r:b'bad' if r.startswith('/'+member) else packed_fetch(o,r),'Direct set archive bytes differ')
print('PASS packed set archive release metadata and direct/API readback.')

# Block deployment if identities, offsets, or slice membership change.
import subprocess,sys
for script in ('test-daily-positions.py','test-league-feed-fi.py','test-league-verified.py','test-form-positions.py','test-racket-positions.py','test-seasons-main.py','test-desk.py','meeting-identity-test.py','test-season-packets.py'):
 subprocess.run([sys.executable,str(pathlib.Path(__file__).with_name(script))],check=True)

# Football directory projections and optional evidence must work offline.
tests=pathlib.Path(__file__).resolve().parents[1]/'tests'
for script in ('football-insights.py','football-profile-evidence.py','football-grounds.py','football-quality.py',
               'football-asa.py','football-absences.py','football-prior-positions.py','football-markets.py',
               'football-career-games.py','football-career-archive.py',
               'fc-match.cjs','fc-player-lab.cjs','fc-teams.cjs','fc-quality.cjs','football-season-matches.cjs'):
 subprocess.run([sys.executable if script.endswith('.py') else 'node',str(tests/script)],check=True)
