import datetime as dt,gzip,json,pathlib,runpy,tempfile
B=runpy.run_path(str(pathlib.Path(__file__).with_name('build-badminton-ranking-center.py')))
base=dict(discipline='MS',bwfId='1',participantKey='',source='https://example.invalid/fixture',name='Test',country='THA')
rows=[dict(base,publishedDate='2026-10-27',rank=30,points=100),dict(base,publishedDate='2026-11-17',rank=20,points=200),dict(base,publishedDate='2026-11-24',rank=10,points=300),dict(base,bwfId='2',publishedDate='2026-11-24',rank=15,points=250),dict(base,publishedDate='2026-12-01',rank=1,points=999)]
with tempfile.TemporaryDirectory() as d:
 out=pathlib.Path(d);index=B['build'](rows,out,dt.date(2026,11,30))
 assert len(index['categories'])==5 and index['categories']['WS']['latest'] is None
 assert index['categories']['MS']['latest']=='2026-11-24'
 doc=json.loads(gzip.decompress((out/'MS/2026-11-24.json.gz').read_bytes()))
 assert doc['previousDate']=='2026-11-17' and doc['monthlyDate']=='2026-10-27'
 assert doc['rows'][0]['weekChange']==10 and doc['rows'][0]['monthPoints']==200
 assert doc['rows'][1]['weekChange'] is None
 assert not (out/'MS/2026-12-01.json.gz').exists()
 assert json.loads((out/'index.json').read_text())==index
print('PASS: ranking center category, date, movement and future cutoff')

with tempfile.TemporaryDirectory() as d:
 out=pathlib.Path(d)
 index=B['build'](rows,out,dt.date(2026,11,30))
 h=json.loads(gzip.decompress((out/'MS/history.json.gz').read_bytes()))
 assert h['dates']==['2026-10-27','2026-11-17','2026-11-24']
 assert h['participants']['1']==[['2026-10-27',30,100],['2026-11-17',20,200],['2026-11-24',10,300]]
 assert h['participants']['2']==[['2026-11-24',15,250]]
 assert index['categories']['MS']['participants']==2 and index['categories']['MS']['observations']==4
 assert json.loads(gzip.decompress((out/'WS/history.json.gz').read_bytes()))['participants']=={}
print('PASS: historical snapshots, future exclusion, coverage and empty categories')

# Ranking archive stats: only exact verified participant keys, category,
# completed results and matches before the selected ranking publication.
base_key='Test|badminton|men|singles|1'
other_key='Test|badminton|men|singles|2'
stamp='2026-11-20T10:00:00+07:00'
match={'id':'m1','date':'2026-11-20','start':stamp,'status':'completed','winner':1,'gender':'men','discipline':'singles','aKey':base_key,'bKey':other_key,'bwfRanks':[None,{'rank':40,'publishedDate':'2026-11-17'}],'prices':[1.8,2.1],'priceInfo':{'market':'match_winner','checkedAt':stamp,'source':'https://example.invalid','identityVerified':True,'sides':[{'price':1.8,'bookmaker':'Test'},{'price':2.1,'bookmaker':'Test'}]}}
second=dict(match,id='m2',winner=2,date='2026-11-21',start='2026-11-21T10:00:00+07:00',priceInfo=None,bwfRanks=[None,None])
future=dict(match,id='future',date='2026-11-25',start='2026-11-25T10:00:00+07:00')
bad=dict(match,id='bad',sourceConflicts=True)
dup=dict(match,id='dup')
wrong=dict(match,id='wrong',discipline='doubles')
index=B['archive_index']([match,second,future,bad,dup,dup,wrong],dt.datetime(2026,11,30,tzinfo=dt.timezone.utc))
bound=dict(base,participantKey=base_key)
canon={base_key:base_key,other_key:other_key}
stats=B['archive_stats'](index,canon,bound,'2026-11-24')
assert stats=={'matches':2,'wins':1,'losses':1,'winPct':50.0,'pricedMatches':1,'opponentRankAvg':40.0,'opponentRankSamples':1},stats
assert B['archive_stats'](index,canon,base,'2026-11-24') is None
assert B['archive_stats'](index,canon,bound,'2026-11-20') is None
assert B['archive_stats'](index,canon,bound,'2027-01-01') is None
print('PASS: tennis-style ranking archive statistics, exact discipline and cutoff guards')

# Canonical aliases with conflicting BWF identities cannot share the
# same archive stats, although their independent source ranks remain.
import copy
with tempfile.TemporaryDirectory() as tmp:
 out=pathlib.Path(tmp)
 one=dict(base,participantKey=base_key,publishedDate='2026-11-24',rank=1,points=100)
 two=dict(one,bwfId='99',participantKey='Test2|badminton|men|singles|99',rank=2)
 links={base_key:base_key,two['participantKey']:base_key,other_key:other_key}
 B['build']([one,two],out,dt.date(2026,11,30),matches=[match],canonical=links)
 snap=json.loads(gzip.decompress((out/'MS/2026-11-24.json.gz').read_bytes()))
 assert len(snap['rows'])==2 and all(v['archiveStats'] is None for v in snap['rows'])
 B['build']([one],out,dt.date(2026,11,30),matches=[match],canonical=links)
 snap=json.loads(gzip.decompress((out/'MS/2026-11-24.json.gz').read_bytes()))
 assert snap['rows'][0]['archiveStats']['matches']==1
 # A correction one day earlier must not replace the weekly reference.
 older=dict(one,publishedDate='2026-11-17',rank=8)
 correction=dict(one,publishedDate='2026-11-23',rank=4)
 B['build']([older,correction,one],out,dt.date(2026,11,30))
 snap=json.loads(gzip.decompress((out/'MS/2026-11-24.json.gz').read_bytes()))
 assert snap['weeklyDate']=='2026-11-17' and snap['previousDate']=='2026-11-23'
 assert snap['rows'][0]['weekChange']==7 and snap['rows'][0]['previousChange']==3
 B['build']([older,dict(one,publishedDate='2026-12-01')],out,dt.date(2026,12,2))
 snap=json.loads(gzip.decompress((out/'MS/2026-12-01.json.gz').read_bytes()))
 assert snap['weeklyDate'] is None and snap['rows'][0]['weekChange'] is None and snap['rows'][0]['previousChange']==7
print('PASS: canonical ranking conflict isolation and genuine prior-week comparison')

# Failed archive read must not erase a previously published center.
with tempfile.TemporaryDirectory() as tmp:
 out=pathlib.Path(tmp)
 B['publish_refresh'](rows,{'storedObservations':len(rows)},out=out,today=dt.date(2026,11,30))
 before={p.relative_to(out):p.read_bytes() for p in out.rglob('*') if p.is_file()}
 assert B['publish_refresh']([],{'status':'failed','storedObservations':None},out=out,today=dt.date(2026,12,7))['status']=='retained_previous'
 assert {p.relative_to(out):p.read_bytes() for p in out.rglob('*') if p.is_file()}==before
 assert B['publish_refresh'](rows,{'storedObservations':len(rows)},out=out,today=dt.date(2026,12,7))['status']=='rebuilt'
 assert json.loads((out/'index.json').read_text())['categories']['MS']['latest']=='2026-12-01'
 # Known empty archive may bootstrap a new center but cannot erase history.
 before={p.relative_to(out):p.read_bytes() for p in out.rglob('*') if p.is_file()}
 assert B['publish_refresh']([],{'storedObservations':0},out=out,today=dt.date(2026,12,7))=={'status':'retained_previous','reason':'ranking_archive_empty'}
 assert {p.relative_to(out):p.read_bytes() for p in out.rglob('*') if p.is_file()}==before
 assert B['publish_refresh']([],{'storedObservations':0},out=out/'fresh',today=dt.date(2026,12,7))['status']=='rebuilt'
 assert json.loads((out/'fresh/index.json').read_text())['categories']['MS']['latest'] is None
print('PASS: retain published center on failed or empty archive read, resume when readable, permit empty initialization')

# Read two weekly files through the real inbox and preserve exact pair identities.
with tempfile.TemporaryDirectory() as tmp:
 root=pathlib.Path(tmp)
 inbox=root/'inbox';inbox.mkdir()
 archive=root/'ranking.json'
 today=dt.date(2027,1,5)
 ranking=B['R']
 for day in ('2026-12-28','2027-01-04'):
  approved=[]
  for category in sorted(ranking['DISCIPLINES']):
   for position in range(1,502):
    ident=str(position) if category.endswith('S') else str(position)+'+'+str(position+1000)
    rank=position if position>2 or day=='2026-12-28' else 3-position
    approved.append(dict(base,discipline=category,bwfId=ident,rank=rank,points=502-rank,
                         source='https://bwfbadminton.com/rankings/',publishedDate=day))
  (inbox/(day+'.json')).write_text(json.dumps({'schema':1,'authorized':True,'rows':approved}))
 observations,health=ranking['ingest_exports'](today,inbox,archive)
 assert len(observations)==5010 and health['acceptedFiles']==2
 index=B['build'](observations,root/'published',today)
 for category,info in index['categories'].items():
  assert info['latest']=='2027-01-04' and info['dates'][0]['top200']==200
  doc=json.loads(gzip.decompress((root/'published'/category/'2027-01-04.json.gz').read_bytes()))
  assert doc['weeklyDate']=='2026-12-28'
  assert len({r['rank'] for r in doc['rows'] if r['rank']<=500})==500
  assert [(r['rank'],r['weekChange']) for r in doc['rows'][:3]]==[(1,1),(2,-1),(3,0)]
print('PASS: automatic inbox ingestion of two 500-rank weeks, singles and pairs, and exact week-over-week movement')

with tempfile.TemporaryDirectory() as tmp:
 out=pathlib.Path(tmp)
 B['build']([dict(base,publishedDate=day,rank=rank,points=100) for day,rank in
             [('2026-12-21',10),('2026-12-29',9),('2027-01-04',8)]],out,dt.date(2027,1,5))
 first=json.loads(gzip.decompress((out/'MS/2026-12-29.json.gz').read_bytes()))
 second=json.loads(gzip.decompress((out/'MS/2027-01-04.json.gz').read_bytes()))
 assert first['weeklyDate']=='2026-12-21' and second['weeklyDate']=='2026-12-29'
 B['build']([dict(base,publishedDate='2026-12-27',rank=10,points=100),
             dict(base,publishedDate='2027-01-04',rank=8,points=100)],out,dt.date(2027,1,5))
 doc=json.loads(gzip.decompress((out/'MS/2027-01-04.json.gz').read_bytes()))
 assert doc['weeklyDate'] is None and doc['rows'][0]['weekChange'] is None
print('PASS: real prior calendar week across New Year and skipped weeks remain unknown')

# The hourly path publishes a scoped set of immutable archive rows, weekly
# snapshots and exact Daily bindings even when the full rebuild is skipped.
with tempfile.TemporaryDirectory() as tmp:
 root=pathlib.Path(tmp)
 inbox=root/'data/badminton-ranking-inbox'
 inbox.mkdir(parents=True)
 now=dt.datetime.fromisoformat('2026-12-10T09:00:00+07:00')
 day=now.date().isoformat()
 fixture=dict(provider='Test',id='m1',aId='101',bId='202',gender='men',discipline='singles',
              start=day+'T14:00:00+07:00',date=day)
 board='dist/sports-daily/badminton/'+day+'.json.gz'
 sidecar='dist/sports-detail/badminton/ranks/'+day+'.json.gz'
 scoped={board:gzip.compress(json.dumps(dict(sport='badminton',date=day,matches=[fixture])).encode())}
 committed={'dist/sports-daily/index.json':json.dumps({'sports':{'badminton':{'dates':{day:{}}}}}).encode()}
 def read(path):
  if path not in committed:raise FileNotFoundError(path)
  return committed[path]
 missing=B['hourly_assets'](read,scoped,now,root)
 assert set(missing)=={'dist/badminton-ranking/source-health.json'}
 assert json.loads(next(iter(missing.values())))['status']=='not_configured'
 state='data/badminton-ranking-feed-status.json'
 receipt=dict(checkedDay=day,checkedAt='2026-12-10T01:00:00+00:00',status='empty',
              feedFingerprint='a'*64,received=0,validated=0,deduplicated=0,endpoint='private-url')
 (root/state).write_text(json.dumps(receipt))
 attempt=B['hourly_assets'](read,scoped,now,root)
 public=json.loads(attempt['dist/badminton-ranking/source-health.json'])
 assert public['status']=='partial' and public['feed']['status']=='empty'
 assert public['feed']['checkedAt']==receipt['checkedAt'] and public['feed']['received']==0
 assert 'feedFingerprint' not in public['feed'] and 'private-url' not in str(attempt)
 assert json.loads(attempt[state])['feedFingerprint']==receipt['feedFingerprint']
 assert not B['feed_receipt'](dict(receipt,checkedAt='2026-12-10T03:00:00Z'),now,now.date())
 assert not B['feed_receipt'](dict(receipt,status='not-an-outcome'),now,now.date())
 (root/state).write_text(json.dumps(dict(receipt,status='http_error',httpStatus=503)))
 failed=B['hourly_assets'](read,scoped,now,root)
 assert json.loads(failed['dist/badminton-ranking/source-health.json'])['status']=='failed'
 (root/state).write_text(json.dumps(dict(receipt,status='staged',publishedDate='2026-12-08',received=1,validated=1)))
 for i,pub in enumerate(['2026-12-01','2026-12-08']):
  data=[dict(base,publishedDate=pub,source='https://bwfbadminton.com/rankings/',rank=12-i,
             points=200,participantKey='Test|badminton|men|singles|101')]
  (inbox/(pub+'.json')).write_text(json.dumps(dict(schema=1,authorized=True,rows=data)))
 assets=B['hourly_assets'](read,scoped,now,root)
 assert 'data/badminton-ranking-snapshots.json' in assets
 assert len(json.loads(assets['data/badminton-ranking-snapshots.json'])['rows'])==2
 assert not any('inbox' in path for path in assets)
 assert json.loads(gzip.decompress(assets[sidecar]))['matches']['m1']['ranks'][0]['rank']==11
 assert json.loads(gzip.decompress(assets['dist/badminton-ranking/MS/2026-12-08.json.gz']))['weeklyDate']=='2026-12-01'
 committed.update(assets)
 assert sidecar not in B['hourly_assets'](read,scoped,now,root)
 # A later runner only has the authorized archive and the persisted
 # receipt. Absence of the prior runner's inbox is not a failed fetch.
 next_root=root/'runner'
 (next_root/'data').mkdir(parents=True)
 (next_root/state).write_bytes(assets[state])
 repeated=B['hourly_assets'](read,scoped,now+dt.timedelta(hours=1),next_root)
 retained=json.loads(repeated['dist/badminton-ranking/source-health.json'])
 assert retained['status']=='ok' and retained['feed']['checkedAt']==receipt['checkedAt']
 assert retained['storedObservations']==2 and sidecar not in repeated
 # A lost board or a temporarily incomplete binding cannot remove a
 # previously published projection, even with a nonempty ranking archive.
 empty={board:gzip.compress(json.dumps(dict(sport='badminton',date=day,matches=[])).encode())}
 assert sidecar not in B['hourly_assets'](read,empty,now,root)
 disputed={board:gzip.compress(json.dumps(dict(sport='badminton',date=day,matches=[fixture,dict(fixture,aId='conflict')])).encode())}
 review=B['hourly_assets'](read,disputed,now,root)
 assert json.loads(gzip.decompress(review[sidecar]))['matches']['m1']['ranks']==[None,None]
 assert 'profiles' not in json.loads(gzip.decompress(review[sidecar]))['matches']['m1']
 existing=json.loads(gzip.decompress(assets[sidecar]))
 first=existing['matches']['m1']
 partial={'m2':dict(first,binding=dict(first['binding'],aId='303'))}
 native=ranking['native_rank_index'](json.loads(assets['data/badminton-ranking-snapshots.json'])['rows'],now.date())
 assert ranking['retain_daily_ranks'](existing,day,partial,native)=={'m1':first,**partial}
 changed={'m1':dict(first,binding=dict(first['binding'],bId='303'),ranks=[None,None])}
 assert ranking['retain_daily_ranks'](existing,day,changed,native)==changed
 # Preserve the superseded evidence but don't render last week's ranking
 # as the current week's when a new partial list omits that identity.
 newer=[dict(data[0],publishedDate='2026-12-09',bwfId='999',participantKey='')]
 (inbox/'new.json').write_text(json.dumps(dict(schema=1,authorized=True,rows=newer)))
 projected=B['hourly_assets'](read,scoped,now,root)
 updated=json.loads(gzip.decompress(projected[sidecar]))['matches']['m1']
 assert updated['ranks']==[None,None] and updated['previousRanks']==first['ranks']
 assert updated['profiles']==first['profiles'] and updated['profiles'][0]['publishedDate']=='2026-12-08'
 assert not any(k in updated['profiles'][0] for k in ('rank','points'))
 # A failed archive cannot clear the last dated projection.
 committed['data/badminton-ranking-snapshots.json']=b'{broken'
 committed.pop('data/badminton-ranking-snapshots-backup.json')
 assert sidecar not in B['hourly_assets'](read,scoped,now,root)
print('PASS: independent hourly ranking import, two synthetic dated publications, projection from scoped board, retained sidecar on failure')
