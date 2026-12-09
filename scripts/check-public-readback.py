"""A transient readback failure must retry; wrong bytes or missing data must fail."""
import hashlib,io,runpy,urllib.error
from unittest.mock import patch
module=runpy.run_path('scripts/publish-github-data.py');verify=module['verify_asset'];expected=hashlib.sha256(b'checked').hexdigest()
class Reply(io.BytesIO):
 def __enter__(self):return self
 def __exit__(self,*args):self.close()
error=lambda code:urllib.error.HTTPError('https://example.invalid',code,'temporary',{},None)
with patch('urllib.request.urlopen',side_effect=[error(503),error(429),Reply(b'checked')]) as request,patch('time.sleep') as wait:
 assert verify('daily/index.json',expected,'test')=='daily/index.json'
 assert request.call_count==3 and wait.call_count==2
 assert '/api/data/daily/index.json' in request.call_args.args[0].full_url
with patch('urllib.request.urlopen',return_value=Reply(b'wrong')),patch('time.sleep') as wait:
 try:verify('daily/index.json',expected,'test');raise AssertionError('Wrong data accepted')
 except RuntimeError as e:assert 'bytes differ' in str(e)
 assert not wait.called
with patch('urllib.request.urlopen',side_effect=error(404)) as request,patch('time.sleep'):
 try:verify('daily/index.json',expected,'test');raise AssertionError('Missing data accepted')
 except RuntimeError as e:assert 'HTTP 404' in str(e)
 assert request.call_count==1
with patch('urllib.request.urlopen',side_effect=error(503)) as request,patch('time.sleep'):
 try:verify('daily/index.json',expected,'test');raise AssertionError('Unbounded retry')
 except RuntimeError as e:assert 'HTTP 503' in str(e)
 assert request.call_count==6
print('Public readback: retries temporary 503/429, preserves strict hashes, fails 404 immediately, stops after bounded retries.')

# Pending native HTML must never enter the static data uploader or stop updates.
plan=module['publication_plan']
base={'index.html':{'sha256':'old'},'daily.js':{'sha256':'old'},'stable.json':{'sha256':'same'}}
files={'index.html':('new',100,None),'daily.js':('new',100,None),'stable.json':('same',10,None),'new-page.html':('new',100,None),'sports-daily/index.json':('new',200,None)}
changed,pending=plan(base,{},files)
assert pending==['index.html','new-page.html']
assert {x[0] for x in changed}=={'daily.js','sports-daily/index.json'}
changed,pending=plan(base,{'index.html':{'sha256':'new'},'daily.js':{'sha256':'new'}},files)
assert pending==['new-page.html'] and [x[0] for x in changed]==['sports-daily/index.json']
try:plan({}, {}, {'huge.json':('new',6*1024*1024+1,None)});raise AssertionError('Oversize data accepted')
except RuntimeError as e:assert 'safe batch size' in str(e)
print('Publication plan: pending HTML isolated, no HTML upload, independent data and JS, matching remote hashes and size guard.')

# The safe-size limit remains strict. Only older archives with a manifest
# entry for a valid, already-published copy can be explicitly deferred.
today='2026-11-28'
old='odds-history/tennis/2026-11-27.json.gz'
current='odds-history/tennis/2026-11-28.json.gz'
future='odds-history/tennis/2026-11-29.json.gz'
limit=6*1024*1024
remote={'sha256':'a'*64,'size':limit-1}
new=('b'*64,limit+1,None)
pending=[]
changed,html=plan({}, {old:remote}, {old:new,current:('c'*64,100,None)}, today=today,deferred=pending)
assert [x[0] for x in changed]==[current] and not html
assert pending==[{'path':old,'localSha256':'b'*64,'localBytes':limit+1,'retainedSha256':'a'*64,'retainedBytes':limit-1}]
for path,manifest,baseline in [
 (current,{current:remote},{}),(future,{future:remote},{}),
 (old,{},{}),(old,{}, {old:remote}),
 (old,{old:{'sha256':'bad','size':100}},{}),
 (old,{old:{'sha256':'a'*64,'size':limit+1}},{}),
 ('odds-history/tennis/2026-11-99.json.gz',{'odds-history/tennis/2026-11-99.json.gz':remote},{}),
 ('unrelated.json',{'unrelated.json':remote},{}),
]:
 rejected=[]
 try:plan(baseline,manifest,{path:new},today=today,deferred=rejected);raise AssertionError('Unsafe deferral: '+path)
 except RuntimeError as e:assert 'safe batch size' in str(e)
 assert not rejected
pending=[]
changed,_=plan({}, {old:remote}, {old:('a'*64,limit-1,None)},today=today,deferred=pending)
assert not changed and not pending
print('Historical deferral: existing remote checksum required; current, future, missing, corrupt and unrelated assets fail closed.')

# The separate football board must have both its data and JS verified.
import json,pathlib,tempfile
check=module['sportapi_board_readback']
assert check({}, {}, today) is None
with tempfile.TemporaryDirectory() as tmp:
 board=pathlib.Path(tmp)/'board.json'
 board.write_text(json.dumps({'provider':'SportAPI.ai','enabled':True,'checkedAt':'2026-11-28T00:00:00Z','days':{today:{'window':'partial','matches':[{}]}}}))
 p='sportapi-ai-football-board.json';js='sports-daily.js'
 f={p:('board-hash',100,board),js:('reader-hash',100,None)}
 h={p:'board-hash',js:'reader-hash'}
 proof=check(f,h,today)
 assert proof['assetReadbackVerified'] and proof['matches']==1 and proof['window']=='partial'
 for bad in [{p:'board-hash'},{**h,js:'wrong'},{**h,p:'wrong'}]:
  try:check(f,bad,today);raise AssertionError('Unverified source board accepted')
  except RuntimeError as e:assert 'not checksum verified' in str(e)
 board.write_text(json.dumps({'provider':'SportAPI.ai','enabled':False,'days':{}}))
 proof=check(f,h,today)
 assert not proof['enabled'] and proof['matches']==0
print('SportAPI.ai board readback: verify both assets, report disabled/partial states separately from canonical totals.')

with tempfile.TemporaryDirectory() as tmp:
 board=pathlib.Path(tmp)/'board.json'
 stamp='2026-11-28T00:00:00Z'
 team={'rank':1,'points':0,'wins':0,'draws':0,'losses':0}
 pair={'season':'2026/27','checkedAt':stamp,'a':team,'b':dict(team,rank=2)}
 rows=[{'status':'scheduled','standings':pair},{'status':'live'},{'status':'completed','standings':pair}]
 board.write_text(json.dumps({'provider':'SportAPI.ai','enabled':True,'checkedAt':stamp,'days':{today:{'window':'complete','matches':rows}}}))
 p='sportapi-ai-football-board.json';js='sports-daily.js'
 proof=check({p:('b',100,board),js:('j',100,None)},{p:'b',js:'j'},today)
 assert proof['activeMatches']==2 and proof['standingsCompleteMatches']==1
 assert proof['standingsMissingMatches']==1 and proof['standingsCoveragePct']==50
 assert proof['dates'][today]['standingsCoveragePct']==50
print('SportAPI.ai standings readback coverage: active denominator, complete pairs, separate source scope.')

# Shared daily reader verification is independent of optional SportAPI.ai files.
layout=module['sports_daily_layout_readback']
with tempfile.TemporaryDirectory() as tmp:
 reader=pathlib.Path(tmp)/'sports-daily.js'
 reader.write_text("shown.length?table(shown,sport):;u.searchParams.delete('view');async function start(){syncContinuousDailyShell(document);",encoding='utf-8')
 p='sports-daily.js'
 sha=hashlib.sha256(reader.read_bytes()).hexdigest()
 files={p:(sha,reader.stat().st_size,reader)}
 proof=layout(files,{p:sha},['sports.html'])
 assert proof['assetReadbackVerified'] and proof['continuousTableCodePresent']
 assert proof['legacyShellAdapterPresent'] and proof['nativeHtmlPending']
 assert not proof['browserRenderingVerified']
 for hashes in ({},{p:'wrong'}):
  try:layout(files,hashes,[]);raise AssertionError('Unverified reader accepted')
  except RuntimeError as e:assert 'not checksum verified' in str(e)
 reader.write_text('grouped(shown,sport)',encoding='utf-8')
 sha=hashlib.sha256(reader.read_bytes()).hexdigest()
 proof=layout({p:(sha,reader.stat().st_size,reader)},{p:sha},[])
 assert not proof['continuousTableCodePresent'] and not proof['legacyShellAdapterPresent']
 assert not proof['nativeHtmlPending']
print('PASS daily table reader checksum evidence, stale reader detection and native shell distinction')


# Verify football detail assets even when unchanged in a publication.
import gzip
with tempfile.TemporaryDirectory() as tmp:
 root=pathlib.Path(tmp);files={};hashes={}
 day='2026-12-09';mid='espn-football-42'
 row={'id':mid,'date':day,'aId':'11','bId':'22','start':'2026-12-09T11:00:00Z'}
 board=f'sports-daily/football/{day}.json.gz'
 history='sports-detail/football/history.json.gz'
 form=f'sports-detail/football/form/{day}.json.gz'
 def store(p,obj):
  path=root/p;path.parent.mkdir(parents=True,exist_ok=True)
  raw=gzip.compress(json.dumps(obj).encode()) if p.endswith('.gz') else obj.encode()
  path.write_bytes(raw);sha=hashlib.sha256(raw).hexdigest();files[p]=(sha,len(raw),path);hashes[p]=sha
 store(board,{'sport':'football','date':day,'matches':[row]})
 store(history,{'sport':'football','lookup':{mid:mid}})
 store(form,{'matches':{mid:{'ids':['11','22'],'start':row['start']}}})
 store('football.js','reader');store('odds-history.js','history reader')
 verify=module['football_detail_readback']
 proof=verify(files,hashes,day)
 assert proof['structuralConsistencyVerified'] and proof['assetReadbackVerified'] and not proof['browserRenderingVerified']
 assert set(proof['assetHashes'])==module['football_required_assets'](day)|{board}
 for asset in proof['assetHashes']:
  try:verify(files,{**hashes,asset:'wrong'},day);raise AssertionError('Unchecked football asset accepted')
  except RuntimeError as e:assert 'not checksum verified' in str(e)
 store(form,{'matches':{mid:{'ids':['22','11'],'start':row['start']}}})
 assert not verify(files,hashes,day)['structuralConsistencyVerified']
 store(history,{'sport':'football','lookup':{}})
 assert verify(files,hashes,day)['detailLookupPresent']==0
print('PASS football production detail assets: strict checksum verification and structural evidence separated from browser rendering.')
