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
pages=('index.html','style.css','hub.css','sports-research.html','research-source-center.html','rallybook-systems.html','sports-home.html','sport-center.html','basketball-center.html','basketball-center.js')
assert set(pages)<=required
plan={'origin':'https://rallybook-sports.example.workers.dev','commit':'a'*40,'runId':'123','samples':{p:hashlib.sha256(p.encode()).hexdigest() for p in pages}}
seen=[]
def mock_fetch(origin,route):
 assert origin==plan['origin']
 p=route.split('?')[0];seen.append(p)
 if p=='/api/updates/status':
  return json.dumps({'commit':plan['commit'],'runId':'123','site':origin,'workRequired':False}).encode()
 return p.rsplit('/',1)[-1].encode()
v.__globals__['fetch']=mock_fetch
v(plan)
assert all('/'+p in seen for p in pages)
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

# Published queue accounting must fail closed without any provider requests.
import copy
validate=m['validate_basketball_queue']
queue={'schema':1,'sport':'basketball','basis':'eligible_retained_espn_summary_jobs_after_cooldown',
       'eligibleJobs':3,'maxSummaryAttempts':1,'summaryAttempts':1,
       'groups':[{'window':'historical','feed':'basketball/nba','new':2,'repair':1}]}
validate(queue)
validate({**queue,'eligibleJobs':0,'summaryAttempts':0,'groups':[]})
for changes in ({'eligibleJobs':4},{'eligibleJobs':True},{'summaryAttempts':2},{'summaryAttempts':-1},
                {'maxSummaryAttempts':True},{'schema':True},{'groups':[None]},
                {'groups':queue['groups']*2,'eligibleJobs':6},
                {'groups':[{'window':'historical','feed':'basketball/unknown','new':2,'repair':1}]},
                {'groups':[{'window':'recent','feed':[],'new':2,'repair':1}]},
                {'groups':[{'window':'recent','feed':'basketball/nba','new':-1,'repair':4}]}):
 try:validate({**copy.deepcopy(queue),**changes})
 except ValueError:pass
 else:raise AssertionError('Invalid basketball queue accepted: '+repr(changes))
print('PASS basketball published queue accounting, reviewed feed scope and attempt budget.')

# Old schema-1 reports and new window-aware reports both remain publishable.
selection={'date':'2026-12-01','window':'historical','feed':'basketball/nba','kind':'new'}
validate({**queue,'selected':selection})
window_queue={**queue,'selected':selection,'preferredWindow':'recent',
              'selectedWindow':'historical','windowFallback':True}
validate(window_queue)
validate({**window_queue,'preferredWindow':'historical','windowFallback':False})
validate({**window_queue,'eligibleJobs':0,'groups':[],'summaryAttempts':0,
          'selected':None,'selectedWindow':None,'windowFallback':False})
for changes in ({'selected':None},{'selected':{**selection,'feed':'basketball/wnba'}},
                {'selected':{**selection,'kind':'unknown'}},{'selected':{**selection,'date':'2026-02-30'}},
                {'selectedWindow':'recent'},{'windowFallback':False},{'windowFallback':1},
                {'preferredWindow':'unknown'}):
 try:validate({**window_queue,**changes})
 except ValueError:pass
 else:raise AssertionError('Invalid basketball window selection accepted: '+repr(changes))
print('PASS legacy and window-aware basketball recovery selection validation.')
