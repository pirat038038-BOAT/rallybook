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


# An oversized optional profile must not block verified daily sports updates.
# Verify the retained profile before activation and include its OLD hash in readback.
select=module['select_publication_plan'];hashes=module['publication_readback_hashes']
profile='career-high.json';daily='sports-daily/basketball/2026-11-28.json.gz'
profile_files={profile:new,daily:('c'*64,100,None)}
remote_manifest={'revision':'test','files':{profile:remote}}
calls=[]
def verified(*args):calls.append(args)
with tempfile.TemporaryDirectory() as tmp:
 result=select({},remote_manifest,profile_files,pathlib.Path(tmp),today=today,approved=False,verify=verified)
 assert [x[0] for x in result['changed']]==[daily]
 assert calls==[(profile,'a'*64,'test')]
 assert result['pendingProfileAssets'][0]['localBytes']==limit+1
 assert not result['pendingHistoricalAssets']
 assert hashes(profile_files,{daily},result)=={daily:'c'*64,profile:'a'*64}
 assert profile in profile_files
 for bad in [{'revision':'test','files':{}},{'revision':'test','files':{profile:{'sha256':'bad','size':100}}}]:
  try:select({},bad,profile_files,pathlib.Path(tmp),today=today,approved=False,verify=verified);raise AssertionError('Unsafe profile deferral')
  except RuntimeError as e:assert 'remote copy' in str(e)
 def broken(*args):raise RuntimeError('readback mismatch')
 try:select({},remote_manifest,profile_files,pathlib.Path(tmp),today=today,approved=False,verify=broken);raise AssertionError('Unverified profile retained')
 except RuntimeError as e:assert 'readback mismatch' in str(e)
 result=select({},remote_manifest,{profile:('b'*64,100,None),daily:('c'*64,100,None)},pathlib.Path(tmp),today=today,approved=False,verify=verified)
 assert not result['pendingProfileAssets'] and {x[0] for x in result['changed']}=={profile,daily}
print('PASS optional oversized profile deferral: verified prior bytes, strict rejection, daily sports independent, normal size resumes')


# Dashboard readback must cover the reader and all locally present assets.
dashboard=module['basketball_dashboard_readback']
assets=module['BASKETBALL_DASHBOARD_ASSETS']
inventory={p:('a'*64,100,None) for p in ('sports-daily.js',*assets)}
verified={p:v[0] for p,v in inventory.items()}
proof=dashboard(inventory,verified)
assert proof['allDashboardAssetsVerified'] and not proof['browserRenderingVerified']
assert set(proof['assetHashes'])==set(assets) and not proof['missingAssets']
for path in inventory:
 bad=dict(verified);bad[path]='b'*64
 try:dashboard(inventory,bad);raise AssertionError('Unverified dashboard asset accepted')
 except RuntimeError as e:assert 'not checksum verified' in str(e)
partial=dict(inventory);del partial[assets[0]]
proof=dashboard(partial,verified)
assert not proof['allDashboardAssetsVerified'] and proof['missingAssets']==[assets[0]]
print('PASS basketball dashboard checksum evidence: all present assets verified, missing assets explicit, no browser claim')

center_assets=module['BASKETBALL_CENTER_ASSETS']
center_readback=module['basketball_center_readback']
assert center_readback({}, {}) is None
center_files={path:('a'*64,100,None) for path in center_assets}
center_hashes={path:'a'*64 for path in center_assets}
assert center_readback(center_files,center_hashes)=={'assetHashes':center_hashes,'readbackVerified':True}
for path in center_assets:
 try:center_readback(center_files,{**center_hashes,path:'b'*64});raise AssertionError('Unverified Center asset accepted')
 except RuntimeError as e:assert 'Basketball Center' in str(e)
print('PASS Basketball Center recovery report and reader checksums')

# The compressed profile transport is byte-for-byte reversible and independently verified.
import gzip
with tempfile.TemporaryDirectory() as tmp:
 folder=pathlib.Path(tmp);source=folder/'career-high.json'
 raw=json.dumps({'players':{'women:1':{'name':'Test Player','records':{'singles':{'rank':12}}}},'padding':'x'*(limit+1)}).encode()
 source.write_bytes(raw);sha=hashlib.sha256(raw).hexdigest()
 original={profile:(sha,len(raw),source),daily:('c'*64,100,None)}
 pack=module['pack_profile_index']
 packed=pack(original,folder);name=module['PROFILE_GZIP']
 assert profile in packed and name not in original
 h,n,path=packed[name];assert n<limit and hashlib.sha256(path.read_bytes()).hexdigest()==h
 assert gzip.decompress(path.read_bytes())==raw
 compact=packed[module['PROFILE_DAILY']][2].read_bytes()
 assert json.loads(compact)['players']['women:1']['records']['singles']['rank']==12
 assert json.loads(compact)['transport']=='daily-career-high-v1' and b'padding' not in compact
 assert pack(original,folder)[name][0]==h
 packed_calls=[]
 result=select({},remote_manifest,packed,folder,today=today,approved=False,verify=lambda *args:packed_calls.append(args))
 assert packed_calls==[(profile,'a'*64,'test')]
 assert {x[0] for x in result['changed']}=={daily,name,module['PROFILE_DAILY']}
 assert hashes(packed,{daily,name},result)[name]==h
 # A first gzip publication can proceed even if no legacy raw profile exists.
 absent={'revision':'test','files':{}}
 result=select({},absent,packed,folder,today=today,approved=False,verify=lambda *args:None)
 assert {x[0] for x in result['changed']}=={daily,name,module['PROFILE_DAILY']}
 assert result['pendingProfileAssets'][0]['legacyState']=='not_verified'
 assert hashes(packed,{profile,daily,name},result)=={daily:'c'*64,name:h}
 # A modified gzip cannot stand in for the full source.
 bad=folder/'bad-profile.gz';bad.write_bytes(gzip.compress(b'{"players":{}}'))
 invalid={**packed,name:(hashlib.sha256(bad.read_bytes()).hexdigest(),bad.stat().st_size,bad)}
 try:select({},absent,invalid,folder,today=today,approved=False,verify=lambda *args:None);raise AssertionError('Mismatching profile gzip accepted')
 except RuntimeError as e:assert 'does not match source' in str(e)
print('PASS lossless profile gzip publication with retained or absent legacy bytes')

# An oversized gap report may use a verified lossless gzip even before
# a legacy JSON revision exists. Do not bypass any other asset size guard.
with tempfile.TemporaryDirectory() as tmp:
 folder=pathlib.Path(tmp);gap=module['GAP_REPORT'];gz=module['GAP_GZIP'];source=folder/gap
 raw=json.dumps({'gapRows':1,'rows':[{'name':'Test','padding':'x'*(limit+1)}]}).encode()
 source.write_bytes(raw)
 original={gap:(hashlib.sha256(raw).hexdigest(),len(raw),source),daily:('c'*64,100,None)}
 packed=module['pack_gap_report'](original,folder)
 assert gzip.decompress(packed[gz][2].read_bytes())==raw
 calls=[]
 for manifest,expected in [({'revision':'test','files':{}},'not_verified'),({'revision':'test','files':{gap:remote}},'retained_verified')]:
  result=select({},manifest,packed,folder,today=today,approved=False,verify=lambda *args:calls.append(args))
  assert {x[0] for x in result['changed']}=={daily,gz}
  assert result['pendingGapAssets'][0]['legacyState']==expected
  h=hashes(packed,{gap,daily,gz},result)
  assert h[gz]==packed[gz][0] and h[daily]=='c'*64
  if expected=='retained_verified':assert h[gap]=='a'*64
  else:assert gap not in h
 assert calls==[(gap,'a'*64,'test')]
 try:select({}, {'revision':'test','files':{}},original,folder,today=today,approved=False,verify=verified);raise AssertionError('Missing gzip accepted')
 except RuntimeError as e:assert 'gzip transport' in str(e)
 packed[gz][2].write_bytes(gzip.compress(b'wrong'))
 try:select({}, {'revision':'test','files':{}},packed,folder,today=today,approved=False,verify=verified);raise AssertionError('Mismatched gzip accepted')
 except RuntimeError as e:assert 'does not match source' in str(e)
 try:select({}, {'revision':'test','files':{}},{daily:('c'*64,limit+1,None)},folder,today=today,approved=False,verify=verified);raise AssertionError('Daily oversize bypassed')
 except RuntimeError as e:assert 'Asset exceeds safe batch size' in str(e)
print('PASS oversized optional gap report: reversible gzip, no legacy required, retained hash, strict mismatch and daily guard')

# Publication provenance must match the current collection, not a stale receipt.
import datetime as proof_dt
proof_check=module['verified_tennis_source_proof']
proof_now=proof_dt.datetime.fromisoformat('2026-12-15T10:40:00+07:00')
proof_stamp='2026-12-15T10:33:17+07:00'
proof_index={'lastSuccessAt':proof_stamp,'verifiedThrough':'2026-12-15'}
proof_report={'startedAt':proof_stamp,'freshMatches':12,'sourceFailures':[],
              'sourcePages':[{'sourceDate':'2026-12-15','matches':9}]}
proof_attempt={'startedAt':proof_stamp,'finishedAt':'2026-12-15T10:34:00+07:00',
               'status':'updated','freshMatches':12}
assert proof_check(proof_index,proof_report,proof_attempt,proof_now)['freshMatches']==12
assert proof_check(proof_index,proof_report,dict(proof_attempt,status='partial'),proof_now)['verifiedThrough']=='2026-12-15'
for i,r,a in [
 (dict(proof_index,verifiedThrough='2026-12-14'),proof_report,proof_attempt),
 (dict(proof_index,lastSuccessAt='2026-12-15T10:00:00+07:00'),proof_report,proof_attempt),
 (proof_index,dict(proof_report,startedAt='other'),proof_attempt),
 (proof_index,dict(proof_report,freshMatches=True),proof_attempt),
 (proof_index,dict(proof_report,sourcePages=[]),proof_attempt),
 (proof_index,dict(proof_report,sourcePages=[{'sourceDate':'2026-12-15','matches':True}]),proof_attempt),
 (proof_index,proof_report,dict(proof_attempt,status='failed')),
 (proof_index,proof_report,dict(proof_attempt,freshMatches=11)),
 (proof_index,proof_report,dict(proof_attempt,finishedAt='2026-12-15T11:00:00+07:00')),
 (proof_index,proof_report,dict(proof_attempt,finishedAt='2026-12-15T10:34:00')),
]:
 try:proof_check(i,r,a,proof_now)
 except RuntimeError:pass
 else:raise AssertionError('Invalid tennis publication proof accepted')
print('PASS: tennis source proof rejects ten invalid publication scenarios')

# Football registry and its real reader are paired, including unchanged assets.
with tempfile.TemporaryDirectory() as tmp:
 folder=pathlib.Path(tmp)
 master,reader=module['FOOTBALL_MASTER'],module['FOOTBALL_MASTER_READER']
 master_bytes=gzip.compress(json.dumps({'sport':'football','version':'12.0',
    'totals':{'verifiedEspnNative':1},'leagues':[{'leagueId':'ESPN|soccer/eng.1'}]}).encode(),mtime=0)
 files={}
 for field,raw in ((master,master_bytes),(reader,b'football reader')):
  file=folder/pathlib.Path(field).name
  file.write_bytes(raw)
  files[field]=(hashlib.sha256(raw).hexdigest(),len(raw),file)
 verify_master=module['football_master_readback']
 hashes={k:v[0] for k,v in files.items()}
 assert verify_master({},hashes) is None
 proof=verify_master(files,hashes)
 assert proof['verifiedEspnNative']==1 and proof['sha256']==hashes[master] and proof['readbackVerified']
 try:
  verify_master(files,{**hashes,reader:'wrong'})
  raise AssertionError('Mismatched Football reader accepted')
 except RuntimeError as exc:
  assert 'checksum' in str(exc)
print('PASS: Football league master and reader must both be checksum verified')
