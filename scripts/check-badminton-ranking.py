"""Offline regression for dated ranking evidence, identity and no future leakage."""
import pathlib,runpy,tempfile
R=runpy.run_path(str(pathlib.Path(__file__).with_name('badminton-ranking.py')))
key='Scores24|badminton|men|singles|1';other='Scores24|badminton|men|singles|2'
base=dict(publishedDate='2026-11-10',discipline='MS',bwfId='100',participantKey=key,rank='25',points='40000',source='https://example.invalid/test-fixture')
later=dict(base,publishedDate='2026-11-17',rank=20)
rows=R['combine']([base,later,base]);assert len(rows)==2
idx=R['rank_index'](rows)
assert R['as_of'](idx,key,'MS','2026-11-17')['rank']==25
assert R['as_of'](idx,key,'MS','2026-11-18')['rank']==20
assert R['as_of'](idx,key,'MS','2026-11-10') is None
assert R['as_of'](idx,key,'MS','2026-12-02') is None
assert R['as_of'](idx,key,'WS','2026-11-18') is None
assert R['as_of'](idx,other,'MS','2026-11-18') is None
r=R['match_ranks'](idx,dict(aKey=key,bKey=other,discipline='singles',gender='men',date='2026-11-18'))
assert r[0]['rank']==20 and r[1] is None
assert R['match_discipline'](dict(discipline='doubles',gender='mixed'))=='XD'
assert R['match_discipline'](dict(discipline='doubles',gender='')) is None
for bad in [dict(base,rank=0),dict(base,discipline='XX'),dict(base,publishedDate='2026-02-30'),dict(base,source='http://example.invalid')]:
 try:R['combine']([bad])
 except ValueError:pass
 else:raise AssertionError('Invalid snapshot accepted')
for bad in [dict(base,rank=26),dict(base,bwfId='200',publishedDate='2026-11-17')]:
 try:R['combine']([base,bad])
 except ValueError:pass
 else:raise AssertionError('Conflicting snapshot accepted')
with tempfile.TemporaryDirectory() as d:assert R['read'](pathlib.Path(d)/'missing.json')==[]
print('PASS: BWF identity, dated snapshots, stale cutoff and category separation')

assert R['combine']([dict(base,participantKey=''),later])[0]['participantKey']==key
assert len(R['combine']([dict(base,participantKey=''),base]))==1
try:R['combine']([base,dict(later,participantKey=other)])
except ValueError:pass
else:raise AssertionError('Multiple archive identities for one BWF ID')
print('PASS: later verified binding and identity collision protection')

# Automatic ingestion of authorized BWF exports, date and pair identity validation.
import datetime as dt,json
with tempfile.TemporaryDirectory() as tmp:
 p=pathlib.Path(tmp);inbox=p/'inbox';inbox.mkdir();store=p/'store.json'
 today=dt.date(2026,11,30)
 item=dict(base,source='https://bwfbadminton.com/rankings/')
 f=inbox/'ranking.json'
 f.write_text(json.dumps({'schema':1,'authorized':True,'rows':[item,later|{'source':item['source']}]}))
 rows,health=R['ingest_exports'](today,inbox,store)
 assert len(rows)==2 and health['newObservations']==2 and store.exists()
 assert R['ingest_exports'](today,inbox,store)[1]['newObservations']==0
 (inbox/'invalid.json').write_text(json.dumps({'schema':1,'authorized':True,'rows':[dict(item,publishedDate='2026-12-01')]}))
 rows,health=R['ingest_exports'](today,inbox,store)
 assert len(rows)==2 and health['status']=='partial'
 root='AiScore|badminton|men|singles|9'
 assert R['as_of'](R['canonical_rank_index'](rows,{key:root}),root,'MS','2026-11-18')['rank']==20
 conflict=dict(item,bwfId='101',participantKey=other)
 assert not R['canonical_rank_index'](rows+[conflict],{key:root,other:root})
 (inbox/'invalid.json').write_text(json.dumps({'schema':1,'authorized':True,'rows':[dict(item,source='https://bwfbadminton.com/rankings/?api_key=secret')]}))
 assert R['ingest_exports'](today,inbox,store)[1]['status']=='partial'
Q=runpy.run_path(str(pathlib.Path(__file__).with_name('badminton-data-quality.py')))
fixture={'status':'scheduled','a':'A','b':'B','date':'2026-11-30','prices':[None,None]}
g={r['column']:r for r in Q['column_gaps']([fixture],'2026-11-30T22:00:00+07:00')}
assert g['score']['eligible']==0 and g['gameScores']['eligible']==0
assert g['rankA']['missing']==1 and g['priceA']['missing']==1
assert g['participantA']['missing']==0
print('PASS: approved rank ingestion, aliases, missing-column denominators and no future ranking leakage')

# Coverage cannot claim current ranks just because historical observations exist.
health=R['ranking_health']([base,later],dt.date(2026,11,30))
assert health['MS']['latest']=='2026-11-17' and health['MS']['status']=='observed' and health['MS']['ageDays']==13
assert health['WS']['status']=='missing' and health['WS']['participants']==0
assert R['ranking_health']([base,later],dt.date(2026,12,3))['MS']['status']=='stale'
assert g['rankPointsA']['missing']==1 and g['rankPointsB']['missing']==1
ranked=dict(fixture,bwfRanks=[{'rank':1,'points':0}, {'rank':2,'points':None}])
g2={r['column']:r for r in Q['column_gaps']([ranked],'2026-11-30T22:00:00+07:00')}
assert g2['rankA']['missing']==0 and g2['rankPointsA']['missing']==0 and g2['rankPointsB']['missing']==1
print('PASS: ranking age, points coverage and unconfigured categories')

# Daily rank projection binds the exact ordered match and does not fabricate ranks.
p_row={'id':'daily-1','provider':'Scores24','date':'2026-11-18','start':'2026-11-18T09:00:00+07:00','gender':'men','discipline':'singles','aId':'1','bId':'2'}
mapping={key:key,other:other}
projection=R['daily_projection']([p_row],idx,mapping,dt.date(2026,11,18))
assert projection[p_row['date']]['daily-1']['ranks'][0]['rank']==20
assert projection[p_row['date']]['daily-1']['ranks'][1] is None
assert projection[p_row['date']]['daily-1']['binding']['start']==p_row['start']
assert R['daily_projection']([dict(p_row,sourceConflicts=True)],idx,mapping,dt.date(2026,11,18))=={}
assert R['daily_projection']([dict(p_row,date='2026-12-10')],idx,mapping,dt.date(2026,11,18))=={}
print('PASS: daily ranking identity binding and no future/stale observations')

# Historical detail and daily projection share the same publication cutoff.
future=dict(later,publishedDate='2026-12-01',rank=1)
safe_idx=R['canonical_rank_index']([base,later,future],mapping,dt.date(2026,11,30))
future_match=dict(aKey=key,bKey=other,gender='men',discipline='singles',date='2026-12-02')
assert R['match_ranks'](safe_idx,future_match,dt.date(2026,11,30))==[None,None]
assert R['match_ranks'](idx,dict(future_match,date='2026-11-18',sourceConflicts=True))==[None,None]
assert R['daily_projection']([dict(p_row,aId=1,bId='1')],idx,mapping,dt.date(2026,11,18))=={}
print('PASS: future publication cutoff and invalid duplicate side ID protection')

# Corrupt ranking input must not stop the other sports' hourly detail build.
with tempfile.TemporaryDirectory() as tmp:
 p=pathlib.Path(tmp)/'archive.json';p.write_text('{broken')
 before=p.read_bytes();rows,health=R['ingest_exports'](dt.date(2026,12,1),p.parent/'inbox',p)
 assert rows==[] and health['status']=='failed' and health['storedObservations'] is None
 assert p.read_bytes()==before
assert R['daily_projection']([dict(p_row,date='not-a-date')],idx,mapping,dt.date(2026,11,18))=={}
assert R['daily_projection']([dict(p_row,supplemental=True)],idx,mapping,dt.date(2026,11,18))=={}
print('PASS: corrupt archive isolation, invalid date and source-only fixture rejection')


# Manual CSV imports must not bypass the approved inbox evidence rules.
import csv,subprocess,sys
approved=dict(base,source='https://bwfbadminton.com/rankings/')
pair=dict(approved,discipline='XD',bwfId='200+100',participantKey='Scores24|badminton|mixed|doubles|9')
assert R['approved_observation'](pair,dt.date(2026,11,30))['bwfId']=='100+200'
for bad in (dict(approved,source='https://example.invalid/'),
            dict(approved,source='https://bwfbadminton.com/rankings/?key=fake'),
            dict(approved,publishedDate='9999-01-01'),
            dict(approved,bwfId='100+200'),
            dict(pair,bwfId='100+100'),
            dict(pair,participantKey=key)):
 try:R['approved_observation'](bad,dt.date(2026,11,30))
 except ValueError:pass
 else:raise AssertionError('Invalid approved observation accepted')
with tempfile.TemporaryDirectory() as tmp:
 p=pathlib.Path(tmp);source=p/'rank.csv';store=p/'store.json'
 def write_csv(rows):
  with source.open('w',encoding='utf-8',newline='') as stream:
   writer=csv.DictWriter(stream,fieldnames=list(approved))
   writer.writeheader();writer.writerows(rows)
 command=[sys.executable,str(pathlib.Path(__file__).with_name('badminton-ranking.py')),str(source),'--output',str(store)]
 write_csv([approved,pair])
 assert subprocess.run(command,capture_output=True).returncode!=0 and not store.exists()
 command.append('--authorized')
 check=subprocess.run(command+['--preflight'],check=True,capture_output=True,text=True)
 assert json.loads(check.stdout)['incomingObservations']==2 and not store.exists()
 subprocess.run(command,check=True,capture_output=True)
 assert len(R['read'](store))==2
 assert any(row['bwfId']=='100+200' for row in R['read'](store))
 before=store.read_bytes()
 write_csv([dict(approved,publishedDate='2026-11-11'),dict(approved,source='https://example.invalid/')])
 assert subprocess.run(command,capture_output=True).returncode!=0
 assert store.read_bytes()==before
print('PASS: manual ranking CSV validation, canonical doubles IDs and atomic rejection')


# Future observations must not hide the most recent eligible actual publication.
recent=dict(base,publishedDate='2026-11-25',rank=18)
future=dict(base,publishedDate='2026-12-01',rank=1)
mixed_idx=R['rank_index']([recent,future])
cutoff=dt.date(2026,11,30)
fixture=dict(aKey=key,bKey=other,gender='men',discipline='singles',date='2026-12-02')
ranks=R['match_ranks'](mixed_idx,fixture,cutoff)
assert ranks[0]['rank']==18 and ranks[0]['ageDays']==7 and ranks[1] is None
assert R['match_ranks'](mixed_idx,dict(fixture,date='2026-12-09'),cutoff)[0]['ageDays']==14
assert R['match_ranks'](mixed_idx,dict(fixture,date='2026-12-10'),cutoff)==[None,None]
assert R['match_ranks'](mixed_idx,dict(fixture,bKey=key),cutoff)==[None,None]
for day in (None,'2026-02-30','not-a-date'):
 assert R['match_ranks'](mixed_idx,dict(fixture,date=day),cutoff)==[None,None]
assert R['match_ranks'](mixed_idx,{k:v for k,v in fixture.items() if k!='date'},cutoff)==[None,None]
assert R['as_of']({('MS',key):[recent,base]},key,'MS','2026-11-30')['rank']==18
projected=dict(p_row,date='2026-12-02',start='2026-12-02T09:00:00+07:00')
assert R['daily_projection']([projected],mixed_idx,mapping,cutoff)['2026-12-02']['daily-1']['ranks']==ranks
print('PASS: shared ranking cutoff, actual fixture age, invalid dates and duplicate identities')

# Conflicting daily identities cannot overwrite or resurrect an older
# projection, even when the conflicting row has no usable rank itself.
for bad in (dict(p_row,start='2026-11-18T10:00:00+07:00'),
            dict(p_row,aId='3'),dict(p_row,sourceConflicts=True),
            dict(p_row,supplemental=True),
            dict(p_row,date='2026-11-19',start='2026-11-19T09:00:00+07:00')):
 for pair in ([p_row,bad],[bad,p_row]):
  assert R['daily_projection'](pair,idx,mapping,dt.date(2026,11,18))=={}
 independent=dict(p_row,id='independent')
 assert set(R['daily_projection']([p_row,bad,independent],idx,mapping,dt.date(2026,11,18))['2026-11-18'])=={'independent'}
assert R['daily_projection']([p_row,p_row],idx,mapping,dt.date(2026,11,18))==projection
for invalid_start in ('2026-11-18T09:00:00','2026-11-17T16:59:00Z','invalid',None):
 assert R['daily_projection']([dict(p_row,start=invalid_start)],idx,mapping,dt.date(2026,11,18))=={}
assert R['daily_projection']([dict(p_row,start='2026-11-17T17:00:00Z')],idx,mapping,dt.date(2026,11,18))
assert R['daily_projection']([dict(p_row,aId=True)],idx,mapping,dt.date(2026,11,18))=={}
print('PASS: duplicate ranking projection quarantine, independent fixtures and Bangkok midnight boundaries')

# Integration regression: exercise the actual daily archive loading loop
# from the detail builder. Same-day duplicate IDs must reach projection
# validation rather than being silently overwritten by its lookup map.
import ast
builder=pathlib.Path(__file__).with_name('build-sports-details.py')
tree=ast.parse(builder.read_text())
build=next(n for n in tree.body if isinstance(n,ast.FunctionDef) and n.name=='build')
sport_loop=next(n for n in build.body if isinstance(n,ast.For) and isinstance(n.target,ast.Name) and n.target.id=='sport')
archive_loop=next(n for n in sport_loop.body if isinstance(n,ast.For) and isinstance(n.target,ast.Name) and n.target.id=='p')
load_code=compile(ast.Module(body=[archive_loop],type_ignores=[]),str(builder),'exec')
for conflict in (dict(p_row,aId='3'),dict(p_row,start='2026-11-18T10:00:00+07:00')):
 env={'sport':'badminton','daily_paths':[pathlib.Path('2026-11-18.json.gz')],
      'read':lambda p:{'matches':[p_row,conflict]},'rows':[],'daily_ids':set(),'daily_rows':{},'raw_bad_daily':[]}
 exec(load_code,env)
 assert len(env['daily_rows'])==1 and len(env['raw_bad_daily'])==2
 assert R['daily_projection'](env['raw_bad_daily'],idx,mapping,dt.date(2026,11,18))=={}
env={'sport':'badminton','daily_paths':[pathlib.Path('2026-11-19.json.gz')],
     'read':lambda p:{'matches':[p_row]},'rows':[],'daily_ids':set(),'daily_rows':{},'raw_bad_daily':[]}
exec(load_code,env)
assert env['raw_bad_daily'][0]['sourceConflicts'] is True
assert not R['daily_projection'](env['raw_bad_daily'],idx,mapping,dt.date(2026,11,18))
assert "ranks['daily_projection'](raw_bad_daily," in builder.read_text()
print('PASS: raw daily archive observations reach ranking projection before duplicate collapse')

# Authorized source export preparation does not touch the ranking store.
with tempfile.TemporaryDirectory() as tmp:
 p=pathlib.Path(tmp);src=p/'official.csv';folder=p/'inbox';store=p/'store.json'
 sample=[dict(approved,discipline=d,bwfId='200+100' if d in ('MD','WD','XD') else '100',participantKey='',publishedDate='2026-11-24') for d in ('MS','WS','MD','WD','XD')]
 def write_week_rows(items):
  with src.open('w',encoding='utf-8',newline='') as f:
   writer=csv.DictWriter(f,fieldnames=list(approved));writer.writeheader();writer.writerows(items)
 write_week_rows(sample)
 for auth in (False,None,'true'):
  try:R['weekly_export']([src],dt.date(2026,11,30),auth)
  except ValueError:pass
  else:raise AssertionError('Unapproved export accepted')
 payload=R['weekly_export']([src],dt.date(2026,11,30),True)
 assert len(payload['rows'])==5 and not store.exists()
 target=R['write_weekly_export'](payload,folder)
 assert target.name=='bwf-weekly-2026-11-24.json'
 assert R['write_weekly_export'](payload,folder)==target
 stored,report=R['ingest_exports'](dt.date(2026,11,30),folder,store)
 assert len(stored)==5 and report['acceptedFiles']==1
 before=target.read_bytes()
 write_week_rows([dict(r,rank=99) for r in sample])
 try:R['write_weekly_export'](R['weekly_export']([src],dt.date(2026,11,30),True),folder)
 except ValueError:pass
 else:raise AssertionError('Existing export overwritten')
 assert target.read_bytes()==before
 for invalid in (sample[:-1],sample[:-1]+[dict(sample[-1],publishedDate='2026-11-25')],sample[:-1]+[dict(sample[-1],source='https://example.invalid/')]):
  write_week_rows(invalid)
  try:R['weekly_export']([src],dt.date(2026,11,30),True)
  except ValueError:pass
  else:raise AssertionError('Incomplete or unsupported weekly input accepted')
print('PASS: authorized five-category export preparation, idempotent inbox and existing ingestion')

with tempfile.TemporaryDirectory() as tmp:
 p=pathlib.Path(tmp);src=p/'official.csv';store=p/'store.json';inbox=p/'inbox';inbox.mkdir()
 def write(rows):
  with src.open('w',encoding='utf-8',newline='') as f:
   w=csv.DictWriter(f,fieldnames=list(approved));w.writeheader();w.writerows(rows)
 write(sample)
 report=R['preflight']([src],dt.date(2026,11,30),True,True,store)
 assert report['weeklyFiveCategories'] and report['newObservations']==5 and not store.exists()
 assert all(v==1 for v in report['categories'].values())
 target=R['write_weekly_export'](R['weekly_export']([src],dt.date(2026,11,30),True),inbox)
 R['ingest_exports'](dt.date(2026,11,30),inbox,store)
 before=store.read_bytes();assert R['preflight']([src],dt.date(2026,11,30),True,True,store)['newObservations']==0
 write([dict(r,rank=99) for r in sample])
 try:R['preflight']([src],dt.date(2026,11,30),True,True,store)
 except ValueError:pass
 else:raise AssertionError('Preflight ignored conflicts')
 assert store.read_bytes()==before
 write([])
 try:R['preflight']([src],dt.date(2026,11,30),True,False,store)
 except ValueError:pass
 else:raise AssertionError('Empty CSV accepted')
 (inbox/'empty.json').write_text(json.dumps({'schema':1,'authorized':True,'rows':[]}))
 _,health=R['ingest_exports'](dt.date(2026,11,30),inbox,store)
 assert health['status']=='partial' and health['acceptedFiles']==1 and R['read'](store)==json.loads(before)['rows']
print('PASS: authorized non-writing preflight, weekly counts, existing conflict check, empty-input rejection')

with tempfile.TemporaryDirectory() as tmp:
 p=pathlib.Path(tmp);src=p/'history.csv';store=p/'store.json';review=p/'review'
 def write_history(rows):
  with src.open('w',encoding='utf-8',newline='') as f:
   writer=csv.DictWriter(f,fieldnames=list(approved));writer.writeheader();writer.writerows(rows)
 two=sample+[dict(r,publishedDate='2026-11-10') for r in sample]
 write_history(two)
 for flag in (False,None):
  try:R['history_exports']([src],dt.date(2026,11,30),flag,store)
  except ValueError:pass
  else:raise AssertionError('Unauthorized history')
 batch=R['history_exports']([src],dt.date(2026,11,30),True,store)
 report=R['history_preflight'](batch)
 assert report['publicationCount']==2 and report['incomingObservations']==10 and not store.exists() and not review.exists()
 assert [v['publishedDate'] for v in report['publications']]==['2026-11-10','2026-11-24']
 assert R['prepare_history'](batch,review)==2
 assert len(list(review.glob('*.json')))==2
 assert not store.exists()
 try:R['prepare_history'](batch,review)
 except ValueError:pass
 else:raise AssertionError('Existing review directory overwritten')
 stored,health=R['ingest_exports'](dt.date(2026,11,30),review,store)
 assert len(stored)==10 and health['acceptedFiles']==2
 before=store.read_bytes()
 for invalid in (two[:-1],two+[dict(two[0],rank=99)]):
  write_history(invalid)
  try:R['history_exports']([src],dt.date(2026,11,30),True,store)
  except ValueError:pass
  else:raise AssertionError('Incomplete or conflicting multi-date batch accepted')
  assert store.read_bytes()==before
 assert R['history_preflight'](batch)['publications'][1]['categories']['XD']==1
print('PASS: multi-date ranking preflight, per-date five-category scope, new review directory and existing ingestion compatibility')

# Incremental next-day import: new files cannot be starved by old files.
with tempfile.TemporaryDirectory() as tmp:
 p=pathlib.Path(tmp);inbox=p/'inbox';inbox.mkdir();store=p/'store.json'
 def put(name,rows):
  (inbox/name).write_text(json.dumps({'schema':1,'authorized':True,'rows':rows}))
 today=dt.date(2026,11,30)
 put('01.json',[approved])
 put('02.json',[dict(approved,publishedDate='2026-11-17')])
 put('03.json',[dict(approved,publishedDate='2026-11-24')])
 rows,h=R['ingest_exports'](today,inbox,store,limit=2)
 assert len(rows)==2 and h['pendingNewFiles']==1 and h['status']=='partial'
 rows,h=R['ingest_exports'](today,inbox,store,limit=2)
 assert len(rows)==3 and h['pendingNewFiles']==0 and h['unchangedFiles']==1
 # Tomorrow's new observation gets priority over previously accepted files.
 put('04.json',[dict(approved,publishedDate='2026-12-01')])
 rows,h=R['ingest_exports'](today+dt.timedelta(days=1),inbox,store,limit=1)
 assert len(rows)==4 and h['newObservations']==1 and h['acceptedFiles']==4
 # Changed historical files are rechecked in the rotating budget.
 put('01.json',[dict(approved,rank=999)])
 for _ in range(4):rows,h=R['ingest_exports'](today+dt.timedelta(days=1),inbox,store,limit=1)
 assert len(rows)==4 and h['acceptedFiles']==3 and h['status']=='partial'
 assert next(r for r in rows if r['publishedDate']=='2026-11-10')['rank']==25
 # Correcting a rejected input becomes eligible without operator reset.
 put('01.json',[approved])
 for _ in range(4):rows,h=R['ingest_exports'](today+dt.timedelta(days=1),inbox,store,limit=1)
 assert len(rows)==4 and h['status']=='ok' and h['acceptedFiles']==4
 # Unchanged repeated runs don't duplicate data.
 rows,h=R['ingest_exports'](today+dt.timedelta(days=1),inbox,store)
 assert h['newObservations']==0 and h['unchangedFiles']==4
print('PASS: next-day incremental import, durable receipts, bounded rotation, changed file quarantine and automatic recovery')

# Sustained new-file backlog cannot starve old rejected or changed receipts.
with tempfile.TemporaryDirectory() as tmp:
 p=pathlib.Path(tmp);inbox=p/'inbox';inbox.mkdir();store=p/'store.json'
 today=dt.date(2026,12,7)
 def put(name,rows):
  (inbox/name).write_text(json.dumps({'schema':1,'authorized':True,'rows':rows}))
 put('old.json',[])
 rows,h=R['ingest_exports'](today,inbox,store,limit=2)
 assert h['status']=='failed' and len(h['rejected'])==1
 put('old.json',[approved])
 for i in range(5):
  put('new-%02d.json'%i,[dict(approved,bwfId=str(80000+i),participantKey='')])
 rows,h=R['ingest_exports'](today,inbox,store,limit=2)
 assert h['checkedFiles']==2 and h['pendingNewFiles']==4
 assert h['rejected']==[] and h['acceptedFiles']==2 and len(rows)==2
 assert any(r['bwfId']==approved['bwfId'] for r in rows)
 # Keep injecting new files; rotating receipts still revisit changed files.
 put('old.json',[dict(approved,rank=999)])
 for i in range(5,9):
  put('new-%02d.json'%i,[dict(approved,bwfId=str(80000+i),participantKey='')])
  rows,h=R['ingest_exports'](today,inbox,store,limit=2)
  if h['rejected']:break
 assert h['pendingNewFiles']>0 and h['rejected'][0]['file']=='old.json'
 assert next(r for r in rows if r['bwfId']==approved['bwfId'])['rank']==int(approved['rank'])
print('PASS: fair rotating rechecks under sustained new-file backlog')

# Corrupt scheduling receipts are recoverable, but rank history is retained.
with tempfile.TemporaryDirectory() as tmp:
 p=pathlib.Path(tmp);store=p/'store.json';inbox=p/'inbox'
 today=dt.date(2026,12,7)
 historical=R['combine']([approved])
 for invalid in ([],{'old.json':{'status':'accepted','sequence':1,'sha256':None}}):
  store.write_text(json.dumps({'rows':historical,'inboxReceipts':invalid}))
  rows,h=R['ingest_exports'](today,inbox,store)
  assert rows==historical and h['receiptReset'] is True
  assert h['storedObservations']==1 and h['status']=='not_configured'
  assert json.loads(store.read_text())['inboxReceipts']=={}
  assert R['ingest_exports'](today,inbox,store)[1]['receiptReset'] is False
 inbox.mkdir()
 (inbox/'new.json').write_text(json.dumps({'schema':1,'authorized':True,'rows':[dict(approved,publishedDate='2026-12-01')]}))
 store.write_text(json.dumps({'rows':historical,'inboxReceipts':{'old.json':None}}))
 rows,h=R['ingest_exports'](today,inbox,store)
 assert len(rows)==2 and h['receiptReset'] and h['newObservations']==1
 assert h['status']=='ok' and h['acceptedFiles']==1
 assert R['ingest_exports'](today,inbox,store)[1]['unchangedFiles']==1
 # Without a verified backup, an unreadable archive remains untouched.
 R['backup_path'](store).unlink()
 R['previous_backup_path'](store).unlink(missing_ok=True)
 store.write_text('invalid json')
 before=store.read_bytes()
 rows,h=R['ingest_exports'](today,inbox,store)
 assert rows==[] and h['status']=='failed' and store.read_bytes()==before
print('PASS: recover corrupt receipt metadata, retain valid history, and isolate corrupt archive')

# Last verified backup survives receipt churn and restores on later refresh.
with tempfile.TemporaryDirectory() as tmp:
 p=pathlib.Path(tmp);store=p/'store.json';inbox=p/'inbox';inbox.mkdir()
 today=dt.date(2026,12,7)
 export=inbox/'first.json'
 export.write_text(json.dumps({'schema':1,'authorized':True,'rows':[approved]}))
 rows,h=R['ingest_exports'](today,inbox,store)
 backup=R['backup_path'](store);original=backup.read_bytes()
 assert h['backupStatus']=='updated' and not h['backupRestored']
 assert R['ingest_exports'](today,inbox,store)[1]['backupStatus']=='verified'
 assert backup.read_bytes()==original
 store.write_text('broken archive')
 (inbox/'next.json').write_text(json.dumps({'schema':1,'authorized':True,'rows':[dict(approved,publishedDate='2026-12-01')]}))
 rows,h=R['ingest_exports'](today,inbox,store)
 assert h['backupRestored'] and h['newObservations']==1 and len(rows)==2
 assert h['backupStatus']=='updated' and R['read'](store)==rows
 assert not R['ingest_exports'](today,inbox,store)[1]['backupRestored']
 store.unlink()
 rows,h=R['ingest_exports'](today,inbox,store)
 assert h['backupRestored'] and len(rows)==2 and store.exists()
 # The older generation remains intact after an update and receipt-only runs.
 previous=R['previous_backup_path'](store)
 assert previous.read_bytes()==original
 assert h['backupGeneration']=='latest'
 # If latest is damaged, recover the previous verified generation and
 # reimport the retained inbox to catch up in the same refresh.
 bad=json.loads(backup.read_text());bad['rows'][0]['rank']=999
 backup.write_text(json.dumps(bad))
 store.write_text('broken again')
 rows,h=R['ingest_exports'](today,inbox,store)
 assert h['backupRestored'] and h['backupGeneration']=='previous'
 assert len(rows)==2 and h['newObservations']==1
 assert previous.read_bytes()==original
 # Neither invalid generation may be used.
 backup.write_text(json.dumps(bad));previous.write_text('broken previous')
 store.write_text('broken again');before=store.read_bytes()
 rows,h=R['ingest_exports'](today,inbox,store)
 assert rows==[] and h['status']=='failed' and not h['backupRestored']
 assert store.read_bytes()==before
print('PASS: verified backup, automatic restore, next-day import, missing archive, two-generation fallback and corrupt backup isolation')

# Valid JSON is not necessarily a complete ranking archive.
with tempfile.TemporaryDirectory() as tmp:
 p=pathlib.Path(tmp);store=p/'store.json';inbox=p/'inbox'
 today=dt.date(2026,12,8)
 initial=R['combine']([approved,dict(approved,publishedDate='2026-12-01')])
 R['write_atomic'](store,{'rows':initial})
 assert R['ingest_exports'](today,inbox,store)[1]['backupStatus']=='updated'
 backup=R['backup_path'](store);before=backup.read_bytes()
 # Retain newer primary evidence while recovering a missing historical row.
 newer=dict(approved,publishedDate='2026-12-08')
 R['write_atomic'](store,{'rows':R['combine']([initial[1],newer]),'inboxReceipts':{}})
 rows,h=R['ingest_exports'](today,inbox,store)
 assert h['integrityStatus']=='restored_history' and h['recoveredObservations']==1
 assert h['backupRestored'] and h['backupGeneration']=='latest'
 assert len(rows)==3 and R['read'](store)==rows
 assert R['previous_backup_path'](store).read_bytes()==before
 assert R['ingest_exports'](today,inbox,store)[1]['integrityStatus']=='consistent'
 # A valid empty primary cannot silently erase append-only verified history.
 R['write_atomic'](store,{'rows':[]})
 rows,h=R['ingest_exports'](today,inbox,store)
 assert len(rows)==3 and h['recoveredObservations']==3
 # Disagreement on an existing observation is not safe to auto-resolve.
 conflicting=[dict(rows[0],rank=999),*rows[1:]]
 R['write_atomic'](store,{'rows':conflicting})
 primary_before=store.read_bytes();backup_before=backup.read_bytes()
 rows,h=R['ingest_exports'](today,inbox,store)
 assert rows==[] and h['integrityStatus']=='conflict' and h['storedObservations'] is None
 assert store.read_bytes()==primary_before and backup.read_bytes()==backup_before
print('PASS: silent history loss recovery, empty primary protection and conflict quarantine')

# Direct authorized BWF order-of-play IDs can use official unbound ranks;
# numeric IDs from other providers, ambiguous pairs and future/same-day ranks cannot.
day=dt.date(2026,12,8)
def native_observation(category,bid,rank,publication='2026-12-01',binding=''):
 return dict(publishedDate=publication,discipline=category,bwfId=bid,participantKey=binding,rank=rank,points=5000,source='https://bwf.sport/rankings')
def native_fixture(category,gender,discipline,a,b):
 return dict(id='bwf-badminton-event-match',provider='BWF import',source='https://bwf.tournamentsoftware.com/tournament/event',sourceEventId='event',sourceMatchId='match',category=category,gender=gender,discipline=discipline,aId=a,bId=b,start='2026-12-08T10:00:00+07:00',date='2026-12-08')
def native_keys(row):
 keys=['|'.join([row['provider'],'badminton',row['gender'],row['discipline'],row[k]]) for k in ('aId','bId')]
 return {k:k for k in keys}
rows=[native_observation('MS','101',12),native_observation('MS','202',30),native_observation('MS','101',1,'2026-12-08')]
native=R['native_rank_index'](rows,day)
fixture=native_fixture('MS','men','singles','101','202')
mapping=native_keys(fixture)
def project_native(row,observations=rows):
 return R['daily_projection']([row],{},native_keys(row),day,native_index=R['native_rank_index'](observations,day))
result=project_native(fixture)['2026-12-08'][fixture['id']]['ranks']
assert [q['rank'] for q in result]==[12,30]
assert all(q['publishedDate']=='2026-12-01' for q in result)
for patch in ({'provider':'Scores24'},{'source':'https://bwf.tournamentsoftware.com.example/tournament/event'},{'sourceMatchId':'wrong'},{'category':'WS'},{'aId':'0101'},{'sourceConflicts':True},{'supplemental':True}):
 assert not project_native(dict(fixture,**patch))
pair=native_fixture('MD','men','doubles','202+101','303+404')
pair_rows=[native_observation('MD','101+202',5),native_observation('MD','404+303',8)]
assert [q['rank'] for q in project_native(pair,pair_rows)['2026-12-08'][pair['id']]['ranks']]==[5,8]
assert not project_native(dict(pair,bId='101+404'),pair_rows)
assert not project_native(dict(pair,aId='101'),pair_rows)
key=next(iter(mapping))
conflict=native_observation('MS','303',9,binding=key)
assert not project_native(fixture,rows+[conflict])
assert not project_native(fixture,[native_observation('MS','101',1,'2026-11-23')])
print('PASS: authorized native BWF singles/pair ranking fallback, strict cutoff, no provider ID guessing or conflicting bindings')

# A newer partial publication changes the effective date for the entire
# discipline. A missing participant cannot keep an older week's rank.
next_day=dt.date(2026,12,9)
recent=native_observation('MS','202',25,'2026-12-08')
prior=native_observation('MS','101',44,'2026-12-01',binding=key)
index=R['canonical_rank_index']([prior,recent],mapping,next_day)
assert R['as_of'](index,key,'MS','2026-12-08',next_day)['rank']==44
assert R['as_of'](index,key,'MS','2026-12-09',next_day) is None
assert R['as_of'](index,key,'MS','2026-12-09',dt.date(2026,12,7))['rank']==44
next_fixture=dict(fixture,date='2026-12-09',start='2026-12-09T10:00:00+07:00')
native_index=R['native_rank_index']([prior,recent],next_day)
ranks=R['daily_projection']([next_fixture],{},{},next_day,native_index=native_index)['2026-12-09'][fixture['id']]['ranks']
assert ranks[0] is None and ranks[1]['rank']==25
assert R['profile_links'](dict(next_fixture,bwfRanks=ranks),0)==['https://bwfbadminton.com/player/101']
assert R['profile_links'](pair,0)==['https://bwfbadminton.com/player/101','https://bwfbadminton.com/player/202']
assert not R['profile_links'](dict(pair,provider='Scores24'),0)
assert R['verified_rank_sides'](fixture,[recent,None])==[None,None]
assert R['verified_rank_sides'](fixture,[prior,recent])==[None,None]
assert R['verified_rank_sides'](p_row,[prior,prior])==[None,None]
for bad in ('https://bwf.sport:444/', 'https://bwfbadminton.com.evil.invalid/', 'https://bwf.sport/?key=x'):
 assert not R['official_url'](bad)
 assert R['verified_rank_sides'](p_row,[dict(prior,source=bad),None])==[None,None]
print('PASS: latest publication per discipline, native BWF profiles without stale rank, and sidecar ID validation')

# A stable, explicitly bound BWF identity survives ranking gaps. It cannot
# leak a stale rank or points, or create an identity from a provider ID.
profile_day=dt.date(2026,12,10)
daily=dict(p_row,date=profile_day.isoformat(),start='2026-12-10T13:00:00+07:00')
a='Scores24|badminton|men|singles|1'
b='Scores24|badminton|men|singles|2'
def project_profiles(row,observations,as_of=profile_day):
 canonical={a:a,b:b}
 idx=R['canonical_rank_index'](observations,canonical,as_of)
 return R['daily_projection']([row],idx,canonical,as_of,native_index=R['native_rank_index'](observations,as_of))
older=native_observation('MS','989',1,'2026-10-01',a)
latest=native_observation('MS','565',11,'2026-12-08',b)
entry=project_profiles(daily,[older,latest])[daily['date']][daily['id']]
assert entry['ranks'][0] is None and entry['ranks'][1]['rank']==11
profiles=entry['profiles']
assert profiles[0]=={k:older[k] for k in ('bwfId','publishedDate','source','participantKey')}
assert all('rank' not in p and 'points' not in p and 'name' not in p for p in profiles)
verify=R['verified_profile_sides']
with_ranks=dict(daily,bwfRanks=entry['ranks'])
assert verify(with_ranks,profiles,profile_day)==profiles
assert R['profile_links'](dict(with_ranks,bwfProfiles=profiles),0)==['https://bwfbadminton.com/player/989']
assert not project_profiles(daily,[dict(older,publishedDate=daily['date'])])
assert not project_profiles(daily,[dict(older,participantKey='')])
for invalid in ({'source':'https://bwfbadminton.com.evil.invalid/'},{'source':'https://bwf.sport/?key=x'},
                {'participantKey':b},{'participantKey':'Test|badminton|men|singles|1'},
                {'publishedDate':daily['date']},{'publishedDate':'2026-02-30'},{'bwfId':'11+12'},{'bwfId':'001'}):
 assert verify(daily,[dict(profiles[0],**invalid),None],profile_day)==[None,None]
assert verify(with_ranks,[dict(profiles[0],bwfId='565'),None],profile_day)==[None,None]
assert verify(with_ranks,[None,dict(profiles[1],bwfId='345')],profile_day)==[None,None]
assert verify(daily,[None,profiles[1]],dt.date(2026,12,7))==[None,None]
assert verify(dict(daily,aId='2',bId='1'),profiles,profile_day)==[None,None]
for patch in ({'sourceConflicts':True},{'supplemental':True},{'category':'MD'}):
 assert verify(dict(daily,**patch),profiles,profile_day)==[None,None]
md=dict(daily,discipline='doubles')
partners=[dict(p,bwfId=bid,participantKey=p['participantKey'].replace('singles','doubles'))
          for p,bid in zip(profiles,('301+10','203+22'))]
assert verify(md,partners,profile_day)==partners
assert R['profile_links'](dict(md,bwfProfiles=partners),0)==['https://bwfbadminton.com/player/10','https://bwfbadminton.com/player/301']
assert verify(md,[partners[0],dict(partners[1],bwfId='203+10')],profile_day)==[None,None]
assert verify(md,[None,dict(partners[1],bwfId='22+22')],profile_day)==[None,None]
print('PASS: independent verified BWF profiles through stale weeks, exact sides, publication bounds, member collisions and no ranking leakage')
