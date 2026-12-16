"""Regression checks: hourly eligibility and evidence-based odds freshness."""
import datetime as dt,runpy,pathlib
from zoneinfo import ZoneInfo
ROOT=pathlib.Path(__file__).resolve().parents[1];TZ=ZoneInfo('Asia/Bangkok')
M=runpy.run_path(str(ROOT/'scripts/refresh-market-odds.py'));R=runpy.run_path(str(ROOT/'scripts/report-odds-freshness.py'))
now=dt.datetime(2026,11,27,12,17,tzinfo=TZ);day=now.date()
eligible=M['hourly_eligible']
assert eligible({},day,day,now)
assert eligible({'checkedAt':'2026-11-27T00:48:05+07:00','status':'completed'},day,day,now)
assert not eligible({'lastAttemptAt':'2026-11-27T11:59:00+07:00','lastError':'temporary'},day,day,now)
assert eligible({'lastAttemptAt':'2026-11-27T11:17:00+07:00','lastError':'temporary'},day,day,now)
assert not eligible({'checkedAt':'2026-11-27T12:01:00+07:00'},day,day,now)
assert not eligible({},day-dt.timedelta(days=2),day,now)
assert not eligible({},day+dt.timedelta(days=4),day,now)
base={'matchId':'a','market':'moneyline','bookmaker':'Book A','phase':'source_display','checkedAt':'2026-11-27T11:55:00+07:00','price':2}
rows=[base,{**base,'matchId':'b','market':'totals','checkedAt':'2026-11-27T00:48:05+07:00'},{**base,'market':'handicap','phase':'opening'},{**base,'market':'1x2','bookmaker':'ไม่ระบุ Bookmaker'},{**base,'market':'oddEven','checkedAt':'2026-11-27T13:00:00+07:00'},{**base,'matchId':'other','market':'moneyline'}]
for sport in R['SPORTS']:
 report=R['summarize'](rows,{'a','b'},now)
 assert len(report)==9
 assert report['moneyline']['matchesWithFreshPrices']==1 and report['moneyline']['freshQuoteRecords']==1
 assert report['totals']['status']=='stale' and report['totals']['matchesWithFreshPrices']==0
 assert report['handicap']['status']=='no_verified_current_prices'
 assert report['1x2']['matchesWithFreshNamedBookmaker']==0
 assert report['oddEven']['status']=='no_verified_current_prices'
 assert report['doubleChance']['latestObservedAt'] is None

# In-play coverage is measured only against fresh explicitly live fixtures.
fresh_stamp='2026-11-27T11:55:00+07:00'
old_stamp='2026-11-27T11:16:59+07:00'
future_stamp='2026-11-27T13:00:00+07:00'
fixtures=[{'id':'a','status':'live','checkedAt':fresh_stamp},{'id':'b','status':'live','checkedAt':fresh_stamp},{'id':'c','status':'live','checkedAt':old_stamp},{'id':'d','status':'completed','checkedAt':fresh_stamp},{'id':'e','status':'live','checkedAt':future_stamp},{'id':'f','status':'live'},{'id':'g','status':'live','checkedAt':'2026-11-27T11:55:00'}]
for sport in R['SPORTS']:
 if sport=='tennis':
  matches=[]
  for f in fixtures:
   x=[None]*17;x[0]=f['id'];x[5]=f['status'];x[16]={'checkedAt':f.get('checkedAt')};matches.append(x)
 else:matches=fixtures
 assert R['fresh_live_ids']({'matches':matches},sport,now)=={'a','b'}
live={**base,'phase':'live'}
quotes=[live,live,{**live,'market':'totals','bookmaker':' book a '},{**live,'market':'totals','bookmaker':'BOOK A'},{**live,'matchId':'c'},{**live,'matchId':'external'},{**live,'matchId':'b','checkedAt':old_stamp},{**live,'matchId':'b','checkedAt':future_stamp},{**live,'matchId':'b','inPlay':False},{**base,'matchId':'b','phase':'opening','stage':'inplay'},{**base,'matchId':'b','stage':'prematch'},{**base,'matchId':'b','status':'live'}, {**live,'price':True}]
ip=R['inplay_summary'](quotes,{'a','b','c'},{'a','b'},now,True)
assert ip['freshLiveFixtureMatches']==2 and ip['freshLiveFixturesWithInplayOdds']==1
assert ip['freshLiveFixtureCoveragePct']==50.0 and ip['coverageTargetPct']==80
assert ip['freshQuotes']==5 and ip['freshMatches']==3
assert ip['freshPrimaryMatches']==2 and ip['freshNonPrimaryMatches']==1
assert ip['markets']['totals']['freshNamedBookmakers']==1
assert ip['stageRecords']=={'inplay':7,'prematch':1,'unknown':2}
assert R['quote_stage']({'phase':'live','stage':'prematch'})=='unknown'
assert R['quote_stage']({'status':'live'})=='unknown'
assert R['quote_stage']({'stage':'in-play'})=='inplay'
assert R['inplay_summary']([],{'a'},{'a'},now,False)['freshLiveFixtureCoveragePct'] is None
assert R['inplay_summary']([],{'a'},set(),now,True)['freshLiveFixtureCoveragePct'] is None
assert R['inplay_summary']([],{'a'},{'a'},now,True)['freshLiveFixtureCoveragePct']==0
assert R['inplay_summary']([{**live,'checkedAt':'2026-11-27T11:17:00+07:00'}],{'a'},{'a'},now,True)['freshLiveFixtureCoveragePct']==100

# Latest fresh fixture evidence wins; tied conflicting statuses are unknown.
conflicting=[
 {'id':'finished','status':'live','checkedAt':'2026-11-27T11:50:00+07:00'},
 {'id':'finished','status':'completed','checkedAt':fresh_stamp},
 {'id':'started','status':'scheduled','checkedAt':'2026-11-27T11:50:00+07:00'},
 {'id':'started','status':'live','checkedAt':fresh_stamp},
 {'id':'tie','status':'live','checkedAt':fresh_stamp},
 {'id':'tie','status':'completed','checkedAt':fresh_stamp},
 {'id':[],'status':'live','checkedAt':fresh_stamp},
 {'id':'  ','status':'live','checkedAt':fresh_stamp}]
for sport in R['SPORTS']:
 matches=conflicting
 if sport=='tennis':
  matches=[]
  for f in conflicting:
   x=[None]*17;x[0]=f['id'];x[5]=f['status'];x[16]={'checkedAt':f['checkedAt']};matches.append(x)
 assert R['fresh_live_ids']({'matches':matches},sport,now)=={'started'}
 assert R['fresh_live_ids']({'matches':list(reversed(matches))},sport,now)=={'started'}
historical_quotes=[{**live,'stage':stage} for stage in (' opening ','FINAL','closing','previous','open','close')]
historical_quotes+=[{**base,'phase':' FINAL ','stage':'live'},None,42,{**live,'matchId':[]},{**live,'market':[]}]
assert R['inplay_summary'](historical_quotes,{'a'},{'a'},now,True)['freshQuotes']==0
assert R['summarize'](historical_quotes,{'a'},now)['moneyline']['freshQuoteRecords']==0
unnamed=[{**live,'bookmaker':book} for book in ('  ',' ไม่ระบุ BOOKMAKER ',123,None)]
assert R['inplay_summary'](unnamed,{'a'},{'a'},now,True)['markets']['moneyline']['freshNamedBookmakers']==0
assert R['summarize'](unnamed,{'a'},now)['moneyline']['matchesWithFreshNamedBookmaker']==0
assert R['inplay_summary']([live],{'a'},{'a'},now,True)['freshLiveFixtureCoveragePct']==100

# Recent price-change time alone is not a verified recent observation.
change_only={**live,'observationBasis':'last_price_change'}
assert R['inplay_summary']([change_only],{'a'},{'a'},now,True)['freshLiveFixtureCoveragePct']==0
assert R['summarize']([change_only],{'a'},now)['moneyline']['freshQuoteRecords']==0
polled={**live,'observationBasis':'market_polled_at'}
assert R['inplay_summary']([polled],{'a'},{'a'},now,True)['freshLiveFixtureCoveragePct']==100

# End-to-end archive evidence tests using only temporary synthetic source files.
import gzip,json,tempfile
B=runpy.run_path(str(ROOT/'scripts/build-odds-history.py'))
with tempfile.TemporaryDirectory() as tmp:
 d=pathlib.Path(tmp);B['build'].__globals__['D']=d
 date=dt.datetime.now(TZ).date().isoformat()
 def write_gz(p,doc):
  p.parent.mkdir(parents=True,exist_ok=True);p.write_bytes(gzip.compress(json.dumps(doc).encode()))
 def read_gz(p):return json.loads(gzip.decompress(p.read_bytes()))
 selection={'price':1.8,'stage':'in-play','inPlay':True,'observationBasis':'market_polled_at','opening':{'price':1.7}}
 tennis={'matches':{'t':{'participantProof':[['A'],['B']],'checkedAt':fresh_stamp,
  'stage':'live','retainedMarkets':{'moneyline':{'checkedAt':old_stamp}},
  'markets':{'moneyline':[{'period':'match','unit':'winner','line':'','bookmakers':[{'name':'Book A','selections':{'A':selection,'B':{'price':2.1}}}]}]}}}}
 write_gz(d/'markets/dates'/(date+'.json.gz'),tennis)
 for sport in R['SPORTS']:
  if sport=='tennis':continue
  q={'market':'match_winner','checkedAt':fresh_stamp,'stage':'in-play','inPlay':True,'sides':[{'price':1.8,'bookmaker':'Book A'},{'price':2.1,'bookmaker':'Book A'}]}
  plain={**q};plain.pop('stage');plain.pop('inPlay')
  clash={**q,'phase':'prematch'}
  totals={**q,'market':'totals','period':'match','unit':'points','line':2.5,'inPlay':False}
  write_gz(d/'sports-daily'/sport/(date+'.json.gz'),{'matches':[{'id':'a','a':'A','b':'B','status':'live','priceQuotes':[q,plain,clash,totals]}]})
 B['build']()
 snapshots={}
 for sport in R['SPORTS']:
  p=d/'odds-history'/sport/(date+'.json.gz');rows=read_gz(p)['records'];snapshots[sport]=p.read_bytes()
  if sport=='tennis':
   assert len(rows)==3
   assert all(r['checkedAt']==old_stamp for r in rows)
   assert sum(R['quote_stage'](r)=='inplay' for r in rows)==1
   assert next(r for r in rows if R['quote_stage'](r)=='inplay')['observationBasis']=='market_polled_at'
   assert next(r for r in rows if r['phase']=='opening').get('inPlay') is None
   assert R['quote_stage'](next(r for r in rows if r['selection']=='B'))=='unknown'
  else:
   assert len(rows)==8
   assert sum(R['quote_stage'](r)=='inplay' for r in rows)==2
   assert sum(R['quote_stage'](r)=='unknown' for r in rows)==6
   assert R['inplay_summary'](rows,{'a'},{'a'},now,True)['freshLiveFixtureCoveragePct']==100
 B['build']()
 for sport,blob in snapshots.items():
  assert (d/'odds-history'/sport/(date+'.json.gz')).read_bytes()==blob

# Isolate the pure scheduler from source network setup.
import ast
p=ROOT/'scripts/refresh-sports-odds-fallback.py';tree=ast.parse(p.read_text())
funcs=[n for n in tree.body if isinstance(n,ast.FunctionDef) and n.name in ('fair_jobs','select_jobs','basketball_active','football_active','winner_gap','recovery_metrics','blocked_status','cooldown_active','set_cooldown')]
ns={'dt':dt,'TZ':TZ,'re':__import__('re'),'C':{'P':runpy.run_path(str(ROOT/'scripts/scores24-markets.py')),'C':runpy.run_path(str(ROOT/'scripts/sports-context.py'))}};exec(compile(ast.Module(body=funcs,type_ignores=[]),str(p),'exec'),ns)
sports=['football','basketball','volleyball','badminton']
league=[(sport,f'{sport}-{i}') for sport in sports for i in range(20 if sport=='football' else 3)]
event=[(sport,f'{sport}-detail') for sport in sports]
age=lambda j:j[1];relevance=lambda j:10 if j[0]=='football' else 1
chosen=ns['select_jobs'](league,event,set(event),12,age,relevance)
assert len(chosen)==12 and len(set(chosen))==12
assert {j[0] for j in chosen}==set(sports)
assert set(event)<=set(chosen)
assert chosen[0] in league and chosen[1] in event
assert ns['select_jobs'](league,event,set(),0,age,relevance)==[]
assert len(ns['select_jobs']([],event,set(event),10,age,relevance))==4
assert len(ns['select_jobs'](league,[],set(),7,age,relevance))==7
assert len(set(ns['select_jobs'](league+event,event,set(event),40,age,relevance)))==len(league)+len(event)
# A stale or incomplete priceInfo is not evidence of a healthy current market.
winner=ns['winner_gap']
offer={'market':'match_winner','sides':[{'price':1.8,'bookmaker':'Example'},{'price':2.1,'bookmaker':' example '}],'draw':3.4,'drawBookmaker':'EXAMPLE','sameBookmaker':True,'identityVerified':True,'checkedAt':fresh_stamp}
for sport in (s for s in sports if s!='basketball'):
 for status in ('scheduled','live'):
  fixture={'status':status,'priceInfo':offer}
  if sport in ('football','volleyball','basketball'):
   kickoff=now+dt.timedelta(hours=2) if status=='scheduled' else now-dt.timedelta(hours=3)
   offer={**offer,'phase':'prematch' if status=='scheduled' else 'live'}
   fixture={'id':'test-'+sport+'-1','a':'Alpha','b':'Beta','prices':[1.8,2.1],'aId':'a','bId':'b','date':kickoff.astimezone(TZ).date().isoformat(),'status':status,'start':kickoff.isoformat(),'priceInfo':offer}
  assert winner(fixture,sport,now)==0
  assert winner({'status':status},sport,now)==(0 if sport in ('football','basketball') else 2)
  assert winner({**fixture,'priceInfo':{**offer,'checkedAt':old_stamp}},sport,now)==1
  assert winner({**fixture,'priceInfo':{**offer,'checkedAt':future_stamp}},sport,now)==2
  assert winner({**fixture,'priceInfo':{**offer,'checkedAt':'2026-11-27T11:55:00'}},sport,now)==2
  assert winner({**fixture,'priceInfo':{**offer,'phase':'closing'}},sport,now)==2
  assert winner({**fixture,'priceInfo':{**offer,'observationBasis':'last_price_change'}},sport,now)==2
  assert winner({**fixture,'priceInfo':{**offer,'draw':None}},sport,now)==(2 if sport=='football' else 0)
  assert winner({**fixture,'priceInfo':{**offer,'sides':[{'price':True},{'price':2}]}},sport,now)==2
  assert winner({**fixture,'priceInfo':{**offer,'checkedAt':old_stamp},'priceQuotes':[offer]},sport,now)==(1 if sport=='football' else 0)
  assert winner({**fixture,'priceInfo':{**offer,'sides':[{'price':1.8},{'price':2.1}]}},sport,now)==2
  assert winner({**fixture,'priceInfo':{**offer,'sides':[offer['sides'][0],{'price':2.1,'bookmaker':'Other'}]}},sport,now)==2
  assert winner({**fixture,'priceInfo':{**offer,'drawBookmaker':'Other'}},sport,now)==(2 if sport=='football' else 0)
  assert winner({**fixture,'priceInfo':{**offer,'sameBookmaker':False}},sport,now)==2
  assert winner({**fixture,'priceInfo':{**offer,'identityVerified':False}},sport,now)==2
  assert winner({**fixture,'priceInfo':{**offer,'sides':5}},sport,now)==2
  for placeholder in ('unknown','not disclosed','not_disclosed','ไม่ระบุ bookmaker','n/a','-',' '):
   assert winner({**fixture,'priceInfo':{**offer,'sides':[{'price':1.8,'bookmaker':placeholder},{'price':2.1,'bookmaker':placeholder}]}},sport,now)==2
 for status in ('completed','cancelled','unknown',''):
  assert winner({'status':status},sport,now)==0
# Basketball now uses the production selector, which requires a verified
# row-bound source and the displayed pair (not an anonymous generic quote).
for status in ('scheduled','live'):
 kickoff=now+dt.timedelta(hours=2) if status=='scheduled' else now-dt.timedelta(hours=3)
 row={'id':'test-basketball-1','provider':'FixtureSource','aId':'a','bId':'b','date':kickoff.astimezone(TZ).date().isoformat(),'status':status,'start':kickoff.isoformat(),'prices':[1.8,2.1]}
 quote={'market':'match_winner','provider':'Example','source':'https://example.com/match/1','identityVerified':True,'sameBookmaker':True,'phase':'prematch' if status=='scheduled' else 'live','checkedAt':fresh_stamp,'sides':[{'price':1.8,'bookmaker':'Example'},{'price':2.1,'bookmaker':'Example'}],'rowBinding':{k:row[k] for k in ('id','provider','aId','bId','start')}}
 assert winner(dict(row,priceInfo=quote),'basketball',now)==0
 assert winner(dict(row,priceInfo=dict(quote,checkedAt=old_stamp)),'basketball',now)==1
 assert winner(dict(row,priceInfo=dict(quote,checkedAt=old_stamp),priceQuotes=[quote]),'basketball',now)==0
 for patch in (dict(checkedAt=future_stamp),dict(checkedAt='2026-11-27T11:55:00'),dict(phase='closing'),dict(phase='live' if status=='scheduled' else 'prematch'),dict(observationBasis='last_price_change'),dict(identityVerified=False),dict(sameBookmaker=False),dict(sides=5),dict(source=None),dict(rowBinding=dict(quote['rowBinding'],bId='wrong')),dict(sides=[dict(price=1.8,bookmaker='Other'),quote['sides'][1]]),dict(sides=[dict(price=True,bookmaker='Example'),quote['sides'][1]])):
  assert winner(dict(row,priceInfo=dict(quote,**patch)),'basketball',now)==2,patch
 for placeholder in ('unknown','not disclosed','not_disclosed','ไม่ระบุ bookmaker','n/a','-',' ','TBD'):
  bad=dict(quote,sides=[dict(price=1.8,bookmaker=placeholder),dict(price=2.1,bookmaker=placeholder)])
  assert winner(dict(row,priceInfo=bad),'basketball',now)==2,placeholder
 assert winner(dict(row,priceInfo=quote,prices=[None,None]),'basketball',now)==2
 assert winner({'status':status},'basketball',now)==0
 for final_status in ('completed','cancelled','unknown',''):
  assert winner(dict(row,status=final_status,priceInfo=quote),'basketball',now)==0
print('PASS basketball fallback uses the production selector and exact quote binding')
# Basketball fixtures must pass the real active identity and date gate.
assert ns['basketball_active']({'id':'b','aId':'a','bId':'b','status':'scheduled','date':day.isoformat(),'start':(now+dt.timedelta(hours=1)).isoformat()},now)
assert winner({'id':'b','aId':'a','bId':'a','status':'scheduled','date':day.isoformat(),'start':(now+dt.timedelta(hours=1)).isoformat()},'basketball',now)==0
# Football fallback recovery is stage-bound and not triggered by stale fixture status.
for status in ('scheduled','live'):
 kickoff=now+dt.timedelta(hours=1) if status=='scheduled' else now-dt.timedelta(hours=3)
 row={'id':'test-football-1','a':'Alpha','b':'Beta','prices':[1.8,2.1],'aId':'a','bId':'b','date':kickoff.astimezone(TZ).date().isoformat(),'status':status,'start':kickoff.isoformat()}
 q={**offer,'phase':'prematch' if status=='scheduled' else 'live','stage':'prematch' if status=='scheduled' else 'inplay','period':'match' if status=='scheduled' else 'match-inplay','checkedAt':fresh_stamp,'rowBinding':{k:row[k] for k in ('id','aId','bId','start')}}
 assert winner(dict(row,priceInfo=q),'football',now)==0
 for patch in (dict(phase='live' if status=='scheduled' else 'prematch'),dict(period='half-1'),dict(conflict=True),dict(rowBinding=dict(q['rowBinding'],bId='wrong'))):
  assert winner(dict(row,priceInfo=dict(q,**patch)),'football',now)==2,patch
 assert winner(dict(row,priceInfo=dict(q,checkedAt=(kickoff-dt.timedelta(minutes=1)).isoformat())),'football',now)==(2 if status=='live' else 2)
 assert winner(dict(row,sourceConflicts=True,priceInfo=q),'football',now)==0
 assert winner(dict(row,start=(now-dt.timedelta(hours=5)).isoformat()),'football',now)==0
 assert winner(dict(row,kickoffConfirmed=False),'football',now)==0
print('PASS football fallback rejects incompatible stage, disputed fixtures and overdue status')
# The fallback must not mark volleyball healthy from an invalid current offer.
for status in ('scheduled','live'):
 kickoff=now+dt.timedelta(hours=1) if status=='scheduled' else now-dt.timedelta(minutes=30)
 vrow={'id':'v','aId':'a','bId':'b','start':kickoff.isoformat(),'status':status}
 vquote={**offer,'phase':'prematch' if status=='scheduled' else 'live','checkedAt':fresh_stamp,'rowBinding':{k:vrow[k] for k in ('id','aId','bId','start')}}
 assert winner(dict(vrow,priceInfo=vquote),'volleyball',now)==0
 for patch in (dict(phase='live' if status=='scheduled' else 'prematch'),dict(period='set-1'),dict(conflict=True),dict(bookmakerStatus='not_disclosed'),dict(rowBinding=dict(vquote['rowBinding'],bId='wrong')),dict(sides=[dict(price=1.8,bookmaker='TBD'),dict(price=2.1,bookmaker='TBD')])):
  assert winner(dict(vrow,priceInfo=dict(vquote,**patch)),'volleyball',now)==2,patch
 assert winner(dict(vrow,sourceConflicts=['disputed'],priceInfo=vquote),'volleyball',now)==2
 assert winner(dict(vrow,priceQuotes=5),'volleyball',now)==2
print('PASS automatic volleyball fallback uses strict current winner evidence')
# Gap-weighted detail requests retain sport rotation and the original hard slot limit.
details=[('football','healthy'),('football','missing'),('basketball','stale'),('basketball','healthy')]
weights={details[1]:2,details[2]:1}
assert ns['select_jobs']([],details,set(details),2,age,lambda j:weights.get(j,0))==[details[1],details[2]]

# Recovery reports compare only the same active fixture IDs.
metrics=ns['recovery_metrics']({'a':2,'b':1,'c':0,'d':2,'gone':1},{'a':0,'b':0,'c':1,'d':1,'new':2})
assert metrics=={'comparableMatches':4,'missingBefore':2,'staleBefore':1,'missingAfter':0,'staleAfter':2,'missingToFresh':1,'staleToFresh':1,'freshToGap':1,'notComparableBefore':1,'notComparableAfter':1}
assert all(v==0 for v in ns['recovery_metrics']({},{}).values())
seeds=[(sport,sport+'-home') for sport in sports]+[('football','football-league')]*5
assert ns['fair_jobs'](seeds,0,age)==[]
assert len(ns['fair_jobs'](seeds,2,age))==2
assert {j[0] for j in ns['fair_jobs'](seeds,4,age)}==set(sports)

# HTTP denial is respected without changing URLs or retrying the blocked host.
blocked=ns['blocked_status'];active=ns['cooldown_active'];pause=ns['set_cooldown']
assert blocked('HTTP Error 403: Forbidden')==403
assert blocked('HTTP Error 429: Too Many Requests')==429
assert blocked('Source Retry-After is active; retaining previous evidence')==429
assert blocked('HTTP Error 503: Service Unavailable') is None
state={};assert not active(state,now)
pause(state,403,now);assert active(state,now+dt.timedelta(hours=23))
assert not active(state,now+dt.timedelta(hours=24))
old=state.copy();pause(state,429,now+dt.timedelta(minutes=1));assert state==old
pause(state,429,now+dt.timedelta(hours=24));assert active(state,now+dt.timedelta(hours=24,minutes=59))
assert not active(state,now+dt.timedelta(hours=25))
assert not active({'until':'invalid'},now)
assert not active({'until':'2026-11-28T23:00:00'},now)
def candidate(mid,gap,stamp='',d=day.isoformat()):
 return (0 if d==day.isoformat() else 1,stamp,mid,d,[],{}, {},'category',gap)
candidates=[candidate('old-complete',0),candidate('missing-1',4,'2026-11-27T11:00:00'),candidate('missing-2',3),candidate('tomorrow',5,d=(day+dt.timedelta(days=1)).isoformat())]
ordered=M['hourly_order'](candidates,day,4)
assert [x[0] for x in ordered]==['missing-1','old-complete','missing-2','tomorrow']
assert all(len(x)==6 for x in ordered)
assert M['hourly_order'](candidates,day,0)==[]
assert len(M['hourly_order'](candidates,day,2))==2

# A saturated current-day board must not starve the next three dates.
future_dates=[(day+dt.timedelta(days=i)).isoformat() for i in (1,2,3)]
busy=[candidate('current-'+str(i),5) for i in range(100)]
future=[candidate('future-'+str(i)+'-'+str(j),3,d=d)
        for i,d in enumerate(future_dates,1) for j in range(10)]
queue=M['hourly_order'](busy+future,day,30)
assert len(queue)==30 and len({x[0] for x in queue})==30
assert [queue[i][1] for i in (9,19,29)]==future_dates
assert sum(x[1]==day.isoformat() for x in queue)==27
assert queue[9][0]=='future-1-0' and queue[19][0]=='future-2-0'
assert all(x[1]==day.isoformat() for x in M['hourly_order'](busy+future,day,9))
assert len(M['hourly_order'](busy,day,30))==30
assert len(M['hourly_order'](future,day,30))==30
small=M['hourly_order'](busy+future[:1],day,30)
assert len(small)==30 and sum(x[1]!=day.isoformat() for x in small)==1
assert M['hourly_order'](busy+future,day,0)==[]
assert len(M['hourly_order'](busy[:1]+future[:1],day,30))==2
# Duplicate IDs must not spend two source requests or bind conflicting rows.
assert len(M['hourly_order']([candidates[0],candidates[0]],day,4))==1
assert M['hourly_order']([candidates[0],candidate('old-complete',1,d=future_dates[0])],day,4)==[]
print('PASS tennis future date rotation: capped slots, no duplicates, three future dates and unused capacity reuse')
# V13: reserve at most 10% of planned slots for eligible untimed pairs,
# while preserving the future-day slots and the total request cap.
untimed=[candidate('untimed-'+str(i),2) for i in range(10)]
untimed_ids={x[2] for x in untimed}
queue=M['hourly_order'](busy+future+untimed,day,30,untimed_ids)
assert len(queue)==len({x[0] for x in queue})==30
assert [queue[i][0] for i in (0,10,20)]==['untimed-0','untimed-1','untimed-2']
assert [queue[i][1] for i in (9,19,29)]==future_dates
assert M['hourly_order'](busy+future,day,30,set())==M['hourly_order'](busy+future,day,30)
assert len(M['hourly_order'](untimed,day,30,untimed_ids))==10
assert M['hourly_order'](untimed,day,0,untimed_ids)==[]
print('PASS: untimed A/B recovery reservation, future rotation, unique IDs and spare-capacity reuse')


for name in ['run-github-refresh.py','refresh-market-odds.py','refresh-sports-context.py','refresh-sports-odds-fallback.py','report-odds-freshness.py','publish-github-data.py']:
 p=ROOT/'scripts'/name;compile(p.read_text(),str(p),'exec')
runner=(ROOT/'scripts/run-github-refresh.py').read_text()
assert "refresh_hourly_sports(fixtures=not full)" in runner
assert "'scripts/refresh-market-odds.py','--hourly'" in runner
assert runner.index("'scripts/refresh-market-odds.py','--hourly'")<runner.index("'scripts/build-odds-history.py'")<runner.index("'scripts/report-odds-freshness.py'")
print('PASS: hourly tennis queue, per-market real freshness for all five sports, no stale/opening/future quote masquerading as new, Python syntax and ordered hourly history generation.')

# Complete coverage must not be inflated by isolated, stale or incomparable selections.
paired={**base,'period':'match','unit':'winner','line':'','source':'test','provider':'test','selection':'A'}
def complete_report(records,market='moneyline',ids=None):
 return R['summarize'](records,{'a','b'} if ids is None else ids,now)[market]
other={**paired,'selection':'B','price':2.1}
assert complete_report([paired])['matchesWithCompleteFreshPrices']==0
assert complete_report([paired,other])['completeFreshCoveragePct']==50.0
assert complete_report([paired,other])['completeFreshCoverageStatus']=='below_target'
assert complete_report([paired,other],ids={'a'})['completeFreshCoverageStatus']=='meets_target'
assert complete_report([paired,{**other,'bookmaker':'Book B'}])['matchesWithCompleteFreshPrices']==0
assert complete_report([paired,{**other,'checkedAt':'2026-11-27T11:54:00+07:00'}])['matchesWithCompleteFreshPrices']==0
assert complete_report([paired,{**other,'checkedAt':old_stamp}])['matchesWithCompleteFreshPrices']==0
assert complete_report([paired,{**other,'provider':'other'}])['matchesWithCompleteFreshPrices']==0
assert complete_report([paired,{**other,'period':'set1'}])['matchesWithCompleteFreshPrices']==0
assert complete_report([paired,{**other,'phase':'opening'}])['matchesWithCompleteFreshPrices']==0
assert complete_report([paired,{**other,'stage':'inplay'}])['matchesWithCompleteFreshPrices']==0
assert complete_report([{**paired,'bookmaker':None},{**other,'bookmaker':None}])['matchesWithCompleteFreshPrices']==0

# Unknown and undisclosed bookmakers cannot make up a verified A/B or 1X2 pair.
for placeholder in ('unknown',' UNKNOWN ','not disclosed','not_disclosed','N/A','-','ไม่ระบุ Bookmaker',' ',None,123):
 fake=[{**paired,'bookmaker':placeholder},{**other,'bookmaker':placeholder}]
 assert complete_report(fake)['matchesWithFreshNamedBookmaker']==0
 assert complete_report(fake)['matchesWithCompleteFreshPrices']==0
 assert complete_report(fake)['matchesWithFreshPrices']==1
 audit=R['tennis_winner_audit'](fake,{'a'},now)
 assert audit['completeFreshMatches']==0 and audit['missingCompleteMatches']==1
 livefake=[{**q,'phase':'live'} for q in fake]
 assert R['inplay_summary'](livefake,{'a'},{'a'},now,True)['markets']['moneyline']['freshNamedBookmakers']==0
 threefake=[{**paired,'market':'1x2','selection':sel,'bookmaker':placeholder} for sel in ('A','X','B')]
 assert complete_report(threefake,'1x2')['matchesWithCompleteFreshPrices']==0
assert complete_report([{**paired,'bookmaker':' Book A '},{**other,'bookmaker':'BOOK A'}])['matchesWithCompleteFreshPrices']==1

three=[{**paired,'market':'1x2','selection':sel} for sel in ('A','B','X')]
assert complete_report(three[:2],'1x2')['matchesWithCompleteFreshPrices']==0
assert complete_report(three,'1x2')['matchesWithCompleteFreshPrices']==1
totals=[{**paired,'market':'totals','unit':'games','line':20.5,'selection':'Over'},{**other,'market':'totals','unit':'games','line':21.5,'selection':'Under'}]
assert complete_report(totals,'totals')['matchesWithCompleteFreshPrices']==0
assert complete_report([totals[0],{**totals[1],'line':20.5}],'totals')['matchesWithCompleteFreshPrices']==1
assert complete_report([],ids=set())['completeFreshCoveragePct'] is None
assert complete_report([],'correctScore')['matchesWithCompleteFreshPrices'] is None

# Tennis source access denial and Retry-After must not be bypassed or shortened.
pause_until=M['source_pause_until']
epoch=now.timestamp()
assert pause_until(403,None,epoch)==epoch+86400
assert pause_until(429,None,epoch)==epoch+3600
assert pause_until(429,'60',epoch)==epoch+3600
assert pause_until(429,'7200',epoch)==epoch+7200
assert pause_until(403,'invalid',epoch)==epoch+86400
assert pause_until(429,'inf',epoch)==epoch+3600
assert pause_until(429,'nan',epoch)==epoch+3600
assert pause_until(500,None,epoch) is None
from email.utils import format_datetime
assert pause_until(429,format_datetime(now+dt.timedelta(hours=2)),epoch)==epoch+7200
print('PASS: TennisExplorer access-denial and Retry-After pause policy.')

jitter=dt.datetime(2026,11,29,17,59,tzinfo=TZ);jday=jitter.date()
assert eligible({'checkedAt':'2026-11-29T17:00:00+07:00'},jday,jday,jitter)
assert eligible({'checkedAt':'2026-11-29T10:04:00Z'},jday,jday,jitter)
assert not eligible({'checkedAt':'2026-11-29T17:04:01+07:00'},jday,jday,jitter)
assert not eligible({'lastAttemptAt':'2026-11-29T17:00:00+07:00','lastError':'temporary'},jday,jday,jitter)
assert eligible({'lastAttemptAt':'2026-11-29T16:59:00+07:00','lastError':'temporary'},jday,jday,jitter)
assert not eligible({'checkedAt':'2026-11-29T18:00:00+07:00'},jday,jday,jitter)
assert not eligible({'checkedAt':'2026-11-29T17:00:00'},jday,jday,jitter)
assert not eligible({'checkedAt':'invalid'},jday,jday,jitter)
assert not eligible({'checkedAt':'2026-11-27T00:00:00+07:00'},jday-dt.timedelta(days=2),jday,jitter)
assert not eligible({'checkedAt':'2026-11-29T16:59:00+07:00','lastAttemptAt':'2026-11-29T17:30:00+07:00'},jday,jday,jitter)

# Tennis A/B completeness requires one full-match bookmaker pair.
complete=M['complete_winner']
def winner_market(books,period='match'):
 return {'moneyline':[{'period':period,'bookmakers':[{'name':'Book A','selections':{k:{'price':v} for k,v in b.items()}} for b in books]}]}
assert complete(winner_market([{'A':1.8,'B':2.1}]))
assert not complete(winner_market([{'A':1.8}]))
assert not complete(winner_market([{'B':2.1}]))
assert not complete(winner_market([{'A':1.8},{'B':2.1}]))
assert not complete(winner_market([{'A':1.8,'B':2.1}],'set-1'))
assert not complete(winner_market([{'A':True,'B':2.1}]))
assert not complete(winner_market([{'A':1,'B':2.1}]))
assert not complete({})
print('PASS: complete tennis A/B winner pair validation.')



# Source-response diagnosis must be computed before retaining historical prices.
outcome=M['winner_source_outcome'];tally=M['tally_source_outcome']
empty={'markets':{'moneyline':[]}}
def no_price(offers):
 return {**empty,'marketStatus':{'moneyline':{'reportedOffers':offers}}}
cases=[
 (no_price(0),None,'source_reports_zero'),
 (no_price(5),None,'advertised_but_unparsed'),
 (no_price(None),None,'unconfirmed_no_quotes'),
 (no_price(True),None,'unconfirmed_no_quotes'),
 ({'markets':winner_market([{'A':1.8,'B':2.1}])},None,'complete_ab'),
 ({'markets':winner_market([{'A':1.8}])},None,'partial_or_nonmatch_ab'),
 ({'markets':winner_market([{'A':1.8,'B':2.1}],'set-1')},None,'partial_or_nonmatch_ab'),
 (None,{'error':'Source participant identity mismatch; quote rows rejected'},'identity_rejected'),
 (None,{'error':'HTTP Error 429'},'rate_limited'),
 (None,{'error':'HTTP Error 403'},'access_denied'),
 (None,{'error':'Timeout'},'request_or_parse_error')]
diagnosis={}
for result,error,expected in cases:
 assert outcome(result,error)==expected
 tally(diagnosis,'women-singles','scheduled',expected)
assert sum(diagnosis['winnerSourceOutcomes'].values())==len(cases)
assert diagnosis['winnerByCategory']['women-singles']==diagnosis['winnerSourceOutcomes']
assert diagnosis['winnerByFixtureStatus']['scheduled']==diagnosis['winnerSourceOutcomes']
assert diagnosis['winnerSourceOutcomes']['unconfirmed_no_quotes']==2
# An earlier retained quote never alters a recorded source-zero observation.
raw=no_price(0)
before=outcome(raw)
raw['markets']={'moneyline':winner_market([{'A':1.8,'B':2.1}])['moneyline']}
assert before=='source_reports_zero'
print('PASS: current TennisExplorer winner source outcomes, category/status partitions and retained-price isolation.')

# Known start and newly visible listing prices receive bounded urgent priority.
priority=M['winner_priority']
row=[None]*17;row[1]='12:00';row[5]='scheduled';row[11]='Thailand';row[16]={'freshPrices':[1.8,2.1],'checkedAt':fresh_stamp}
unknown=list(row);unknown[1]=None
assert priority({},row,now)>priority({},unknown,now)>0
assert priority({'winnerComplete':True,'winnerCheckedAt':fresh_stamp},row,now)<priority({},row,now)
stale=list(row);stale[16]={**row[16],'checkedAt':old_stamp}
assert priority({},stale,now)==priority({},unknown,now)-12
terminal=list(row);terminal[5]='completed'
assert priority({},terminal,now)==0
assert not complete({'moneyline':[{'period':'match','bookmakers':[{'name':'unknown','selections':{'A':{'price':1.8},'B':{'price':2.1}}}]}]})
print('PASS: bounded known-start winner recovery priority and elapsed scheduler.')

# Secondary-market recovery uses only recent source evidence, not retained prices.
secondary=M['secondary_market_priority']
evidence={'checkedAt':fresh_stamp,'outcomes':{'totals':'advertised_but_unparsed','setHandicap':'partial_or_unnamed_pair','gameHandicap':'source_reports_zero'}}
old={'lastSourceMarketOutcomes':evidence,'winnerComplete':True,'winnerCheckedAt':fresh_stamp}
assert secondary(old,now)==5
assert priority(old,row,now)==priority({'winnerComplete':True,'winnerCheckedAt':fresh_stamp},row,now)+5
assert secondary({'lastSourceMarketOutcomes':{**evidence,'outcomes':dict.fromkeys(('totals','setHandicap','gameHandicap'),'advertised_but_unparsed')}},now)==9
assert secondary({'lastSourceMarketOutcomes':{**evidence,'checkedAt':(now-dt.timedelta(days=2)).isoformat()}},now)==0
assert secondary({'lastSourceMarketOutcomes':{**evidence,'checkedAt':(now+dt.timedelta(minutes=1)).isoformat()}},now)==0
assert secondary({'lastSourceMarketOutcomes':{**evidence,'checkedAt':'invalid'}},now)==0
assert secondary({'lastSourceMarketOutcomes':{**evidence,'outcomes':{'totals':[],'setHandicap':'identity_rejected','gameHandicap':'source_reports_zero'}}},now)==0
assert secondary({'markets':{'totals':1,'handicap':1}},now)==0
assert priority(old,terminal,now)==0
print('PASS: bounded evidence-based secondary tennis market recovery, stale and invalid evidence excluded.')


# Provider audit never combines partial quotes across sources or observations.
audit=R['tennis_winner_audit']
def aq(mid,side,provider='TennisExplorer',stamp=fresh_stamp,**kw):
 return {**base,'matchId':mid,'selection':side,'period':'match','unit':'winner','provider':provider,'checkedAt':stamp,**kw}
ar=[aq('a','A'),aq('a','B'),aq('b','A'),aq('b','B','MoviOdds'),aq('c','A','MoviOdds'),aq('c','B','MoviOdds'),aq('d','A',stamp=old_stamp),aq('d','B',stamp=old_stamp),aq('e','A'),aq('e','B',stamp='2026-11-27T11:56:00+07:00'),aq('f','A',phase='opening'),aq('f','B'),aq('outside','A'),aq('outside','B')]
report=audit(ar,set('abcdef'),now)
assert report['fixtureCount']==6 and report['completeFreshMatches']==2
assert report['targetPct']==80 and report['stretchTargetPct']==91.2
assert report['completeStaleMatches']==1 and report['missingCompleteMatches']==3
assert report['recoveryMatchIds']==['b','d','e','f']
assert report['providers']['tennisexplorer']['exclusiveFreshMatches']==1
assert report['providers']['moviodds']['exclusiveFreshMatches']==1
assert audit([],set(),now)['coveragePct'] is None
print('PASS: provider-separated complete A/B freshness audit.')


# Compare only identical fixture IDs; additions/removals are not recovery.
compare=R['recovery_comparison']
assert compare({'fixtureIds':['a','b','c','gone'],'recoveryMatchIds':['a','b','gone']},{'fixtureIds':['a','b','c','new'],'recoveryMatchIds':['b','c','new']})=={'comparableMatches':3,'recovered':1,'regressed':1,'stillMissing':1,'newFixtures':1,'removedFixtures':1}
assert all(v==0 for v in compare({},{}).values())
print('PASS: same-fixture hourly recovery comparison.')

# Gap categories partition every uncovered fixture.
gaps=audit(ar,set('abcdef'),now)['gapReasons']
assert gaps=={'noValidCurrentObservation':0,'partialOrUnpairedOnly':3,'completeButStale':1}
assert audit([],{'missing'},now)['gapReasons']['noValidCurrentObservation']==1
print('PASS: mutually exclusive winner gap reasons.')

# Duplicate candidates are advisory and do not merge different events.
dup=R['fixture_duplicate_audit']
assert dup({'matches':[['a',0,1,2,3],['a',0,1,2,3],['b',0,1,3,2],['c',0,2,2,3]]})=={'repeatedFixtureIds':['a'],'candidateGroups':[['a','b']],'candidateGroupCount':1,'candidateMatchCount':2}
assert dup({'matches':[]})['candidateMatchCount']==0
print('PASS: tennis duplicate fixture diagnostics.')


# Identity evidence is actionable without accepting an ambiguous price.
P=runpy.run_path(str(ROOT/'scripts/market-parser.py'))
from lxml import html as identity_html
players=[{'url':P['BASE']+'/player/alpha/'},{'url':P['BASE']+'/player/beta/'}]
def scoreboard(a,b):
 return '<table class="gDetail"><thead><tr>'+''.join('<th class="plName">'+''.join('<a href="/player/'+p+'/">'+p+'</a>' for p in side)+'</th>' for side in (a,b))+'</tr></thead></table>'
def identity_check(body):
 return P['sides'](identity_html.fromstring('<div>'+body+'</div>'),players)
correct=scoreboard(['alpha'],['beta'])
assert identity_check(correct)[0]==[0,1]
assert identity_check(correct+correct)[0]==[0,1]
assert identity_check(scoreboard(['beta'],['alpha']))[0]==[1,0]
for body,reason in [('', 'scoreboard_missing'),(scoreboard(['alpha'],[]),'source_participant_missing'),(scoreboard(['alpha'],['gamma']),'participant_set_mismatch'),(scoreboard(['alpha'],[])+scoreboard([],['beta']),'conflicting_or_incomplete_scoreboards'),(correct+scoreboard(['beta'],['alpha']),'conflicting_or_incomplete_scoreboards')]:
 try:identity_check(body);raise AssertionError('Ambiguous scoreboard accepted')
 except P['ParticipantIdentityError'] as e:
  assert e.identity_evidence['reason']==reason
  assert e.identity_evidence['expected']==[[P['BASE']+'/player/alpha/'],[P['BASE']+'/player/beta/']]
print('PASS: explicit identity evidence, repeated identical scoreboards, reverse orientation and strict rejection of ambiguous participants.')

# Doubles must match all four exact members, with A/B orientation preserved.
teams=[{'url':P['BASE']+'/doubles-team/alpha/beta/'},{'url':P['BASE']+'/doubles-team/gamma/delta/'}]
def doubles_check(body):
 return P['sides'](identity_html.fromstring('<div>'+body+'</div>'),teams)
assert doubles_check(scoreboard(['beta','alpha'],['delta','gamma']))[0]==[0,1]
assert doubles_check(scoreboard(['gamma','delta'],['alpha','beta']))[0]==[1,0]
for body,reason in [(scoreboard(['alpha'],['gamma','delta']),'participant_set_mismatch'),(scoreboard(['alpha','gamma'],['beta','delta']),'participant_set_mismatch'),(scoreboard(['alpha'],['gamma'])+scoreboard(['beta'],['delta'])+scoreboard(['alpha'],['gamma']),'conflicting_or_incomplete_scoreboards')]:
 try:doubles_check(body);raise AssertionError('Unverified doubles accepted')
 except P['ParticipantIdentityError'] as e:
  proof=e.identity_evidence
  assert proof['reason']==reason and proof['scoreboardCount']==len(proof['scoreboards'])
  assert all(len(board)==2 for board in proof['scoreboards'])
  if proof['scoreboardCount']==3:
   assert proof['observed']==proof['expected'] and proof['scoreboards'][0]!=proof['expected']
print('PASS: four-member doubles identity, reverse side mapping and scoreboard-specific rejection evidence.')

# Extract only pure backoff helpers; no provider requests or shared state writes.
import math,email.utils
p=ROOT/'scripts/refresh-sports-context.py';tree=ast.parse(p.read_text())
helpers=[n for n in tree.body if isinstance(n,ast.FunctionDef) and n.name in ('retry_after_deadline','extend_host_backoff')]
backoff_ns={'math':math,'email':email};exec(compile(ast.Module(body=helpers,type_ignores=[]),str(p),'exec'),backoff_ns)
deadline=backoff_ns['retry_after_deadline'];extend=backoff_ns['extend_host_backoff']
clock=1796010000
assert deadline('7200',clock)==clock+7200
assert deadline('120',clock)==clock+120
assert deadline(email.utils.formatdate(clock+86400,usegmt=True),clock)==clock+86400
for bad in (None,'','NaN','inf','-inf','-3','0','invalid','1e999',email.utils.formatdate(clock-10,usegmt=True)):
 assert deadline(bad,clock)==clock+3600,bad
limits={}
assert extend(limits,'provider-a',clock+7200)==clock+7200
assert extend(limits,'provider-a',clock+120)==clock+7200
assert extend(limits,'provider-b',clock+300)==clock+300
assert extend(limits,'provider-a',clock+86400)==clock+86400
assert limits['provider-b']['retryAfter']==clock+300
print('PASS: Retry-After parsing, invalid header fallback, host isolation and monotonic concurrent backoff.')

# Reproduce verified TennisExplorer split-team shape recorded by live collector.
split=scoreboard(['alpha'],['gamma'])+scoreboard(['beta'],['delta'])
assert doubles_check(split)[0]==[0,1]
assert doubles_check(scoreboard(['gamma'],['alpha'])+scoreboard(['delta'],['beta']))[0]==[1,0]
assert len(doubles_check(split)[1][0])==2 and len(doubles_check(split)[1][1])==2
for body in [scoreboard(['alpha'],['gamma'])+scoreboard(['delta'],['beta']),scoreboard(['alpha'],['gamma'])+scoreboard(['alpha'],['delta']),scoreboard(['alpha'],[])+scoreboard(['beta'],['gamma','delta']),split+scoreboard(['alpha'],['gamma']),scoreboard(['alpha','beta'],['gamma','delta'])+scoreboard(['alpha'],['gamma'])]:
 try:doubles_check(body);raise AssertionError('Conflicting or partial split teams accepted')
 except P['ParticipantIdentityError']:pass
# Anonymization is unnecessary for publicly listed athlete URLs; use the recorded source evidence.
recorded=[{"id":"te-3390233","expected":[["https://www.tennisexplorer.com/player/bagnis/","https://www.tennisexplorer.com/player/zeballos-9936c/"],["https://www.tennisexplorer.com/player/inostroza/","https://www.tennisexplorer.com/player/zuniga-d5eff/"]],"boards":[[["https://www.tennisexplorer.com/player/bagnis/"],["https://www.tennisexplorer.com/player/inostroza/"]],[["https://www.tennisexplorer.com/player/zeballos-9936c/"],["https://www.tennisexplorer.com/player/zuniga-d5eff/"]]]},{"id":"te-3390969","expected":[["https://www.tennisexplorer.com/player/brancaccio-a1afd/","https://www.tennisexplorer.com/player/oz-08ffe/"],["https://www.tennisexplorer.com/player/akli-4d6c8/","https://www.tennisexplorer.com/player/rencheli-7a759/"]],"boards":[[["https://www.tennisexplorer.com/player/brancaccio-a1afd/"],["https://www.tennisexplorer.com/player/akli-4d6c8/"]],[["https://www.tennisexplorer.com/player/oz-08ffe/"],["https://www.tennisexplorer.com/player/rencheli-7a759/"]]]},{"id":"te-3389905","expected":[["https://www.tennisexplorer.com/player/candiotto-f4160/","https://www.tennisexplorer.com/player/tran-40ae7/"],["https://www.tennisexplorer.com/player/gomez-pezuela-cano/","https://www.tennisexplorer.com/player/perez-alarcon/"]],"boards":[[["https://www.tennisexplorer.com/player/candiotto-f4160/"],["https://www.tennisexplorer.com/player/gomez-pezuela-cano/"]],[["https://www.tennisexplorer.com/player/tran-40ae7/"],["https://www.tennisexplorer.com/player/perez-alarcon/"]]]},{"id":"te-3389913","expected":[["https://www.tennisexplorer.com/player/alvarez-valdes/","https://www.tennisexplorer.com/player/flores-d3104/"],["https://www.tennisexplorer.com/player/ambrogi/","https://www.tennisexplorer.com/player/gomez-0d12e/"]],"boards":[[["https://www.tennisexplorer.com/player/alvarez-valdes/"],["https://www.tennisexplorer.com/player/ambrogi/"]],[["https://www.tennisexplorer.com/player/flores-d3104/"],["https://www.tennisexplorer.com/player/gomez-0d12e/"]]]},{"id":"te-3390423","expected":[["https://www.tennisexplorer.com/player/alves-4adf9/","https://www.tennisexplorer.com/player/andrade-da-silva/"],["https://www.tennisexplorer.com/player/rodriguez-7e5a8/","https://www.tennisexplorer.com/player/rodriguez-rodriguez-ad3a3/"]],"boards":[[["https://www.tennisexplorer.com/player/alves-4adf9/"],["https://www.tennisexplorer.com/player/rodriguez-7e5a8/"]],[["https://www.tennisexplorer.com/player/andrade-da-silva/"],["https://www.tennisexplorer.com/player/rodriguez-rodriguez-ad3a3/"]]]}]
for example in recorded:
 expected=[{'members':[{'url':u} for u in side]} for side in example['expected']]
 body=''.join(scoreboard(*[[url.rstrip('/').rsplit('/',1)[-1] for url in side] for side in board]) for board in example['boards'])
 assert P['sides'](identity_html.fromstring('<div>'+body+'</div>'),expected)[0]==[0,1],example['id']
print('PASS: verified split doubles layout, exact four-member orientation, and malformed split rejection.')


# End-to-end parser regression: split scoreboard identity must orient actual
# bookmaker selections, handicap lines and correct scores, not just sides().
# Synthetic test prices, not actual provider observations.
def synthetic_market(tab,line=None,prices=(1.8,2.1)):
 cells='<td><a><span class="t">SyntheticBook</span></a></td>'
 if line is not None:cells+='<td>'+line+'</td>'
 for i,price in enumerate(prices,1):
  if price is not None:cells+='<td class="k'+str(i)+'"><div class="odds-in">'+str(price)+'</div></td>'
 return '<div id="oddsMenu-'+str(tab)+'-data"><table><tbody><tr>'+cells+'</tr></tbody></table></div>'
market_html=synthetic_market(1)+synthetic_market(2,'22.5')+synthetic_market(3,'-2.5')+synthetic_market(4,'2:0',(3.1,None))
checked='2026-11-30T17:38:00+07:00'
for board,reverse in [(split,False),(scoreboard(['gamma'],['alpha'])+scoreboard(['delta'],['beta']),True)]:
 body=('<div>'+board+market_html+'</div>').encode()
 parsed=P['parse'](body,teams,'te-synthetic-split',checked)
 assert parsed['sourceOrder']==([1,0] if reverse else [0,1])
 assert parsed['checkedAt']==checked
 assert parsed['participantProof']==[[P['BASE']+'/player/'+s+'/' for s in names] for names in (('alpha','beta'),('delta','gamma'))]
 assert parsed['sourceHash']==__import__('hashlib').sha256(body).hexdigest()
 def quotes(family):
  return parsed['markets'][family][0]['bookmakers'][0]['selections']
 assert (quotes('moneyline')['A']['price'],quotes('moneyline')['B']['price'])==((2.1,1.8) if reverse else (1.8,2.1))
 assert (quotes('handicap')['A']['price'],quotes('handicap')['B']['price'])==((2.1,1.8) if reverse else (1.8,2.1))
 assert parsed['markets']['handicap'][0]['line']==('2.5' if reverse else '-2.5')
 assert (quotes('totals')['Over']['price'],quotes('totals')['Under']['price'])==(1.8,2.1)
 assert quotes('correctScore')['0:2' if reverse else '2:0']['price']==3.1
bad=('<div>'+scoreboard(['alpha'],['gamma'])+scoreboard(['delta'],['beta'])+market_html+'</div>').encode()
try:P['parse'](bad,teams,'te-synthetic-invalid',checked);raise AssertionError('Ambiguous split identity must reject all market rows')
except P['ParticipantIdentityError']:pass
print('PASS: end-to-end split doubles market orientation, identity proof, source hash, and rejection before price extraction.')

# Status breakdown uses the identical strict market grouping, never changes
# the official all-fixture denominator, and cannot count duplicate IDs twice.
status_audit=R['primary_coverage_audit']
status_rows=[{'id':'a','status':'scheduled'},{'id':'b','status':'completed'},{'id':'c','status':'live'},{'id':'c','status':'scheduled'},{'id':'d','status':'unknown'},{'id':'a','status':'scheduled'}]
quotes=[{**base,'matchId':mid,'market':'1x2','selection':sel,'period':'match','unit':'winner','checkedAt':fresh_stamp} for mid in ('a','b') for sel in ('A','X','B')]
result=status_audit({'matches':status_rows},'football',quotes,set('abcd'),now)
assert result['allFixtures']=={'matches':4,'completeFreshMatches':2,'coveragePct':50.0,'targetPct':80,'shortfallMatches':2}
assert result['activeFixtures']['matches']==1 and result['activeFixtures']['completeFreshMatches']==1
assert result['byStatus']['conflicting']['matches']==1
assert sum(v['matches'] for v in result['byStatus'].values())==4
assert sum(v['completeFreshMatches'] for v in result['byStatus'].values())==2
assert status_audit({'matches':[]},'badminton',[],set(),now)['allFixtures']['coveragePct'] is None
tennis=status_audit({'matches':[['a',0,0,1,2,'scheduled']]},'tennis',[aq('a','A'),aq('a','B')],{'a'},now)
assert tennis['allFixtures']['targetPct']==80 and tennis['allFixtures']['completeFreshMatches']==1
assert tennis['activeFixtures']['targetPct']==80
# Confirm status grouping does not alter headline counts or the target.
headline=R['summarize'](quotes,set('abcd'),now)['1x2']
assert result['allFixtures']['completeFreshMatches']==headline['matchesWithCompleteFreshPrices']
assert result['allFixtures']['coveragePct']==headline['completeFreshCoveragePct']
assert result['allFixtures']['targetPct']==headline['completeFreshCoverageTargetPct']
assert status_audit({'matches':status_rows},'football',[q for q in quotes if q['selection']!='X'],set('abcd'),now)['allFixtures']['completeFreshMatches']==0
print('PASS: five-sport primary coverage by fixture status, duplicate conflicts, official denominator and target shortfall.')

# Operational goals use exact counts and retain missing-file uncertainty.
G=R['primary_goal']
for sport,target in [('tennis',90),('football',80),('basketball',80),('volleyball',80),('badminton',80)]:
 g=G(sport,result,True,True)
 assert g['targetPct']==target and g['allFixtures']['requiredFreshMatches']==4
 assert g['allFixtures']['shortfallMatches']==2 and g['allFixtures']['status']=='below_target'
 g=G(sport,result,True,False)
 assert g['allFixtures']['matches']==4 and g['allFixtures']['completeFreshMatches'] is None
 assert g['allFixtures']['coveragePct'] is None and g['allFixtures']['status']=='not_measured'
 assert G(sport,result,False,True)['allFixtures']['matches'] is None
a={'market':'moneyline','allFixtures':{'matches':487,'completeFreshMatches':214},'activeFixtures':{'matches':305,'completeFreshMatches':103},'byStatus':{}}
g=G('tennis',a,True,True)
assert g['allFixtures']['requiredFreshMatches']==439 and g['allFixtures']['shortfallMatches']==225
assert g['activeFixtures']['requiredFreshMatches']==275 and g['activeFixtures']['shortfallMatches']==172
assert G('badminton',status_audit({'matches':[]},'badminton',[],set(),now),True,True)['allFixtures']['status']=='not_measured'
print('PASS: operational goals, exact integer thresholds, missing archives and empty denominator.')

# Daily archive bridge: publish only complete, current and exact ordered identity.
B=runpy.run_path(str(ROOT/'scripts/bridge-daily-odds.py'))
bridge_now=dt.datetime(2026,11,30,12,tzinfo=dt.timezone.utc)
bridge_day='2026-11-30'
def bridge_fixture(mid='event'):
 return {'id':mid,'date':bridge_day,'status':'scheduled','start':'2026-11-30T14:00:00Z','a':'Alpha','b':'Beta','prices':[None,None]}
def bridge_quote(sel,**extra):
 return {**{'matchId':'event','a':'Alpha','b':'Beta','market':'1x2','period':'match','unit':'winner','line':'','selection':sel,'price':{'A':2.1,'X':3.2,'B':3.0}[sel],'provider':'API-Football','bookmaker':'Book','source':'https://www.api-football.com/','checkedAt':'2026-11-30T11:45:00Z','phase':'source_display','observationBasis':'provider_snapshot_update','sourceMatchId':'101'},**extra}
def bridge_run(quotes,row=None,sport='football'):
 doc={'sport':sport,'date':bridge_day,'matches':[row if row is not None else bridge_fixture()]}
 archive={'sport':sport,'date':bridge_day,'records':quotes}
 return B['bridge'](doc,archive,sport,bridge_day,bridge_now),doc['matches'][0]
qs=[bridge_quote(sel) for sel in ('A','X','B')]
stats,row=bridge_run(qs)
assert stats['updated']==1 and stats['filledOrCompleted']==1
assert row['prices']==[2.1,3.0] and row['priceInfo']['draw']==3.2
assert row['priceInfo']['checkedAt']=='2026-11-30T11:45:00+00:00'
assert bridge_run(qs,row)[0]['updated']==0
assert row['priceInfo']['stage']=='prematch' and row['priceInfo']['period']=='match'
# A complete-looking, newer but inconsistent daily quote cannot block an
# independently verified archive observation. Preserve the original clock.
for bad in ({'prices':[9.0,9.0]},{'priceInfo':{**row['priceInfo'],'stage':'inplay'}},{'priceInfo':{**row['priceInfo'],'period':'half-1'}},{'priceInfo':{**row['priceInfo'],'rowBinding':{'id':'wrong'}}}):
    stats,repaired=bridge_run(qs,{**row,**bad})
    assert stats['updated']==1 and repaired['prices']==[2.1,3.0]
    assert repaired['priceInfo']['checkedAt']=='2026-11-30T11:45:00+00:00'
for patch in ({'source':'https://example.test/'},{'sourceMatchId':None},{'sourceMatchId':'invalid'},{'stage':'inplay'},{'phase':'current'}):
    assert bridge_run([bridge_quote(k,**patch) for k in ('A','X','B')])[0]['updated']==0
assert bridge_run(qs,{**bridge_fixture(),'kickoffConfirmed':False})[0]['updated']==0
for invalid in [qs[:2],qs+[bridge_quote('A',price=2.2)], [*qs[:2],bridge_quote('B',bookmaker='Other')],[*qs[:2],bridge_quote('B',a='Beta',b='Alpha')],[*qs[:2],bridge_quote('B',checkedAt='2026-11-30T11:46:00Z')],[*qs[:2],bridge_quote('B',observationBasis='last_price_change')],[bridge_quote(k,checkedAt='2026-11-30T10:00:00Z') for k in ('A','X','B')],[bridge_quote(k,phase='live') for k in ('A','X','B')]]:
 assert bridge_run(invalid)[0]['updated']==0
for status in ('completed','live','cancelled'):
 assert bridge_run(qs,{**bridge_fixture(),'status':status})[0]['updated']==0
assert bridge_run(qs,{**bridge_fixture(),'start':'2026-11-30T11:00:00Z'})[0]['updated']==0
assert bridge_run(qs,{**bridge_fixture(),'sourceConflicts':True})[0]['updated']==0
assert bridge_run([bridge_quote(k,market='moneyline',provider='MoviOdds',observationBasis='market_polled_at') for k in ('A','B')],sport='volleyball')[0]['updated']==1
print('PASS: exact archive-to-daily odds bridge, full 1X2, paired moneyline, freshness and no terminal edits.')
# Explicit, independently bound retained football sets fill empty cells only.
def retained_football(**patch):
 return [bridge_quote(k,**{**{'checkedAt':'2026-11-30T09:00:00Z','stage':'prematch','identityVerified':True},**patch}) for k in ('A','X','B')]
retained=retained_football()
stats,retained_row=bridge_run(retained)
assert stats['updated']==1 and stats['retainedPrematchFilled']==1
assert stats['completeRecentAfter']==0 and stats['eligibleWithoutRecentPrice']==1
assert retained_row['priceInfo']['retainedPrematch'] is True
assert retained_row['priceInfo']['checkedAt']=='2026-11-30T09:00:00+00:00'
assert retained_row['priceCheck']['status']=='retained_prematch'
assert bridge_run(retained,retained_row)[0]['updated']==0
for patch in ({'prices':[2.1,None]},{'priceInfo':{'draw':3.2}},{'priceQuotes':[{'draw':3.2}]},{'status':'live'},{'status':'completed'},{'supplemental':True},{'kickoffConfirmed':False},{'sourceConflicts':True}):
 assert bridge_run(retained,{**bridge_fixture(),**patch})[0]['updated']==0
for patch in ({'checkedAt':'2026-11-29T11:59:00Z'},{'stage':None},{'identityVerified':False},{'identityVerified':None}):
 assert bridge_run(retained_football(**patch))[0]['updated']==0
for bad in (retained[:2],retained+[bridge_quote('A',checkedAt='2026-11-30T09:00:00Z',stage='prematch',identityVerified=True,price=2.2)],retained+retained_football(sourceMatchId='102')):
 assert bridge_run(bad)[0]['updated']==0
stats,latest=bridge_run(qs,retained_row)
assert stats['completeRecentAfter']==1 and stats['refreshed']==1
assert not latest['priceInfo'].get('retainedPrematch')
print('PASS football retained prematch 1X2: blank-only, exact set, original timestamps, unchanged fresh coverage')

# A verified retained pre-match basketball pair may populate blank cells,
# but the timestamp is unchanged and it does not increase fresh coverage.
def basketball_pair(**patch):
 return [bridge_quote(k,**{**{'market':'moneyline','provider':'API-Basketball','source':'https://api-sports.io/sports/basketball','stage':'prematch','checkedAt':'2026-11-30T09:00:00Z'},**patch}) for k in ('A','B')]
retained=basketball_pair()
stats,bbrow=bridge_run(retained,sport='basketball')
assert stats['updated']==1 and stats['retainedPrematchFilled']==1 and stats['completeRecentAfter']==0
assert bbrow['priceInfo']['checkedAt']=='2026-11-30T09:00:00+00:00'
assert bridge_run(retained,bbrow,'basketball')[0]['updated']==0
for patch in ({'status':'completed'},{'status':'live'},{'prices':[2.0,None]},{'kickoffConfirmed':False},{'sourceConflicts':True}):
 assert bridge_run(retained,{**bridge_fixture(),**patch},'basketball')[0]['updated']==0
for patch in ({'checkedAt':'2026-11-29T11:59:00Z'},{'stage':'live'},{'stage':None},{'observationBasis':'last_price_change'}):
 assert bridge_run(basketball_pair(**patch),sport='basketball')[0]['updated']==0
assert bridge_run(retained[:1],sport='basketball')[0]['updated']==0
assert bridge_run(basketball_pair(checkedAt='2026-11-30T11:45:00Z'),sport='basketball')[0]['completeRecentAfter']==1
# Fill the missing side of an older pair only if the known leg and all
# observation identifiers agree. Never use a different book or timestamp.
import copy
partial={**bridge_fixture(),'prices':[2.1,None],'priceInfo':{**copy.deepcopy(bbrow['priceInfo']),'sides':[{'price':2.1,'bookmaker':'Book'},None]}}
original=copy.deepcopy(partial)
stats,filled=bridge_run(retained,copy.deepcopy(partial),'basketball')
assert stats['retainedPartialPairsCompleted']==1 and stats['completeRecentAfter']==0
assert filled['prices']==[2.1,3.0] and filled['priceInfo']['checkedAt']==partial['priceInfo']['checkedAt']
assert bridge_run(retained,filled,'basketball')[0]['updated']==0
for patch in ({'provider':'MoviOdds'},{'sourceMatchId':'102'},{'checkedAt':'2026-11-30T09:01:00Z'},{'identityVerified':False},{'conflict':True},{'sides':[{'price':2.1,'bookmaker':'Other'},None]},{'stage':'live'},{'rowBinding':{'id':'wrong'}}):
 candidate={**copy.deepcopy(partial),'priceInfo':{**copy.deepcopy(partial['priceInfo']),**patch}}
 before=copy.deepcopy(candidate)
 assert bridge_run(retained,candidate,'basketball')[0]['updated']==0,patch
 assert candidate==before
for bad in (basketball_pair(bookmaker='Other'),basketball_pair(checkedAt='2026-11-30T09:05:00Z'),[dict(retained[0],price=2.2),retained[1]]):
 candidate=copy.deepcopy(partial)
 assert bridge_run(bad,candidate,'basketball')[0]['updated']==0
 assert candidate==original
# A newer incompatible stale candidate must not hide a matching older pair.
stats,filled=bridge_run(retained+basketball_pair(checkedAt='2026-11-30T09:05:00Z'),copy.deepcopy(partial),'basketball')
assert stats['retainedPartialPairsCompleted']==1 and filled['priceInfo']['checkedAt']==partial['priceInfo']['checkedAt']
# Competing native IDs at one observation cannot win by insertion order.
for stamp in ('2026-11-30T09:00:00Z','2026-11-30T11:55:00Z'):
 clean=basketball_pair(checkedAt=stamp)
 conflicting_pair=basketball_pair(checkedAt=stamp,sourceMatchId='999')
 for records in (clean+conflicting_pair,conflicting_pair+clean,clean+conflicting_pair[:1]):
  stats,empty=bridge_run(records,sport='basketball')
  assert stats['ambiguousObservationGroups']==1 and stats['updated']==0
  assert empty['prices']==[None,None]
stats,filled=bridge_run(retained+basketball_pair(checkedAt='2026-11-30T11:55:00Z')+basketball_pair(checkedAt='2026-11-30T11:55:00Z',sourceMatchId='999'),sport='basketball')
assert stats['updated']==1 and stats['completeRecentAfter']==0
assert filled['priceInfo']['checkedAt']=='2026-11-30T09:00:00+00:00'
bound=copy.deepcopy(partial)
binding={k:bound.get(k) for k in ('id','aId','bId','start')}
bound['priceInfo']['rowBinding']=binding
stats,filled=bridge_run(retained,bound,'basketball')
assert stats['retainedPartialPairsCompleted']==1 and filled['priceInfo']['rowBinding']==binding
assert filled['priceCheck']['status']=='retained_prematch'
print('PASS basketball missing-only retained pre-match pairs, original timestamps, unchanged fresh coverage and terminal guards')

assert row['priceCheck']['status']=='ok'
assert row['priceCheck']['checkedAt']==row['priceInfo']['checkedAt']
new_qs=[bridge_quote(k,checkedAt='2026-11-30T11:55:00Z') for k in ('A','X','B')]
assert bridge_run(new_qs,row)[0]['refreshed']==1
assert len(row['priceQuotes'])==1
assert row['priceInfo']['checkedAt']=='2026-11-30T11:55:00+00:00'
assert bridge_run(qs,row)[0]['updated']==0

recovered,fixture=bridge_run(qs)
assert recovered['completeRecentBefore']==0 and recovered['completeRecentAfter']==1
assert recovered['candidateMatches']==1 and recovered['eligibleWithoutRecentPrice']==0
assert recovered['updatedByProvider']=={'API-Football':1}
empty,_=bridge_run([])
assert empty['eligibleScheduled']==1 and empty['eligibleWithoutRecentPrice']==1
assert empty['candidateMatches']==0 and empty['updatedByProvider']=={}

missing_archive_doc={'sport':'football','date':bridge_day,'matches':[bridge_fixture()]}
missing_archive=B['bridge'](missing_archive_doc,None,'football',bridge_day,bridge_now)
assert not missing_archive['archiveAvailable']
assert missing_archive['eligibleScheduled']==1
assert missing_archive['completeRecentBefore']==0 and missing_archive['completeRecentAfter']==0
assert missing_archive['eligibleWithoutRecentPrice']==1

# Missing-field standings recovery: rotation and exact historical season evidence.
CR=runpy.run_path(str(ROOT/'scripts/daily-column-recovery.py'))
rec_day=dt.date(2026,11,30)
rec_row={'status':'scheduled','sourceContexts':[{'tableKey':'a'},{'tableKey':'a'},{'tableKey':'ignore','tableEligible':False}]}
assert CR['missing_table_fields'](rec_row,'football')==10
assert CR['missing_table_fields'](rec_row,'badminton')==0
assert CR['table_priority']({('football','2026-11-30'):(None,{'matches':[rec_row]})},rec_day)=={'a':10}
jobs=[('a',{'sport':'football'}),('b',{'sport':'football'}),('c',{'sport':'basketball'})]
ordered=CR['ordered_jobs'](jobs,{'a':10},{})
assert {k for k,c in ordered}=={'a','b','c'}
assert [k for k,c in ordered if c['sport']=='football']==['a','b']
ctx={'provider':'ESPN','sport':'football','seasonYear':2026,'feed':'soccer/eng.1'}
key='ESPN|soccer/eng.1|2026'
assert CR['previous_job'](key,ctx,{},bridge_now)==(key,ctx,2025)
assert CR['previous_job'](key,ctx,{key:{}},bridge_now) is None
assert CR['previous_job']('wrong',ctx,{},bridge_now) is None
season_doc={'season':{'year':2025,'displayName':'2025-26','endDate':'2026-05-24T00:00:00Z'}}
prior_rows=[{'teamId':'1','rank':1,'scope':'League','seasonYear':2025},{'teamId':'2','rank':2,'scope':'League','seasonYear':2025}]
prior=CR['previous_table'](season_doc,ctx,2025,prior_rows,'https://site.api.espn.com/','2026-11-30T12:00:00Z',bridge_now)
assert prior['teams']=={'1':[[1,'League']],'2':[[2,'League']]}
assert prior['end']=='2026-05-24' and prior['currentSeason'] is False
assert CR['previous_table']({'season':{'year':2025,'displayName':'2025-26'}},ctx,2025,prior_rows,'source','stamp',bridge_now) is None
assert CR['previous_table'](season_doc,ctx,2026,prior_rows,'source','stamp',bridge_now) is None
print('PASS missing standings recovery priority and verified previous-season evidence')

nba_ctx={'provider':'ESPN','sport':'basketball','seasonYear':2026,'feed':'basketball/nba'}
vb_ctx={'provider':'ESPN','sport':'volleyball','seasonYear':2026,'feed':'volleyball/womens-college-volleyball'}
nba_key='ESPN|basketball/nba|2026'
vb_key='ESPN|volleyball/womens-college-volleyball|2026'
assert CR['previous_job'](nba_key,nba_ctx,{},bridge_now)==(nba_key,nba_ctx,2025)
assert CR['previous_job'](vb_key,vb_ctx,{},bridge_now)==(vb_key,vb_ctx,2025)
assert CR['previous_job'](nba_key,{**nba_ctx,'sport':'football'},{},bridge_now) is None
prior_jobs=CR['prior_queue']([(key,ctx),(nba_key,nba_ctx),(vb_key,vb_ctx)],{}, {key:{'checkedAt':'2026-11-30T11:00:00Z'}},bridge_now,{},4)
assert {j[0] for j in prior_jobs}=={nba_key,vb_key}
assert len(CR['prior_queue']([(key,ctx),(nba_key,nba_ctx),(vb_key,vb_ctx)],{}, {},bridge_now,{},2))==2
print('PASS previous-season multi-sport scope, retry interval, and shared request cap')

# Basketball recovery must fill only a missing, compatible field.
BF=runpy.run_path(str(ROOT/'scripts/basketball-field-recovery.py'))
base_b={'id':'espn-basketball-1','provider':'ESPN','source':'https://www.espn.com/game/1','checkedAt':'2026-11-30T14:00:00Z','date':'2026-11-30','start':'2026-11-30T12:00:00Z','a':'A','b':'B','competition':'League','status':'completed','score':['80','70'],'winner':1,'periodScores':[['20'],['15']]}
other_b={**base_b,'id':'scores24-basketball-1','provider':'Scores24','source':'https://scores24.live/en/basketball/m-1','country':'US','periodScores':[['20','20','20','20'],['15','15','20','20']]}
import copy
row_b=copy.deepcopy(base_b)
assert BF['fill'](row_b,other_b)==['country','periodScores']
assert row_b['periodScores']==other_b['periodScores']
assert row_b['fieldEvidence']['periodScores']['provider']=='Scores24'
assert not BF['fill'](copy.deepcopy(base_b),{**other_b,'competition':'Different'})
assert not BF['fill'](copy.deepcopy(base_b),{**other_b,'start':'2026-11-30T12:01:00Z'})
bad_b=copy.deepcopy(base_b);bad_b['periodScores']=[['25'],['15']]
assert 'periodScores' not in BF['fill'](bad_b,other_b)
bad_b=copy.deepcopy(base_b)
assert 'periodScores' not in BF['fill'](bad_b,{**other_b,'periodScores':[['20','20'],['15','15']]})
bad_b=copy.deepcopy(base_b)
assert 'periodScores' not in BF['fill'](bad_b,{**other_b,'score':['90','70']})
assert CR['missing_table_fields']({'standings':[{'rank':1,'wins':0,'losses':3},{'rank':2,'wins':3,'losses':0}]},'basketball')==0
print('PASS: verified basketball column recovery and W/L-only standings')

# Identical daily and aggregate availability criteria; avoid vacuous all([]).
assert CR['missing_table_fields']({},'basketball')==6
# Neither partial W/L record can yield a verified Win%; both record fields remain unresolved.
assert CR['missing_table_fields']({'standings':[{'rank':1,'wins':0},{'rank':2,'losses':0}]},'basketball')==4
for invalid in ({},{'prices':[],'priceInfo':{'provider':'test'}},{'prices':[2],'priceInfo':{'provider':'test'}},{'prices':[2,None],'priceInfo':{'provider':'test'}},{'prices':[True,2],'priceInfo':{'provider':'test'}},{'prices':[float('inf'),2],'priceInfo':{'provider':'test'}},{'prices':[2,2]}):
    assert not CR['price_pair'](invalid)
valid_pair={'prices':[1.8,2.1],'priceInfo':{'provider':'test'},'standings':[{'rank':1,'points':0,'wins':0,'draws':0,'losses':0},None]}
assert CR['price_pair'](valid_pair)
assert CR['snapshot_counts']([valid_pair,{'prices':[],'priceInfo':{'provider':'test'}}],'football')=={'matches':2,'rankedSides':1,'pricedMatches':1,'missingStandingFields':15}
assert CR['snapshot_counts']([valid_pair],'badminton')['missingStandingFields']==0
print('PASS: honest pair availability, zero-valued season records and applicable standings recovery gaps')

# Verify the actual hourly plan using isolated mocked subprocesses.
runpy.run_path(str(ROOT/'scripts/check-hourly-pipeline-order.py'))

# Historical rank recovery must target actual upcoming fixtures with two
# valid provider IDs, not unrelated historical leagues or current rank gaps.
target_ctx={**ctx,'tableKey':key,'teamIds':['1','2']}
target_row={'status':'scheduled','sourceContexts':[target_ctx,target_ctx]}
prior_docs={('football','2026-11-30'):(None,{'matches':[target_row,{**target_row,'status':'completed'},{**target_row,'sourceConflicts':True},{**target_row,'sourceContexts':[{**target_ctx,'teamIds':['1','0']}]},{**target_row,'sourceContexts':[{**target_ctx,'tableEligible':False}]}]}),('football','2026-11-29'):(None,{'matches':[target_row]})}
assert CR['previous_targets'](prior_docs,rec_day,{})=={key:2}
assert not CR['previous_targets'](prior_docs,rec_day,{key:{}})
assert CR['previous_status']({},2025,bridge_now)=='missing_season'
assert CR['previous_status'](season_doc,2026,bridge_now)=='season_mismatch'
assert CR['previous_status']({'season':{'year':2025}},2025,bridge_now)=='missing_season_end'
assert CR['previous_status']({'season':{'year':2025,'endDate':'bad'}},2025,bridge_now)=='invalid_season_end'
assert CR['previous_status']({'season':{'year':2025,'endDate':'2027-05-01'}},2025,bridge_now)=='season_not_ended'
assert CR['previous_status']({'season':{'year':2025,'endDate':'2026-05-01'}},2025,bridge_now)=='missing_season_label'
assert CR['previous_status'](season_doc,2025,bridge_now)=='ok'
print('PASS: previous-season target identity, cache preservation and specific season-validation outcomes')

# Duplicate observations at identical price remain valid; contradictions in a
# single snapshot cannot count as complete and cannot be repaired by mixing IDs.
for market,quotes in [('moneyline',[paired,other]),('1x2',three),('totals',[totals[0],{**totals[1],'line':20.5}])]:
    valid=list(quotes)
    assert complete_report(valid+[valid[0]],market)['matchesWithCompleteFreshPrices']==1
    conflict=valid+[{**valid[0],'price':float(valid[0]['price'])+.1}]
    assert complete_report(conflict,market)['matchesWithCompleteFreshPrices']==0
    assert complete_report(conflict,market)['matchesWithConflictingFreshQuotes']==1
    assert complete_report([{**q,'sourceMatchId':str(i)} for i,q in enumerate(valid)],market)['matchesWithCompleteFreshPrices']==0
    assert complete_report([{**q,'observationBasis':('market_polled_at' if i==0 else 'provider_snapshot_update')} for i,q in enumerate(valid)],market)['matchesWithCompleteFreshPrices']==0
    assert complete_report([{**q,'phase':'live','stage':'prematch'} for q in valid],market)['matchesWithCompleteFreshPrices']==0
    assert complete_report([{**q,'identityVerified':False} for q in valid],market)['matchesWithCompleteFreshPrices']==0
conflicted_tennis=[paired,other,{**paired,'price':2.3}]
assert R['tennis_winner_audit'](conflicted_tennis,{'a'},now)['completeFreshMatches']==0
assert R['tennis_winner_audit'](conflicted_tennis,{'a'},now)['matchesWithConflictingQuotes']==1
assert R['tennis_winner_audit']([paired,other,paired],{'a'},now)['completeFreshMatches']==1
print('PASS: complete-market conflict detection, provider fixture separation and explicit phase consistency')

# Football-Data.org: strict free-tier scope and complete table reconciliation.
FD=runpy.run_path(str(ROOT/'scripts/football-data-free-recovery.py'))
fd_ctx={'provider':'ESPN','feed':'soccer/eng.1','seasonYear':2026,'tableKey':'ESPN|soccer/eng.1|2026','teamIds':['11','22']}
fd_fixture={'status':'scheduled','gender':'men','sourceContexts':[fd_ctx]}
assert FD['target'](fd_fixture)==('soccer/eng.1',2026)
assert FD['target']({**fd_fixture,'gender':'women'}) is None
assert FD['target']({**fd_fixture,'sourceConflicts':True}) is None
assert FD['target']({**fd_fixture,'sourceContexts':[{**fd_ctx,'tableEligible':False}]}) is None
assert FD['missing'](fd_fixture)==10
fd_entries=[{'team':{'id':i,'name':'Club '+str(i),'shortName':'C'+str(i)},'position':i,'playedGames':3,'won':1,'draw':1,'lost':1,'points':4} for i in range(1,9)]
fd_payload={'competition':{'code':'PL','type':'LEAGUE'},'season':{'startDate':'2026-08-01','endDate':'2027-05-31'},'standings':[{'type':'TOTAL','stage':'REGULAR_SEASON','group':None,'table':fd_entries}]}
fd_table=FD['normalize'](fd_payload,'soccer/eng.1',2026,'2026-12-01T04:00:00Z')
assert len(fd_table['rows'])==8 and fd_table['rows'][0]['points']==4
assert FD['normalize'](fd_payload,'soccer/eng.1',2025,'stamp') is None
assert FD['normalize'](fd_payload,'soccer/eng.2',2026,'stamp') is None
assert FD['normalize']({**fd_payload,'standings':[{**fd_payload['standings'][0],'table':[dict(fd_entries[0],playedGames=8),*fd_entries[1:]]}]},'soccer/eng.1',2026,'stamp') is None
print('PASS: Football-Data.org exact competition/season and total standings validation')

# An empty target queue must be observable without making an API request.
fd_score,fd_summary=FD['inspect_targets']([{'matches':[fd_fixture,{**fd_fixture,'status':'completed'},{**fd_fixture,'sourceContexts':[]}]}])
assert fd_score=={('soccer/eng.1',2026):10}
assert fd_summary=={'fixtures':3,'activeFixtures':2,'eligibleFixtures':1,'fixturesWithGaps':1,'ineligibleFixtures':1,'ineligibleFixturesWithGaps':1,'ineligibleMissingFields':10,'excludedGap_noSupportedLeagueContext':1}
fd_complete={**fd_fixture,'standings':[{'rank':1,'points':0,'wins':0,'draws':0,'losses':0}]*2}
fd_scores,fd_diag=FD['inspect_targets']([{'matches':[fd_complete,{**fd_fixture,'gender':'women'},{**fd_fixture,'sourceConflicts':True},{**fd_fixture,'supplemental':True},{**fd_fixture,'sourceContexts':[{**fd_ctx,'tableEligible':False}]}]}])
assert not fd_scores and fd_diag['eligibleFixturesComplete']==1 and fd_diag['ineligibleMissingFields']==40
assert all(fd_diag['excludedGap_'+k]==1 for k in ('genderOutsideScope','sourceConflict','supplemental','unverifiedOrAmbiguousLeagueContext'))
assert FD['inspect_targets']([{'matches':[]}])==({}, {})
assert FD['missing']({'standings':[{'rank':0,'points':0,'wins':0,'draws':0,'losses':0}]*2})==2
print('PASS: free API target diagnostics and missing rank zero')
fd_groups=FD['league_gap_report']([{'matches':[
    {**fd_fixture,'provider':'ESPN','country':'GB','competition':'League'},
    {**fd_complete,'provider':'ESPN','country':'GB','competition':'League'},
    {**fd_fixture,'provider':'Other','country':'GB','competition':'League','gender':'women'},
    {**fd_fixture,'status':'completed','provider':'ESPN','country':'GB','competition':'League'}
]}])
assert len(fd_groups)==2
assert fd_groups[0]['provider']=='ESPN' and fd_groups[0]['activeFixtures']==2 and fd_groups[0]['missingFields']==10 and fd_groups[0]['fieldCoveragePct']==50
assert fd_groups[1]['provider']=='Other' and fd_groups[1]['eligibleFixtures']==0 and fd_groups[1]['fieldCoveragePct']==0
assert FD['league_gap_report']([])==[]
print('PASS: grouped observed standings gaps, source isolation and field denominator')

fd_match={'id':123,'competition':{'code':'PL','name':'Premier League'},'utcDate':'2026-12-01T18:00:00Z','homeTeam':{'id':1,'name':'Alpha'},'awayTeam':{'id':2,'name':'Beta'},'status':'FINISHED','score':{'fullTime':{'home':2,'away':0}}}
fd_day=dt.date(2026,12,1)
fd_rows=FD['normalize_matches']({'matches':[fd_match]},fd_day,'2026-12-01T20:00:00Z')
assert len(fd_rows)==1 and fd_rows[0]['date']=='2026-12-02' and fd_rows[0]['time']=='01:00' and fd_rows[0]['score']==[2,0]
assert FD['normalize_matches']({'matches':[fd_match,fd_match]},fd_day,'stamp')==[]
assert FD['normalize_matches']({'matches':[{**fd_match,'status':'IN_PLAY'}]},fd_day,'stamp')[0]['score']==[None,None]
assert FD['normalize_matches']({'matches':[{**fd_match,'competition':{'code':'OTHER','name':'Other'}}]},fd_day,'stamp')==[]
assert FD['normalize_matches']({'matches':[{**fd_match,'utcDate':'2026-12-01T18:00:00'}]},fd_day,'stamp')==[]
print('PASS: free matches list, Bangkok date, final score and duplicate identity checks')

# Per-market recovery partitions: same quote evidence as headline coverage.
def tennis_row(mid,status,discipline):
 row=[None]*11;row[0]=mid;row[5]=status;row[10]=discipline
 return row
f={'matches':[tennis_row('a','scheduled','singles'),tennis_row('b','live','doubles'),tennis_row('c','completed','singles'),tennis_row('d','scheduled','singles'),tennis_row('d','live','singles')]}
def pair(mid,market,provider,stamp,sides,unit='games',line='22.5'):
 return [{'matchId':mid,'market':market,'provider':provider,'bookmaker':'Book A','period':'match','unit':unit,'line':line,'checkedAt':stamp,'selection':side,'price':2.0} for side in sides]
quotes=pair('a','totals','one',fresh_stamp,['Over','Under'])+pair('a','totals','two',fresh_stamp,['Over','Under'])+pair('b','totals','one',old_stamp,['Over','Under'])+pair('c','totals','one',fresh_stamp,['Over'])+pair('d','totals','two',fresh_stamp,['Under'])
ids={'a','b','c','d'}
rec=R['tennis_market_recovery'](f,quotes,ids,now,True)['totals']
assert rec['completeFreshMatches']==1 and rec['coveragePct']==25 and rec['shortfallMatches']==3
assert rec['gapReasons']=={'noValidNamedObservation':0,'partialOrConflictingOnly':2,'completeButStale':1}
assert rec['byStatus']['conflicting']['matches']==1 and sum(v['matches'] for v in rec['byStatus'].values())==4
assert rec['byDiscipline']['doubles']['completeFreshMatches']==0
assert rec['providers']=={'one':{'freshMatches':1,'exclusiveFreshMatches':0},'two':{'freshMatches':1,'exclusiveFreshMatches':0}}
assert rec['completeFreshMatches']==R['summarize'](quotes,ids,now)['totals']['matchesWithCompleteFreshPrices']
assert R['tennis_market_recovery'](f,quotes,ids,now,False)['totals']['coveragePct'] is None
assert R['tennis_market_recovery'](f,[],set(),now,True)['totals']['status']=='not_measured'
print('PASS per-market recovery breakdown, provider overlap, missing archive and freshness parity')

# Split every daily fixture into exactly one category; report reasons without
# changing the all-fixture denominator or treating duplicated labels as facts.
def categorized(mid,level,gender,draw):
    row=tennis_row(mid,'scheduled',draw)+[None]*5
    row[2]=level;row[15]=gender
    return row
category_fixture={'events':{'itf':{'level':'ITF'},'wta':{'level':'WTA'}},
    'matches':[categorized('a','itf','men','singles'),
               categorized('b','itf','women','doubles'),
               categorized('c','wta','women','singles'),
               categorized('d','itf','men','singles'),
               categorized('d','itf','men','doubles')]}
cat=R['tennis_market_recovery'](category_fixture,quotes,ids|{'e'},now,True)['totals']
assert cat['matches']==5 and cat['completeFreshMatches']==1
assert sum(v['matches'] for v in cat['byCategory'])==5
assert sum(v['completeFreshMatches'] for v in cat['byCategory'])==1
for reason,count in cat['gapReasons'].items():
    assert sum(v['gapReasons'][reason] for v in cat['byCategory'])==count
    assert sum(v['gapReasons'][reason] for v in cat['byDiscipline'].values())==count
groups={(v['level'],v['gender'],v['discipline']):v for v in cat['byCategory']}
assert groups[('ITF','women','doubles')]['gapReasons']['completeButStale']==1
assert groups[('WTA','women','singles')]['gapReasons']['partialOrConflictingOnly']==1
assert groups[('conflicting','unknown','unknown')]['matches']==1
assert groups[('unknown','unknown','unknown')]['gapReasons']['noValidNamedObservation']==1
assert groups[('ITF','men','singles')]['shortfallTo90']==0
assert cat['byDiscipline']['doubles']['shortfallTo90']==1
print('PASS: tennis category gap partitions, 90% diagnostic shortfall, ambiguous and missing fixture scope.')



# Retaining a vanished market must not attach old A/B quotes to a different
# participant orientation, discipline or fixture date.
from copy import deepcopy
retain_markets=M['retain_previous_markets']
pa='https://www.tennisexplorer.com/player/alpha/'
pb='https://www.tennisexplorer.com/player/beta/'
pc='https://www.tennisexplorer.com/player/gamma/'
pd='https://www.tennisexplorer.com/player/delta/'
prior_market={'id':'te-123','day':'2026-11-27','discipline':'singles',
              'participantProof':[[pa],[pb]],'checkedAt':old_stamp,'sourceHash':'old',
              'markets':{'moneyline':[{'id':'old-winner'}],'totals':[{'id':'old-total'}]}}
def current_market():
    return {**deepcopy(prior_market),'checkedAt':fresh_stamp,'sourceHash':'new',
            'markets':{'moneyline':[],'totals':[{'id':'fresh-total'}]}}
r=current_market()
assert retain_markets(r,prior_market)==1
assert r['markets']['moneyline']==prior_market['markets']['moneyline']
assert r['markets']['totals']==[{'id':'fresh-total'}]
assert r['retainedMarkets']['moneyline']['checkedAt']==old_stamp
assert r['retainedMarkets']['moneyline']['sourceHash']=='old'
assert 'totals' not in r['retainedMarkets']
for patch in ({'participantProof':[[pb],[pa]]},{'participantProof':[[pa],[pc]]},
              {'participantProof':[[pa],[pa]]},{'participantProof':None},
              {'participantProof':[[pa,pa],[pb]]},{'day':'2026-11-28'},
              {'discipline':'doubles'},{'id':'te-456'}):
    r=current_market();r.update(patch)
    assert retain_markets(r,prior_market)==0 and r['markets']['moneyline']==[]
for stamp in ('invalid',future_stamp,'2026-11-27T11:00:00'):
    r=current_market()
    assert retain_markets(r,{**prior_market,'checkedAt':stamp})==0
r=current_market()
assert retain_markets(r,{**prior_market,'checkedAt':fresh_stamp,
    'retainedMarkets':{'moneyline':{'checkedAt':old_stamp,'sourceHash':'original'}}})==1
assert r['retainedMarkets']['moneyline']['checkedAt']==old_stamp
assert r['retainedMarkets']['moneyline']['sourceHash']=='original'
doubles={**prior_market,'discipline':'doubles','participantProof':[[pa,pc],[pb,pd]]}
r=current_market();r.update(discipline='doubles',participantProof=[[pc,pa],[pd,pb]])
assert retain_markets(r,doubles)==1
assert 'retainedMarkets' not in prior_market
print('PASS: retained tennis markets require exact ordered participant proof and original observation time.')


# Source market labels and repeated conflicting rows must not fabricate a pair.
scope=P['market_scope']
assert scope('totals','1st Set - Total Games')==('set-1','games')
assert scope('totals','2nd Set')==('set-2','unconfirmed')
assert scope('handicap','Handicap Games')==('match','games')
assert scope('handicap','Handicap Sets')==('match','sets')
assert scope('moneyline','Home/Away')==('match','winner')
assert scope('correctScore','Correct Score')==('match','score')
def oddsrow(a,b):
 return '<tr><td><a><span class="t">Book A</span></a></td><td class="k1"><div class="odds-in">'+str(a)+'</div></td><td class="k2"><div class="odds-in">'+str(b)+'</div></td></tr>'
def parse_rows(rows):
 body='<div>'+correct+'<div id="oddsMenu-1-data"><table>'+rows+'</table></div></div>'
 return P['parse'](body.encode(),players,'te-test',fresh_stamp)
same=parse_rows(oddsrow(1.8,2.1)+oddsrow(1.8,2.1))
assert same['conflictingSelectionsRejected']=={}
assert set(same['markets']['moneyline'][0]['bookmakers'][0]['selections'])=={'A','B'}
clash=parse_rows(oddsrow(1.8,2.1)+oddsrow(1.9,2.1)+oddsrow(1.8,2.1))
assert clash['conflictingSelectionsRejected']=={'moneyline':1}
assert set(clash['markets']['moneyline'][0]['bookmakers'][0]['selections'])=={'B'}
assert not M['complete_winner'](clash['markets'])
print('PASS: explicit set scope, duplicate price handling and conflict quarantine.')

assert scope('totals','Set 2 - Games')==('set-2','games')
assert scope('handicap','Handicap +2 Sets')==('match','sets')
assert scope('handicap','1st Set - Handicap +2 Games')==('set-1','games')
assert scope('totals','Total 2 Sets')==('match','sets')
assert scope('totals','3rd Set - Total Games')==('set-3','games')
# A second table without a heading cannot inherit a confirmed unit.
def market_table(heading,line):
 return '<table>'+('<tr class="odds-type"><td>'+heading+'</td></tr>' if heading else '')+'<tr><td><a><span class="t">Book A</span></a></td><td>'+line+'</td><td class="k1"><div class="odds-in">1.9</div></td><td class="k2"><div class="odds-in">1.9</div></td></tr></table>'
body='<div>'+correct+'<div id="oddsMenu-2-data">'+market_table('Total Games','22.5')+market_table('','23.5')+market_table('1st Set - Total Games','9.5')+'</div></div>'
groups=P['parse'](body.encode(),players,'te-test',fresh_stamp)['markets']['totals']
assert {(g['period'],g['unit'],g['line']) for g in groups}=={('match','games','22.5'),('match','unconfirmed','23.5'),('set-1','games','9.5')}
print('PASS: current-main scope reconciliation and heading isolation across tables.')


# A source conflict is distinct from an ordinary missing market.
r=current_market()
r['conflictingSelectionsRejected']={'moneyline':2}
assert retain_markets(r,prior_market)==0
assert r['markets']['moneyline']==[]
assert 'retainedMarkets' not in r
r=current_market()
r['conflictingSelectionsRejected']={'totals':1}
assert retain_markets(r,prior_market)==1
assert r['markets']['totals']==[{'id':'fresh-total'}]
r=current_market()
r['conflictingSelectionsRejected']={'moneyline':0}
assert retain_markets(r,prior_market)==1
# Verify real parser output when both selections disagree.
both=parse_rows(oddsrow(1.8,2.1)+oddsrow(1.9,2.2))
assert both['conflictingSelectionsRejected']=={'moneyline':2}
assert both['markets']['moneyline']==[]
r=current_market()
r['conflictingSelectionsRejected']=both['conflictingSelectionsRejected']
assert retain_markets(r,prior_market)==0
assert prior_market['markets']['moneyline']==[{'id':'old-winner'}]
print('PASS: conflicting source quotes cannot resurrect old markets; unrelated markets retain original provenance.')


# Decimal comma/point and trailing zeros represent the same explicit line.
assert P['numeric_line'](' +2,50 ')=='2.5'
assert P['numeric_line']('-0.00')=='0'
assert P['numeric_line']('0 / 0.5') is None
assert P['flip_line']('-1,5')=='1.5'
assert P['flip_line']('+2.50')=='-2.5'
assert P['flip_line']('0')=='0'
body='<div>'+correct+'<div id="oddsMenu-2-data">'+market_table('Total Games','22,50')+market_table('Total Games','22.5')+'</div></div>'
groups=P['parse'](body.encode(),players,'te-test',fresh_stamp)['markets']['totals']
assert len(groups)==1 and groups[0]['line']=='22.5'
# Historical odds must obey the same finite range as displayed prices.
cell=P['html'].fromstring('<td><div class="odds-in">1.9<div class="odds-change-div"><table><tr><td>01.12. 12:00</td><td>1.9</td></tr><tr><td>01.12. 11:00</td><td>NaN</td></tr><tr><td>01.12. 10:00</td><td>inf</td></tr><tr><td>01.12. 09:00</td><td>2.0</td></tr><tr><td>Opening odds</td></tr><tr><td>01.12. 08:00</td><td>100000</td></tr></table></div></div></td>')
quote=P['value'](cell)
assert quote['price']==1.9 and quote['previous']['price']==2.0
assert quote['opening'] is None
print('PASS: decimal odds-line normalization, reverse orientation and finite historical quotes.')


# A cached source body is reusable only after current participant verification.
import tempfile,os
with tempfile.TemporaryDirectory() as tmp:
 cache_path=M['pathlib'].Path(tmp)/'test.html.gz'
 clock=M['time'].time()
 original=('<div>'+correct+'<div id="oddsMenu-1-data"><table>'+oddsrow(1.8,2.1)+'</table></div></div>').encode()
 def put_cache(body,stamp=clock-60):
  cache_path.write_bytes(M['gzip'].compress(body))
  os.utime(cache_path,(stamp,stamp))
 put_cache(original)
 cached=M['read_verified_cache'](cache_path,1800,players,'te-test',clock)
 assert cached is not None and M['complete_winner'](cached['markets'])
 assert abs((M['dt'].datetime.fromisoformat(cached['checkedAt']).timestamp())-(clock-60))<0.001
 assert M['read_verified_cache'](cache_path,0,players,'te-test',clock) is None
 assert M['read_verified_cache'](cache_path,30,players,'te-test',clock) is None
 assert M['read_verified_cache'](cache_path,1800,[players[0],{'url':P['BASE']+'/player/gamma/'}],'te-test',clock) is None
 put_cache(b'<html><p>Access denied</p></html>')
 assert M['read_verified_cache'](cache_path,1800,players,'te-test',clock) is None
 put_cache(original,clock+60)
 assert M['read_verified_cache'](cache_path,1800,players,'te-test',clock) is None
 put_cache(b'x'*10000001)
 assert M['read_verified_cache'](cache_path,1800,players,'te-test',clock) is None
 cache_path.write_bytes(b'broken gzip')
 os.utime(cache_path,(clock-60,clock-60))
 assert M['read_verified_cache'](cache_path,1800,players,'te-test',clock) is None
print('PASS: verified cache reuse, original timestamps, identity rejection, size limits and hourly bypass.')


# An invalid saved timestamp must not crash the archive refresh or allow
# a premature retry. A cache observation is not the latest attempt time.
archive_eligible=M['eligible']
clock_row=[None]*11;clock_row[5]='scheduled'
clock_day=now.date()
for stamp in ('invalid','2026-11-27T11:00:00', (now+dt.timedelta(minutes=5)).isoformat(),123):
 record={'lastAttemptAt':stamp}
 assert M['elapsed_attempt'](record,now) is None
 assert not archive_eligible(record,clock_row,clock_day,clock_day,now)
 assert not M['hourly_eligible'](record,clock_day,clock_day,now)
record={'checkedAt':(now-dt.timedelta(days=2)).isoformat(),'lastAttemptAt':(now-dt.timedelta(minutes=5)).isoformat()}
assert not archive_eligible(record,clock_row,clock_day,clock_day,now)
assert not M['hourly_eligible'](record,clock_day,clock_day,now)
record['lastAttemptAt']=(now-dt.timedelta(hours=1)).isoformat()
assert archive_eligible(record,clock_row,clock_day,clock_day,now)
assert M['hourly_eligible'](record,clock_day,clock_day,now)
assert archive_eligible({},clock_row,clock_day,clock_day,now)
assert M['elapsed_attempt']({'checkedAt':(now-dt.timedelta(hours=1)).astimezone(dt.timezone.utc).isoformat().replace('+00:00','Z')},now)==3600
print('PASS: archive and hourly retry clocks share validated elapsed time and honor latest attempt over quote observation.')


# Failed market refresh must retain only quotes with the current ordered
# fixture proof; legacy or mismatched snapshots cannot impersonate it.
same_fixture=M['prior_market_matches_fixture']
current_players=[{'url':P['BASE']+'/player/alpha/'},{'url':P['BASE']+'/player/beta/'}]
snapshot=P['parse'](('<div>'+correct+'<div id="oddsMenu-1-data"><table>'+oddsrow(1.8,2.1)+'</table></div></div>').encode(),players,'te-test',fresh_stamp)
snapshot.update(day='2026-11-27',discipline='singles')
assert same_fixture(snapshot,'te-test','2026-11-27','singles',players)
assert not same_fixture(snapshot,'te-other','2026-11-27','singles',players)
assert not same_fixture(snapshot,'te-test','2026-11-28','singles',players)
assert not same_fixture(snapshot,'te-test','2026-11-27','doubles',players)
assert not same_fixture(snapshot,'te-test','2026-11-27','singles',players[::-1])
for proof in (None,[],[[],[]],[[1],['bad']],snapshot['participantProof'][::-1]):
 assert not same_fixture({**snapshot,'participantProof':proof},'te-test','2026-11-27','singles',players)
assert not same_fixture(None,'te-test','2026-11-27','singles',players)
assert same_fixture(snapshot,'te-test','2026-11-27','singles',players)
print('PASS: failed market retention requires exact ordered participant, date, match ID and discipline proof.')


# Explicit source evidence of an advertised or partial A/B market deserves
# a bounded bonus, without bypassing cooldown or rewarding absent markets.
advertised=M['advertised_winner_priority']
for state,bonus in [('advertised_but_unparsed',18),('partial_or_unnamed_pair',12),('source_reports_zero',0),('identity_rejected',0),('complete_pair',0),('unconfirmed_no_quotes',0),([],0)]:
 old={'lastSourceMarketOutcomes':{'checkedAt':fresh_stamp,'outcomes':{'moneyline':state}}}
 assert advertised(old,now)==bonus
 assert priority(old,unknown,now)==priority({},unknown,now)+bonus
 assert priority(old,terminal,now)==0
 assert advertised({**old,'lastError':'HTTP Error 429'},now)==0
 assert advertised({**old,'winnerComplete':True},now)==0
for stamp in ('invalid',(now-dt.timedelta(days=2)).isoformat(),(now+dt.timedelta(minutes=1)).isoformat()):
 assert advertised({'lastSourceMarketOutcomes':{'checkedAt':stamp,'outcomes':{'moneyline':'advertised_but_unparsed'}}},now)==0
assert advertised({'markets':{'moneyline':1}},now)==0
assert not M['hourly_eligible']({'lastAttemptAt':fresh_stamp},now.date(),now.date(),now)
print('PASS: advertised or partial source winner evidence receives bounded recovery priority while missing, stale and failed evidence does not.')


# A recent explicit zero-offer response should not consume the same urgent
# winner-recovery priority as an untested or advertised missing pair.
zero=M['recent_zero_winner']
zero_old={'lastSourceMarketOutcomes':{'checkedAt':fresh_stamp,'outcomes':{'moneyline':'source_reports_zero'}}}
missing_listing=list(unknown);missing_listing[16]={'freshPrices':[None,None],'checkedAt':fresh_stamp}
assert zero(zero_old,now)
assert priority(zero_old,missing_listing,now)==priority({},missing_listing,now)-14
assert priority(zero_old,missing_listing,now)>0
assert priority(zero_old,unknown,now)==priority({},unknown,now)
assert priority(zero_old,terminal,now)==0
assert not zero({**zero_old,'lastError':'network'},now)
assert not zero({**zero_old,'winnerComplete':True},now)
for stamp in ('invalid','2026-11-27T11:00:00',(now+dt.timedelta(minutes=1)).isoformat(),(now-dt.timedelta(hours=4)).isoformat()):
 old={'lastSourceMarketOutcomes':{'checkedAt':stamp,'outcomes':{'moneyline':'source_reports_zero'}}}
 assert not zero(old,now)
 assert priority(old,missing_listing,now)==priority({},missing_listing,now)
assert M['hourly_eligible']({**zero_old,'lastAttemptAt':(now-dt.timedelta(hours=1)).isoformat()},now.date(),now.date(),now)
print('PASS: recent source-zero odds lower urgent priority only, preserving listing hints and hourly eligibility.')


# Moved fixture dates cannot inherit current inventory from the old date,
# even when no new detail request has been made yet.
date_inventory=M['current_date_inventory']
old={'day':'2026-11-26','checkedAt':fresh_stamp,'lastAttemptAt':fresh_stamp,
 'lastError':'network','quotes':2,'winnerComplete':True,'winnerCheckedAt':fresh_stamp,
 'markets':{'moneyline':1},'lastSourceMarketOutcomes':{'checkedAt':fresh_stamp}}
moved,excluded=date_inventory(old,'2026-11-27')
assert excluded and moved=={'lastAttemptAt':fresh_stamp,'lastError':'network'}
assert old['quotes']==2 and old['day']=='2026-11-26'
assert date_inventory(old,'2026-11-26')==(old,False)
assert date_inventory(None,'2026-11-27')==(None,False)
assert date_inventory({'quotes':1},'2026-11-27')==({'quotes':1},False)
assert not M['hourly_eligible'](moved,now.date(),now.date(),now)
assert M['hourly_eligible'](moved,now.date(),now.date(),now+dt.timedelta(hours=1))
print('PASS: moved-date inventory exclusion preserves historical data and retry clocks.')

# Football four-market gaps retain separate complete-set eligibility and
# exclude terminal or contradictory statuses from the diagnostic active set.
market_now=dt.datetime(2026,12,2,12,0,tzinfo=dt.timezone.utc)
market_fixture={'matches':[{'id':'a','status':'scheduled'},{'id':'b','status':'live'},{'id':'c','status':'completed'},{'id':'d','status':'scheduled'},{'id':'d','status':'completed'}]}
market_ids={'a','b','c','d'}
def market_quotes(mid,market,sides,line='',minutes=5):
 return [dict(matchId=mid,market=market,selection=side,price=1.9,bookmaker='Test bookmaker',provider='Test provider',period='match',unit='goals',line=line,checkedAt=(market_now-dt.timedelta(minutes=minutes)).isoformat()) for side in sides]
market_records=market_quotes('a','1x2',['A','X','B'])+market_quotes('b','doubleChance',['1X','12','X2'])+market_quotes('a','handicap',['A','B'],-0.5)+market_quotes('b','totals',['Over','Under'],2.5,61)+market_quotes('c','totals',['Over','Under'],2.5)+market_quotes('d','1x2',['A','X','B'])
market_records+=market_quotes('b','handicap',['A'],-0.5)+market_quotes('b','handicap',['B'],-1.5)
goals=R['football_market_goals'](market_fixture,market_records,market_ids,market_now,True,True)
assert set(goals)=={'1x2','doubleChance','handicap','totals'}
for market,expected in [('1x2',2),('doubleChance',1),('handicap',1),('totals',1)]:
 assert goals[market]['allFixtures']['matches']==4 and goals[market]['allFixtures']['completeFreshMatches']==expected
 assert goals[market]['allFixtures']['requiredFreshMatches']==4
 assert goals[market]['activeFixtures']['matches']==2
 assert goals[market]['activeFixtures']['requiredFreshMatches']==2
 assert goals[market]['activeFixtures']['completeFreshMatches']==(0 if market=='totals' else 1)
 assert goals[market]['byStatus']['conflicting']['matches']==1
assert goals['1x2']==R['primary_goal']('football',R['primary_coverage_audit'](market_fixture,'football',market_records,market_ids,market_now),True,True)
missing=R['football_market_goals'](market_fixture,[],market_ids,market_now,True,False)
assert all(v['activeFixtures']['completeFreshMatches'] is None for v in missing.values())
print('PASS football four-market all/active gaps, stale prices, mixed lines, conflicting statuses and absent archives')

# Badminton archive vs daily verified prices use the same clock and IDs.
audit_now=dt.datetime.fromisoformat('2026-12-05T10:15:00+07:00')
audit_stamp='2026-12-05T10:00:00+07:00'
def badminton_row(mid,**kw):
 return dict({'id':mid,'date':'2026-12-05','a':'Alpha','b':'Beta','aId':'a','bId':'b','start':'2026-12-05T12:00:00+07:00','status':'scheduled','prices':[None,None]},**kw)
def badminton_records(mid,**kw):
 base={'matchId':mid,'market':'moneyline','period':'match','unit':'winner','line':'','bookmaker':'Book A','checkedAt':audit_stamp,'source':'https://example.invalid','provider':'example','phase':'prematch'}
 return [dict(base,selection=side,price=price,**kw) for side,price in [('A',1.8),('B',2.1)]]
board_quote={'market':'match_winner','checkedAt':audit_stamp,'source':'https://example.invalid','identityVerified':True,'sides':[{'price':1.8,'bookmaker':'Book A'},{'price':2.1,'bookmaker':'Book A'}],'phase':'prematch'}
board={'date':'2026-12-05','matches':[badminton_row('both',prices=[1.8,2.1],priceInfo=board_quote),badminton_row('archive'),badminton_row('board',priceQuotes=[board_quote]),badminton_row('inactive',status='completed'),badminton_row('missing')]}
records=badminton_records('both',identityVerified=True)+badminton_records('archive')+badminton_records('inactive')
quality={'asOf':'2026-12-05','generatedAt':audit_stamp,'freshnessToday':{'eligible':4,'fresh':1}}
audit=R['badminton_price_reconciliation'](board,records,audit_now,True,quality)
assert audit['matches']==5 and audit['activeMatches']==4
assert audit['archiveCompleteFresh']==3 and audit['archiveExplicitIdentityCompleteFresh']==1
assert audit['archiveWithoutExplicitPairIdentity']==2
assert audit['selectedBoardFresh']==1 and audit['allVerifiedBoardFresh']==2
assert audit['both']==1 and audit['archiveOnly']==2 and audit['boardOnly']==1
assert audit['archiveOnlyActiveIds']==['archive'] and audit['archiveOnlyInactiveIds']==['inactive']
assert audit['boardOnlyIds']==['board'] and audit['canonicalQualitySnapshot']['fresh']==1
assert R['badminton_price_reconciliation'](board,records,audit_now,False,quality)['status']=='not_measured'
assert R['badminton_price_reconciliation'](board,records,audit_now+dt.timedelta(hours=2),True,quality)['archiveCompleteFresh']==0
print('PASS: badminton same-time board/archive reconciliation and explicit identity evidence')

# The production Scores24 cross-source collector attaches a provider-qualified
# binding; the archive bridge uses the older four-field binding.
Q=runpy.run_path(str(ROOT/'scripts/badminton-data-quality.py'))
BADMINTON_ARCHIVE=runpy.run_path(str(ROOT/'scripts/build-odds-history.py'))
row=badminton_row('bound',provider='Betapilive',prices=[1.8,2.1])
binding={k:row[k] for k in ('id','aId','bId','start','provider')}
bound=dict(board_quote,rowBinding=binding,sourceMatchId='123')
row['priceInfo']=bound
assert Q['selected_quote_state'](row,audit_now)=='fresh'
assert Q['daily_quote_index']([row],{'bound':'bound'},{'bound':row})
proof=BADMINTON_ARCHIVE['badminton_archive_evidence'](row,bound)
assert proof=={'identityVerified':True,'sourceMatchId':'123','dailyBinding':binding}
legacy_binding={k:v for k,v in binding.items() if k!='provider'}
assert Q['selected_quote_state'](dict(row,priceInfo=dict(bound,rowBinding=legacy_binding)),audit_now)=='fresh'
for bad in (dict(binding,provider='Scores24'),dict(binding,aId='wrong'),dict(binding,start='wrong'),{},None,{'id':'bound'}):
 quote=dict(bound,rowBinding=bad)
 assert Q['selected_quote_state'](dict(row,priceInfo=quote),audit_now)=='unverified'
 assert not Q['daily_quote_index']([dict(row,priceInfo=quote,priceQuotes=[quote])],{'bound':'bound'},{'bound':row})
 assert BADMINTON_ARCHIVE['badminton_archive_evidence'](row,quote)['identityVerified'] is False
assert BADMINTON_ARCHIVE['badminton_archive_evidence'](row,{})=={}
assert BADMINTON_ARCHIVE['badminton_archive_evidence'](row,{'identityVerified':False})=={'identityVerified':False}
assert BADMINTON_ARCHIVE['badminton_archive_evidence'](dict(row,sourceConflicts=['disputed']),bound)['identityVerified'] is False
print('PASS: exact provider-qualified quote binding and preserved archive identity evidence')

# The daily bridge must use the same binding policy as the quality report.
BADMINTON_BRIDGE=runpy.run_path(str(ROOT/'scripts/bridge-daily-odds.py'))
assert BADMINTON_BRIDGE['complete_existing'](row,'badminton',audit_now)==Q['timestamp'](audit_stamp)
assert BADMINTON_BRIDGE['complete_existing'](dict(row,priceInfo=dict(bound,rowBinding=dict(binding,provider='wrong'))),'badminton',audit_now) is None
print('PASS: provider-qualified proof retained by the daily bridge')

# Badminton must not certify a pre-match quote as a live quote, or accept
# contradictory stage evidence that the archive already rejects.
for spelling in ('live','inplay','in-play','in_play','In Play'):
 live_quote=dict(bound,phase='source_display',stage=spelling,inPlay=True)
 live_row=dict(row,status='live',priceInfo=live_quote)
 assert Q['selected_quote_state'](live_row,audit_now)=='fresh'
 assert Q['selected_quote_state'](dict(row,priceInfo=live_quote),audit_now)=='unverified'
for bad_quote in (dict(bound,phase='live',stage='prematch'),dict(bound,phase='live',inPlay=False),dict(bound,stage='pre-match',inPlay=True),dict(bound,observationBasis='Last Price Change'),dict(bound,observationBasis='last-price-change')):
 for status in ('scheduled','live'):
  fixture=dict(row,status=status,priceInfo=bad_quote,priceQuotes=[bad_quote])
  assert Q['selected_quote_state'](fixture,audit_now)=='unverified'
  assert Q['fresh_state'](fixture,audit_now,[bad_quote])=='unverified'
assert Q['selected_quote_state'](dict(row,priceInfo=dict(bound,phase='source_display',stage='pre-match',inPlay=False)),audit_now)=='fresh'
print('PASS: badminton board/archive phase compatibility and explicit historical observation exclusions')

# Archive projection must not promote an explicitly rejected source
# observation to identityVerified=True, or preserve a newer wrong-stage pair.
SYNC=runpy.run_path(str(ROOT/'scripts/sync-badminton-daily-odds.py'))
sync_row=badminton_row('sync',provider='Betapilive')
sync_bind=SYNC['binding'](sync_row)
sync_records=[{'matchId':'sync','market':'moneyline','unit':'winner','line':'','period':'match','phase':'source_display','provider':'MoviOdds','source':'https://moviodds.com/odds?sport=badminton','bookmaker':'bet365','observationBasis':'market_polled_at','a':'Alpha','b':'Beta','dailyBinding':sync_bind,'sourceMatchId':'m1','sourceMarketGroupId':'g1','sourceSelectionId':side,'selection':side,'price':price,'quotedAt':audit_stamp,'checkedAt':audit_stamp,'downloadedAt':audit_stamp} for side,price in [('A',1.8),('B',2.1)]]
assert 'sync' in SYNC['pairs']([sync_row],sync_records,audit_now)
for flag in ({'identityVerified':False},{'sameBookmaker':False},{'stage':'live'},{'inPlay':True}):
 diag={}
 assert not SYNC['pairs']([sync_row],[dict(sync_records[0],**flag),sync_records[1]],audit_now,diag)
 assert diag['rejectedRecords'].get('explicit_identity_conflict',0)+diag['rejectedRecords'].get('phase_mismatch',0)==1
newer=dict(board_quote,checkedAt='2026-12-05T10:10:00+07:00',stage='live',sameBookmaker=True)
doc={'sport':'badminton','date':'2026-12-05','matches':[dict(sync_row,prices=[1.8,2.1],priceInfo=newer)]}
archive={'sport':'badminton','date':'2026-12-05','records':sync_records}
result=SYNC['apply'](doc,archive,audit_now)
assert result['filledMatches']==1 and result['newerRetained']==0
assert doc['matches'][0]['priceInfo']['provider']=='MoviOdds'
doc={'sport':'badminton','date':'2026-12-05','matches':[dict(sync_row,prices=[1.8,2.1],priceInfo=dict(newer,stage='prematch'))]}
assert SYNC['apply'](doc,archive,audit_now)['newerRetained']==1
print('PASS: badminton archive bridge rejects explicit negative identity and contradictory stage evidence')

# One cause per unique active badminton fixture. Distinguish actual verified
# stale board evidence from incomplete/legacy archived observations.
gap_board={'date':'2026-12-05','matches':[
 badminton_row('current',prices=[1.8,2.1],priceInfo=board_quote),
 badminton_row('archive-only'),
 badminton_row('stale',priceQuotes=[dict(board_quote,checkedAt='2026-12-05T08:00:00+07:00')]),
 badminton_row('partial'),
 badminton_row('absent'),
 badminton_row('duplicate'),badminton_row('duplicate'),
 badminton_row('terminal',status='completed')]}
gap_records=badminton_records('archive-only',identityVerified=True)+badminton_records('partial')[:1]
gap_audit=R['badminton_price_reconciliation'](gap_board,gap_records,audit_now,True,{})
assert gap_audit['activeMatches']==6
assert gap_audit['activeFixtureGapReasons']=={'verified_current':1,'duplicate_fixture':1,'archive_only_current':1,'verified_stale':1,'unverified_or_incomplete':1,'no_observation':1}
assert sum(gap_audit['activeFixtureGapReasons'].values())==gap_audit['activeMatches']
assert {r['id']:r['reason'] for r in gap_audit['activeFixtureGaps']}=={'archive-only':'archive_only_current','stale':'verified_stale','partial':'unverified_or_incomplete','absent':'no_observation','duplicate':'duplicate_fixture'}
assert gap_audit['allVerifiedBoardFresh']==1 and gap_audit['archiveCompleteFresh']==1
assert 'activeFixtureGapReasons' not in R['badminton_price_reconciliation'](gap_board,[],audit_now,False,{})
print('PASS: unique active badminton fixture gap causes with unchanged coverage and unknown archive handling')

# An explicit negative duplicate of an otherwise valid pair invalidates
# the entire exact source snapshot, not just that one record.
for flag in ({'identityVerified':False},{'sameBookmaker':False},{'sourceConflicts':['disputed']},{'conflict':True},{'stage':'live'},{'inPlay':True}):
 negative=dict(sync_records[0],**flag)
 for observations in ([negative,*sync_records],[*sync_records,negative]):
  diag={}
  assert not SYNC['pairs']([sync_row],observations,audit_now,diag)
  assert diag['rejectedGroups']=={'disputed_observation':1}
 # A different source group is independent; never quarantine unrelated
 # observations based solely on the same fixture ID or bookmaker name.
 independent=dict(negative,sourceMarketGroupId='other')
 assert 'sync' in SYNC['pairs']([sync_row],[*sync_records,independent],audit_now)
assert 'sync' in SYNC['pairs']([sync_row],sync_records+sync_records,audit_now)
print('PASS: exact badminton archive snapshot quarantine is order independent and preserves unrelated groups')

# A current source backoff must not be mistaken for an observed price,
# nor attributed to untargeted fixtures. Stale/malformed scopes are unknown.
availability=R['badminton_source_availability']
source_stamp=audit_now-dt.timedelta(minutes=5)
until=audit_now+dt.timedelta(minutes=30)
source_health={'checkedAt':source_stamp.isoformat(),'exactMarketBatchHealth':{'badminton':{'fixtureScope':{'dates':{'2026-12-05':{'scope':'today','byStatus':{'scheduled':{'fixtures':23,'withExactTarget':7,'reasonCounts':{'source_backoff':7,'not_targeted':16}},'live':{'fixtures':0,'withExactTarget':0,'reasonCounts':{}}}}}}}}}
source_ledger={'scores24.live':{'retryAfter':until.timestamp()}}
source_audit=availability(source_health,source_ledger,audit_now,'2026-12-05')
assert source_audit['hostBackoffActive'] is True and source_audit['retryAfter']==until.isoformat()
assert source_audit['todayExactMarketScope']=={'fixtures':23,'withExactTarget':7,'sourceBackoff':7,'timeBudget':0,'notTargeted':16}
assert source_audit['scopeStatus']=='measured'
for bad in ({},dict(source_health,checkedAt=(audit_now-dt.timedelta(hours=2)).isoformat()),dict(source_health,checkedAt=until.isoformat())):
 result=availability(bad,source_ledger,audit_now,'2026-12-05')
 assert result['hostBackoffActive'] and result['scopeStatus']=='not_measured' and result['todayExactMarketScope'] is None
assert not availability(source_health,{'scores24.live':{'retryAfter':float('nan')}},audit_now,'2026-12-05')['hostBackoffActive']
assert not availability(source_health,{'scores24.live':{'retryAfter':source_stamp.timestamp()}},audit_now,'2026-12-05')['hostBackoffActive']
assert availability(source_health,source_ledger,audit_now,'2026-12-06')['todayExactMarketScope'] is None
print('PASS: badminton source pause and exact target scope reported independently of quote freshness')

# Inconsistent counts must not attribute a host pause to arbitrary fixtures.
import copy
for bad_counts in ({'source_backoff':8,'not_targeted':16},{'source_backoff':6,'not_targeted':17},{'source_backoff':True,'not_targeted':16,'time_budget':6}):
 malformed=copy.deepcopy(source_health)
 malformed['exactMarketBatchHealth']['badminton']['fixtureScope']['dates']['2026-12-05']['byStatus']['scheduled']['reasonCounts']=bad_counts
 assert availability(malformed,source_ledger,audit_now,'2026-12-05')['todayExactMarketScope'] is None
print('PASS: inconsistent badminton source scope remains unmeasured')

# Report all measured exact-target causes, not just cooldown or time budget.
# Today's source scope is diagnostic only, not a fresh-price coverage numerator.
named_missing=copy.deepcopy(source_health)
named_missing['exactMarketBatchHealth']['badminton']['fixtureScope']['dates']['2026-12-05']['byStatus']['scheduled']['reasonCounts']={'bookmaker_not_disclosed':7,'not_targeted':16}
audit=availability(named_missing,source_ledger,audit_now,'2026-12-05')
assert audit['todayExactMarketReasons']=={'bookmaker_not_disclosed':7,'not_targeted':16}
assert audit['todayExactMarketScope']['sourceBackoff']==0 and audit['hostBackoffActive']
mixed=copy.deepcopy(named_missing)
mixed['exactMarketBatchHealth']['badminton']['fixtureScope']['dates']['2026-12-05']['byStatus']['live']={'fixtures':3,'withExactTarget':3,'reasonCounts':{'bookmaker_not_disclosed':1,'no_markets':2}}
assert availability(mixed,{},audit_now,'2026-12-05')['todayExactMarketReasons']=={'bookmaker_not_disclosed':8,'no_markets':2,'not_targeted':16}
assert availability(named_missing,{},audit_now+dt.timedelta(hours=2),'2026-12-05')['todayExactMarketReasons'] is None
invalid=copy.deepcopy(named_missing)
invalid['exactMarketBatchHealth']['badminton']['fixtureScope']['dates']['2026-12-05']['byStatus']['scheduled']['reasonCounts']={'':7,'not_targeted':16}
assert availability(invalid,{},audit_now,'2026-12-05')['todayExactMarketReasons'] is None
print('PASS: badminton exact-market reasons distinguish unnamed bookmaker responses and untargeted fixtures from host pause')

# Attribute gaps to the fixture provider, not the origin of archived odds.
# Conflicting duplicate providers have their own bucket and count once.
provider_board={'date':'2026-12-05','matches':[
 badminton_row('current',provider='Scores24',prices=[1.8,2.1],priceInfo=board_quote),
 badminton_row('archive-only',provider='Scores24'),
 badminton_row('absent',provider='Betapilive'),
 badminton_row('duplicate',provider='SportsAPI'),
 badminton_row('duplicate',provider='Scores24')]}
provider_audit=R['badminton_price_reconciliation'](provider_board,gap_records,audit_now,True,{})
by_provider={v['provider']:v for v in provider_audit['activeFixtureGapsByProvider']}
assert by_provider['Scores24']['activeMatches']==2 and by_provider['Scores24']['verified_current']==1 and by_provider['Scores24']['archive_only_current']==1
assert by_provider['Betapilive']['no_observation']==1
assert by_provider['ambiguous_provider']['duplicate_fixture']==1
assert sum(v['activeMatches'] for v in by_provider.values())==provider_audit['activeMatches']
for reason,count in provider_audit['activeFixtureGapReasons'].items():
 assert sum(v[reason] for v in by_provider.values())==count
provider_board['matches'].reverse()
assert R['badminton_price_reconciliation'](provider_board,gap_records,audit_now,True,{})['activeFixtureGapsByProvider']==provider_audit['activeFixtureGapsByProvider']
# Recycled IDs with a conflicting date must never receive another row's
# archived pair, even when the other row was excluded from the day filter.
wrong_day=dict(sync_row,date='2026-12-06')
for rows in ([dict(sync_row),wrong_day],[wrong_day,dict(sync_row)]):
 test_doc={'sport':'badminton','date':'2026-12-05','matches':copy.deepcopy(rows)}
 original=copy.deepcopy(test_doc)
 result=SYNC['apply'](test_doc,archive,audit_now)
 assert result['changes']==0 and result['priceDiagnostics']['duplicateFixtureIds']==1 and test_doc==original
test_doc={'sport':'badminton','date':'2026-12-05','matches':[dict(sync_row),dict(wrong_day,id='unrelated')]}
assert SYNC['apply'](test_doc,archive,audit_now)['filledMatches']==1
assert test_doc['matches'][1]['prices']==[None,None]
print('PASS: badminton provider gap counts reconcile and archive projection excludes cross-date duplicate IDs')

# A displayed archive bridge is not a second independent observation.
# Preserve real named observations, even when a projection was selected.
arch_quotes=BADMINTON_ARCHIVE['badminton_archive_quotes']
projection=SYNC['pairs']([sync_row],sync_records,audit_now)['sync']
projected_row=dict(sync_row,prices=[1.8,2.1],priceInfo=projection,priceQuotes=[projection])
assert arch_quotes(projected_row,audit_now,Q)==[]
assert arch_quotes(dict(projected_row,priceQuotes=[]),audit_now,Q)==[]
legacy_projection=dict(board_quote,observationBasis='archive_verified_pair')
assert arch_quotes(dict(projected_row,priceInfo=legacy_projection,priceQuotes=[]),audit_now,Q)==[]
assert arch_quotes(dict(projected_row,priceQuotes=[projection,board_quote]),audit_now,Q)==[board_quote]
assert arch_quotes(dict(projected_row,priceInfo=board_quote),audit_now,Q)==[board_quote]
assert arch_quotes(dict(projected_row,priceInfo=board_quote,prices=[1.9,2.1]),audit_now,Q)==[]
assert BADMINTON_ARCHIVE['badminton_archive_evidence'](sync_row,dict(board_quote,sameBookmaker=False))['identityVerified'] is False
print('PASS: badminton archive projection never re-enters source history and explicit bookmaker conflict remains unverified')

# A duplicate active ID with a verified quote cannot contribute to either
# board numerator, regardless of ordering or provider attribution.
duplicate_fresh=[badminton_row('dupe',provider='Scores24',prices=[1.8,2.1],priceInfo=board_quote),badminton_row('dupe',provider='SportsAPI')]
unique_fresh=badminton_row('single',provider='Scores24',priceQuotes=[board_quote])
for duplicate_rows in (duplicate_fresh,duplicate_fresh[::-1]):
 duplicate_doc={'date':'2026-12-05','matches':duplicate_rows+[unique_fresh]}
 duplicate_report=R['badminton_price_reconciliation'](duplicate_doc,badminton_records('dupe',identityVerified=True),audit_now,True,{})
 assert duplicate_report['activeMatches']==2
 assert duplicate_report['selectedBoardFresh']==0 and duplicate_report['allVerifiedBoardFresh']==1
 assert duplicate_report['activeFixtureGapReasons']['duplicate_fixture']==1
 assert duplicate_report['activeFixtureGapReasons']['verified_current']==1
 assert duplicate_report['selectedBoardActiveCoveragePct']==0
 assert duplicate_report['verifiedBoardActiveCoveragePct']==50
 assert duplicate_report['archiveActiveCoveragePct']==50
 assert duplicate_report['archiveOnlyActiveIds']==['dupe']
print('PASS: badminton unique active board numerators and explicit coverage denominators reconcile')

# Explain archive-only candidates using the real display bridge validator
# without writing a daily board or changing coverage.
bridge_doc={'date':'2026-12-05','matches':[sync_row,badminton_row('legacy-only')]}
bridge_history=sync_records+badminton_records('legacy-only',identityVerified=True)
bridge_report=R['badminton_price_reconciliation'](bridge_doc,bridge_history,audit_now,True,{})
bridge_checks={v['id']:v for v in bridge_report['archiveOnlyBridgeAudit']['fixtures']}
assert bridge_checks['sync']['status']=='eligible_now'
assert bridge_checks['legacy-only']['status']=='not_eligible_now'
assert bridge_checks['legacy-only']['diagnostics']['rejectedRecords']['other_provider_or_market']==2
assert bridge_report['selectedBoardFresh']==0 and bridge_report['archiveCompleteFresh']==2
assert sync_row['prices']==[None,None]
dup_doc={'date':'2026-12-05','matches':[sync_row,dict(sync_row)]}
dup_report=R['badminton_price_reconciliation'](dup_doc,sync_records,audit_now,True,{})
assert dup_report['archiveOnlyBridgeAudit']['fixtures']==[{'id':'sync','status':'duplicate_fixture'}]
wrong_day_doc={'date':'2026-12-05','matches':[dict(sync_row,date='2026-12-06')]}
wrong_day_report=R['badminton_price_reconciliation'](wrong_day_doc,sync_records,audit_now,True,{})
assert wrong_day_report['archiveOnlyBridgeAudit']['fixtures']==[{'id':'sync','status':'date_mismatch'}]
print('PASS: badminton archive-only display eligibility diagnostics use the real bridge without writes')


# Near-start missing A/B gets a bounded bonus without weakening source cooldown.
gap_priority=M['scheduled_price_gap_priority']
bangkok=dt.datetime(2026,12,7,9,tzinfo=M['TZ'])
candidate=[None]*17;candidate[5]='scheduled';candidate[8]=[None,None];candidate[11]='Thailand'
for clock,expected in [('09:00',10),('11:00',10),('11:01',5),('15:00',5),('15:01',0),('08:59',0),(None,0),('25:00',0)]:
 candidate[1]=clock
 assert gap_priority({},candidate,bangkok,bangkok.date())==expected
candidate[1]='10:00'
assert gap_priority({},candidate,bangkok,bangkok.date()+dt.timedelta(days=1))==0
assert gap_priority({'winnerComplete':True},candidate,bangkok,bangkok.date())==0
assert gap_priority({'lastError':'network'},candidate,bangkok,bangkok.date())==0
assert gap_priority({'lastSourceMarketOutcomes':{'checkedAt':bangkok.isoformat(),'outcomes':{'moneyline':'source_reports_zero'}}},candidate,bangkok,bangkok.date())==0
candidate[8]=[1.7,2.1]
assert gap_priority({},candidate,bangkok,bangkok.date())==0
candidate[8]=[1.7,None]
assert gap_priority({},candidate,bangkok,bangkok.date())==10
candidate[5]='completed'
assert gap_priority({},candidate,bangkok,bangkok.date())==0
print('PASS: near-start scheduled A/B gaps receive bounded recovery priority, with zero-offer and terminal guards.')


# A fresh untimed listing pair can trigger a modest recovery bonus, but
# unknown kickoff, old listing odds and failed detail checks are not proof.
timed_row=[None]*17;timed_row[1]='12:00';timed_row[5]='scheduled';timed_row[11]='Thailand';timed_row[16]={'freshPrices':[1.8,2.1],'checkedAt':fresh_stamp}
untimed=list(timed_row);untimed[1]=None;untimed[11]='source-date-unknown-time'
unverified_clock=list(timed_row);unverified_clock[11]='source-date-unknown-time'
no_pair=list(untimed);no_pair[16]={'freshPrices':[None,None],'checkedAt':fresh_stamp}
assert priority({},untimed,now)==priority({},no_pair,now)+12
assert priority({},unverified_clock,now)==priority({},untimed,now)
assert priority({},timed_row,now)==priority({},untimed,now)+16
for pair in ([1.8,None],[float('inf'),2.1],[True,2.1]):
    invalid=list(untimed);invalid[16]={'freshPrices':pair,'checkedAt':fresh_stamp}
    assert priority({},invalid,now)==priority({},no_pair,now)
assert priority({'lastError':'network'},untimed,now)==priority({'lastError':'network'},no_pair,now)
assert priority({'winnerComplete':True,'winnerCheckedAt':fresh_stamp},untimed,now)==priority({'winnerComplete':True,'winnerCheckedAt':fresh_stamp},no_pair,now)
candidate[5]='scheduled';candidate[11]='source-date-unknown-time'
assert gap_priority({},candidate,bangkok,bangkok.date())==0
assert not M['hourly_eligible']({'lastAttemptAt':fresh_stamp},now.date(),now.date(),now)
print('PASS: bounded untimed listing A/B recovery and explicit confirmed-start guards.')


# Per-fixture source outcomes retain exact attempted identity, including
# distinct zero-offer and scoreboard-missing responses. Newer evidence wins.
record_gap=M['record_winner_gap_fixture'];batch={}
record_gap(batch,'te-100','women-doubles','scheduled','source_reports_zero',fresh_stamp)
record_gap(batch,'te-101','men-singles','scheduled','identity_rejected',fresh_stamp,
           {'identityEvidence':{'reason':'scoreboard_missing'}})
record_gap(batch,'te-102','women-singles','scheduled','complete_ab',fresh_stamp)
record_gap(batch,'invalid','men-singles','scheduled','source_reports_zero',fresh_stamp)
record_gap(batch,'te-103','men-singles','scheduled','source_reports_zero','invalid')
record_gap(batch,'te-100','women-doubles','scheduled','complete_ab',old_stamp)
assert set(batch['winnerFixtureOutcomes'])=={'te-100','te-101','te-102'}
assert batch['winnerFixtureOutcomes']['te-100']['outcome']=='source_reports_zero'
assert batch['winnerFixtureOutcomes']['te-101']['identityReason']=='scoreboard_missing'
record_gap(batch,'te-100','women-doubles','scheduled','complete_ab',fresh_stamp)
assert batch['winnerFixtureOutcomes']['te-100']['outcome']=='conflicting_attempt'
record_gap(batch,'te-100','women-doubles','scheduled','complete_ab',now.isoformat())
assert batch['winnerFixtureOutcomes']['te-100']['outcome']=='complete_ab'
print('PASS: exact fixture-level source attempt audit, chronology and conflict guards.')


# Reconcile exact currently missing fixtures with recent source outcomes.
gap_audit=R['tennis_source_gap_audit']
audit_day='2026-11-27'
audit_batch={'lastAttemptAt':'2026-11-27T11:45:00+07:00','finishedAt':'2026-11-27T12:00:00+07:00',
 'audit':{'winnerFixtureOutcomes':{
 'te-1':{'outcome':'source_reports_zero','category':'women-doubles','checkedAt':fresh_stamp},
 'te-2':{'outcome':'identity_rejected','category':'men-singles','checkedAt':fresh_stamp,'identityReason':'scoreboard_missing'},
 'te-3':{'outcome':'complete_ab','category':'women-singles','checkedAt':fresh_stamp},
 'te-4':{'outcome':'complete_ab','category':'women-singles','checkedAt':future_stamp},
 'te-5':{'outcome':'complete_ab','category':'women-singles','checkedAt':old_stamp},
 'te-99':{'outcome':'source_reports_zero','category':'men-singles','checkedAt':fresh_stamp}}}}
attempt={'lastHourlyAttemptByFixtureDate':{audit_day:audit_batch}}
missing={'te-1','te-2','te-3','te-4','te-5','te-6'}
gap_report=gap_audit(missing,audit_day,now,attempt)
assert gap_report['recentBatchAvailable'] is True
assert gap_report['reasonCounts']=={'source_reports_zero':1,'identity_rejected':1,'source_complete_archive_gap':1,'no_recent_fixture_attempt':3}
assert gap_report['byCategory']['women-doubles']['source_reports_zero']['matchIds']==['te-1']
assert sum(gap_report['reasonCounts'].values())==len(missing)
for when,which in ((now+dt.timedelta(hours=2),audit_day),(now,'2026-11-28')):
    result=gap_audit(missing,which,when,attempt)
    assert not result['recentBatchAvailable'] and result['reasonCounts']=={'no_recent_fixture_attempt':6}
assert gap_audit(set(),audit_day,now,attempt)['reasonCounts']=={}
assert gap_audit(missing,audit_day,now,{})['reasonCounts']=={'no_recent_fixture_attempt':6}
print('PASS: exact same-date fresh source gap reconciliation, archive discrepancy and stale evidence guards.')

# Work queues are exclusive diagnostic assignments; source zero is not a
# promise that a backup exists, and a missing legacy detail map is not a batch.
assert gap_report['identityRejectReasons']=={'scoreboard_missing':{'matches':1,'matchIds':['te-2']}}
assert gap_report['recoveryLanes']=={
 'check_alternative_source':{'matches':1,'matchIds':['te-1']},
 'inspect_archive_pipeline':{'matches':1,'matchIds':['te-3']},
 'normal_retry':{'matches':3,'matchIds':['te-4','te-5','te-6']},
 'verify_fixture_identity':{'matches':1,'matchIds':['te-2']}}
assert sum(v['matches'] for v in gap_report['recoveryLanes'].values())==len(missing)
legacy={'lastHourlyAttemptByFixtureDate':{audit_day:{**audit_batch,'audit':{'attempted':6}}}}
assert not gap_audit(missing,audit_day,now,legacy)['recentBatchAvailable']
assert gap_audit(missing,audit_day,now,legacy)['recoveryLanes']['normal_retry']['matches']==6
print('PASS: tennis gap work queues and scoreboard rejection diagnostics, legacy absence guards.')


# Alternate-source mapping evidence must be recent, same kickoff and unique.
alt_audit=R['tennis_alternate_source_audit']
alt_day='2026-11-27'
def alt_fixture(mid,basis='Thailand'):
    row=[None]*17;row[0]=mid;row[1]='14:00';row[11]=basis
    return row
alt_doc={'matches':[alt_fixture('te-1'),alt_fixture('te-2'),
                    alt_fixture('te-3','source-date-unknown-time'),
                    alt_fixture('te-4'),alt_fixture('te-5')]}
alt_ids={'te-1','te-2','te-3','te-4','te-5'}
alt_start='2026-11-27T07:00:00+00:00'
def alt_link(mid,sid,kickoff=alt_start):
    return {'matchId':mid,'sourceMatchId':sid,'kickoff':kickoff}
def alt_catalog(mid,sid,kickoff=alt_start):
    return {'matchId':mid,'sourceMatchId':sid,'kickoffUtc':kickoff,'state':'matched'}
alt_mapping={'sport':'tennis','checkedAt':fresh_stamp,
 'verified':[alt_link('te-1','101'),alt_link('te-3','103'),
             alt_link('te-4','104'),alt_link('te-5','105'),alt_link('te-5','106')],
 'sourceCatalog':[alt_catalog('te-1','101'),alt_catalog('te-3','103'),
                  alt_catalog('te-4','104','2026-11-27T08:00:00+00:00'),
                  alt_catalog('te-5','105'),alt_catalog('te-5','106')]}
alt_report=alt_audit(alt_doc,alt_ids,alt_day,now,alt_mapping)
assert alt_report['recentBoardAvailable']
assert alt_report['reasonCounts']=={'verified_link_missing_fresh_archive_pair':1,
 'no_verified_alternate_link':1,'unconfirmed_or_duplicate_fixture_start':1,
 'alternate_link_evidence_mismatch':1,'ambiguous_alternate_link':1}
assert alt_report['groups']['verified_link_missing_fresh_archive_pair']['matchIds']==['te-1']
assert sum(alt_report['reasonCounts'].values())==len(alt_ids)
for stamp in (old_stamp,future_stamp,'invalid'):
    result=alt_audit(alt_doc,alt_ids,alt_day,now,{**alt_mapping,'checkedAt':stamp})
    assert not result['recentBoardAvailable'] and result['reasonCounts']=={'no_recent_alternate_board':5}
duplicate_doc={'matches':alt_doc['matches']+[alt_fixture('te-1')]}
assert alt_audit(duplicate_doc,{'te-1'},alt_day,now,alt_mapping)['reasonCounts']=={'unconfirmed_or_duplicate_fixture_start':1}
print('PASS: alternate-source exact mapping diagnostics, no inferred prices, stale and duplicate guards.')
# The collector accepts only strictly sub-minute rounding. The report
# must recognize the same binding without allowing discordant evidence.
for seconds,reason in ((-59,'verified_link_missing_fresh_archive_pair'),(0,'verified_link_missing_fresh_archive_pair'),(59,'verified_link_missing_fresh_archive_pair'),(60,'alternate_link_evidence_mismatch'),(-60,'alternate_link_evidence_mismatch')):
    kick=(dt.datetime.fromisoformat(alt_start)+dt.timedelta(seconds=seconds)).isoformat()
    rounded={**alt_mapping,'verified':[alt_link('te-1','101',kick)],'sourceCatalog':[alt_catalog('te-1','101',kick)]}
    assert alt_audit(alt_doc,{'te-1'},alt_day,now,rounded)['reasonCounts']=={reason:1}
discordant={**alt_mapping,'verified':[alt_link('te-1','101','2026-11-27T07:00:30+00:00')],'sourceCatalog':[alt_catalog('te-1','101')]}
assert alt_audit(alt_doc,{'te-1'},alt_day,now,discordant)['reasonCounts']=={'alternate_link_evidence_mismatch':1}
midnight=alt_fixture('te-1');midnight[1]='00:00'
prior_day='2026-11-26T16:59:59+00:00'
crossday={**alt_mapping,'verified':[alt_link('te-1','101',prior_day)],'sourceCatalog':[alt_catalog('te-1','101',prior_day)]}
assert alt_audit({'matches':[midnight]},{'te-1'},alt_day,now,crossday)['reasonCounts']=={'alternate_link_evidence_mismatch':1}
print('PASS: alternate audit sub-minute rounding, exact source timestamp agreement and local-date guard.')


# A smaller subsequent batch cannot erase recent exact source outcomes.
roll=M['recent_winner_fixture_outcomes']
first={'refreshMode':'hourly','attemptedThisRun':1,'lastAttemptAt':'2026-11-27T11:45:00+07:00','finishedAt':'2026-11-27T12:00:00+07:00','attemptedByDate':{audit_day:{'attempted':1,'winnerFixtureOutcomes':{'te-1':{'outcome':'source_reports_zero','category':'women-doubles','status':'scheduled','checkedAt':fresh_stamp}}}}}
second={'refreshMode':'hourly','attemptedThisRun':1,'lastAttemptAt':'2026-11-27T12:02:00+07:00','finishedAt':'2026-11-27T12:10:00+07:00','attemptedByDate':{audit_day:{'attempted':1,'winnerFixtureOutcomes':{'te-2':{'outcome':'complete_ab','category':'men-singles','status':'scheduled','checkedAt':'2026-11-27T12:05:00+07:00'}}}}}
first_saved={**first,'recentWinnerFixtureOutcomes':roll({},first,day)}
rolling=roll(first_saved,second,day)
assert set(rolling[audit_day])=={'te-1','te-2'}
latest=M['latest_hourly_attempts_by_date'](first_saved,second,day)
combined={'lastHourlyAttemptByFixtureDate':latest,'recentWinnerFixtureOutcomes':rolling}
assert gap_audit({'te-1','te-2'},audit_day,now,combined)['reasonCounts']=={'source_reports_zero':1,'source_complete_archive_gap':1}
assert latest[audit_day]['audit']['attempted']==1
assert gap_audit({'te-1','te-2'},audit_day,now+dt.timedelta(hours=2),combined)['reasonCounts']=={'no_recent_fixture_attempt':2}
assert roll({'recentWinnerFixtureOutcomes':rolling},{'finishedAt':'2026-11-27T14:30:00+07:00'},day)=={}
print('PASS: rolling exact source outcomes survive partial batches, expire within an hour and preserve batch totals.')

# Untested and long-overdue scheduled winner gaps deserve a bounded bonus.
overdue=M['overdue_winner_gap_priority']
gap_row=[None]*17;gap_row[5]='scheduled'
assert overdue({},gap_row,day,day,now)==12
for minutes,bonus in ((60,0),(119,0),(120,4),(179,4),(180,8),(240,8)):
    old={'lastAttemptAt':(now-dt.timedelta(minutes=minutes)).isoformat()}
    assert overdue(old,gap_row,day,day,now)==bonus
for old in ({'lastAttemptAt':'invalid'},{'lastAttemptAt':future_stamp},{'winnerComplete':True},{'lastError':'network'},
            {'lastSourceMarketOutcomes':{'checkedAt':fresh_stamp,'outcomes':{'moneyline':'source_reports_zero'}}}):
    assert overdue(old,gap_row,day,day,now)==0
assert overdue({},gap_row,day+dt.timedelta(days=1),day,now)==0
for status in ('completed','retired','walkover','cancelled','postponed'):
    gap_row[5]=status
    assert overdue({},gap_row,day,day,now)==0
gap_row[5]='scheduled'
assert not M['hourly_eligible']({'lastAttemptAt':fresh_stamp},day,day,now)
print('PASS: bounded overdue active winner recovery priority without weakening eligibility, cooldown or terminal guards.')

# Production builder must pass the rolling map into the gap audit, not
# merely support it in an isolated unit test. Keep the public summary small.
report_code=(ROOT/'scripts/report-odds-freshness.py').read_text()
assert "tennis_source_gap_audit(tennis_report['winnerAudit']['recoveryMatchIds'],day,now,{**report['tennisAttempt'],'recentWinnerFixtureOutcomes':tennis.get('recentWinnerFixtureOutcomes',{})})" in report_code
print('PASS: production source-gap report receives retained rolling evidence.')

# Equal timestamp contradictions must not silently prefer the rolling map.
conflicting={'lastHourlyAttemptByFixtureDate':latest,'recentWinnerFixtureOutcomes':{
    audit_day:{'te-2':{**rolling[audit_day]['te-2'],'outcome':'source_reports_zero'}}}}
assert gap_audit({'te-2'},audit_day,now,conflicting)['reasonCounts']=={'conflicting_attempt':1}
newer={'lastHourlyAttemptByFixtureDate':latest,'recentWinnerFixtureOutcomes':{
    audit_day:{'te-2':{**rolling[audit_day]['te-2'],'outcome':'source_reports_zero','checkedAt':'2026-11-27T12:06:00+07:00'}}}}
assert gap_audit({'te-2'},audit_day,now,newer)['reasonCounts']=={'source_reports_zero':1}
print('PASS: equal-time contradictory source diagnostics are quarantined; newer evidence takes precedence.')

# Combined recovery lanes reconcile distinct current missing IDs only.
joint=R['tennis_combined_gap_queue']
def ids(*values):return {'matchIds':list(values)}
primary={'byCategory':{'women-doubles':{'source_reports_zero':ids('te-1','te-5'),'identity_rejected':ids('te-2')},
                     'men-singles':{'source_complete_archive_gap':ids('te-3'),'no_recent_fixture_attempt':ids('te-4','te-6','te-9')}}}
alternate={'groups':{'no_verified_alternate_link':ids('te-1','te-2','te-3','te-4'),
                     'unconfirmed_or_duplicate_fixture_start':ids('te-5'),
                     'verified_link_missing_fresh_archive_pair':ids('te-6')}}
combined=joint({'te-1','te-2','te-3','te-4','te-5','te-6'},primary,alternate)
assert combined['missingMatches']==6
assert combined['lanes']=={'review_alternate_source_identity':{'matches':1,'matchIds':['te-1']},
 'review_source_identity':{'matches':1,'matchIds':['te-2']},
 'inspect_verified_archive_gap':{'matches':2,'matchIds':['te-3','te-6']},
 'normal_source_retry':{'matches':1,'matchIds':['te-4']},
 'review_fixture_start':{'matches':1,'matchIds':['te-5']}}
assert sum(sum(v.values()) for v in combined['bySourceReason'].values())==6
assert joint({'te-1'},primary,{'groups':{'a':ids('te-1'),'b':ids('te-1')}})['lanes']=={'review_conflicting_evidence':{'matches':1,'matchIds':['te-1']}}
assert joint({'te-7'},{},{})['lanes']=={'review_remaining_gap':{'matches':1,'matchIds':['te-7']}}
assert joint(set(),primary,alternate)['lanes']=={}
print('PASS: combined primary/alternate gap queues are exclusive, current-ID scoped and conflict-safe.')

# Retained review candidates are advisory, and each current missing ID
# belongs to one reason. Never turn a similarity score into a binding.
review_evidence=R['tennis_alternate_review_evidence']
def review_row(sid,mid,similarity=1,same=False,start=alt_start):
    return {'sourceMatchId':sid,'status':'review_only','kickoff':alt_start,'candidates':[
        {'matchId':mid,'start':start,'nameSimilarity':similarity,'sameLeague':same}]}
review_board={'sport':'tennis','checkedAt':fresh_stamp,'reviewOnly':[
    review_row('101','te-1'),review_row('102','te-2',0.9),
    review_row('103','te-3',start='2026-11-27T07:05:00+00:00'),
    review_row('104','te-4'),review_row('105','te-4'),
    review_row('106','te-9')]}
review_ids={'te-1','te-2','te-3','te-4','te-5'}
review_result=review_evidence(review_ids,alt_day,now,review_board)
assert review_result['reasonCounts']=={'competition_review_required':1,'identity_review_required':1,'kickoff_review_required':1,'multiple_review_candidates':1,'no_review_candidate':1}
assert sum(review_result['reasonCounts'].values())==len(review_ids)
assert review_result['groups']['competition_review_required']['matchIds']==['te-1']
for checked in (old_stamp,future_stamp,'invalid'):
    assert review_evidence(review_ids,alt_day,now,{**review_board,'checkedAt':checked})['reasonCounts']=={'no_recent_review_board':5}
assert review_evidence({'te-1'},'2026-11-28',now,review_board)['reasonCounts']=={'no_review_candidate':1}
assert review_evidence(set(),alt_day,now,review_board)['reasonCounts']=={}
print('PASS: advisory alternate review evidence distinguishes competition, names, kickoff, ambiguity and stale boards without promoting prices.')

# Joining retained advisory evidence to the recovery queue must preserve
# every existing lane and count each current missing fixture exactly once.
joined_review=joint({'te-1','te-2','te-3','te-4','te-5','te-6'},primary,alternate,review_result)
assert joined_review['lanes']==combined['lanes']
assert joined_review['bySourceReason']==combined['bySourceReason']
assert joined_review['alternateReviewByLane']['review_alternate_source_identity']=={'competition_review_required':{'matches':1,'matchIds':['te-1']}}
assert joined_review['alternateReviewByLane']['inspect_verified_archive_gap']=={
    'kickoff_review_required':{'matches':1,'matchIds':['te-3']},
    'unknown':{'matches':1,'matchIds':['te-6']}}
assert joined_review['alternateReviewByLane']['normal_source_retry']=={'multiple_review_candidates':{'matches':1,'matchIds':['te-4']}}
assert sum(e['matches'] for lane in joined_review['alternateReviewByLane'].values() for e in lane.values())==6
conflicting_review={'groups':{'identity_review_required':ids('te-1','te-9'),'competition_review_required':ids('te-1')}}
assert joint({'te-1'},primary,alternate,conflicting_review)['alternateReviewByLane']=={
    'review_alternate_source_identity':{'conflicting_classification':{'matches':1,'matchIds':['te-1']}}}
assert joint(set(),primary,alternate,review_result)['alternateReviewByLane']=={}
assert "tennis_report['alternateSourceAudit'],tennis_report['alternateReviewEvidence'])" in report_code
print('PASS: advisory evidence is joined per recovery lane without changing priorities or counting out-of-scope fixtures.')

# Partition recovery gaps by fixture lifecycle without relaxing freshness
# or treating postponed, unknown or conflicting status as fetchable.
scope_audit=R['tennis_recovery_status_scope']
def status_fixture(mid,state):
    return [mid,None,None,None,None,state]
scope_fixture={'matches':[status_fixture('te-1','scheduled'),status_fixture('te-2','live'),
    status_fixture('te-3','completed'),status_fixture('te-4','postponed'),
    status_fixture('te-5','scheduled'),status_fixture('te-5','cancelled'),
    status_fixture('te-7','live'),status_fixture('te-1','scheduled')]}
scope_ids={'te-1','te-2','te-3','te-4','te-5','te-6'}
scope=scope_audit(scope_fixture,scope_ids,combined)
assert scope['missingMatches']==6
assert scope['byScope']=={'active':{'matches':2,'matchIds':['te-1','te-2']},
    'status_review':{'matches':3,'matchIds':['te-4','te-5','te-6']},
    'terminal':{'matches':1,'matchIds':['te-3']}}
assert scope['byStatus']['conflicting']['matchIds']==['te-5']
assert scope['byStatus']['unknown']['matchIds']==['te-6']
assert scope['byLane']['inspect_verified_archive_gap']=={
    'status_review':{'matches':1,'matchIds':['te-6']},
    'terminal':{'matches':1,'matchIds':['te-3']}}
assert sum(e['matches'] for lane in scope['byLane'].values() for e in lane.values())==6
assert scope_audit(scope_fixture,{'te-1'},{'lanes':{'a':ids('te-1'),'b':ids('te-1')}})['byLane']=={
    'conflicting_classification':{'active':{'matches':1,'matchIds':['te-1']}}}
assert scope_audit(scope_fixture,{'te-1'},{})['byLane']=={'unknown':{'active':{'matches':1,'matchIds':['te-1']}}}
assert scope_audit(scope_fixture,set(),combined)['byScope']=={}
assert "tennis_recovery_status_scope(tennis_fixture,tennis_report['winnerAudit']['recoveryMatchIds'],tennis_report['combinedGapQueue'])" in report_code
print('PASS: current fixture status scopes preserve all missing IDs and lanes, exclude outside IDs, and isolate ambiguous lifecycle evidence.')

# A recent exact active gap can affect only queue ranking, not eligibility
# or acceptance. Conflicting or unmeasured evidence gives no extra weight.
hints_fn=M['active_recovery_hints']
priority_fn=M['active_recovery_priority']
hint_day=now.date()
hint_report={'date':hint_day.isoformat(),'generatedAt':fresh_stamp,'sports':{'tennis':{
    'winnerAudit':{'recoveryMatchIds':['te-1','te-2','te-3','te-4','te-5']},
    'recoveryStatusScope':{'byScope':{'active':ids('te-1','te-2','te-3','te-4','te-9')},
    'byLane':{'review_source_parser':{'active':ids('te-1','te-3','te-9')},
              'normal_source_retry':{'active':ids('te-2','te-3')},
              'respect_provider_backoff':{'active':ids('te-4')},
              'review_remaining_gap':{'terminal':ids('te-5')}}}}}}
hints=hints_fn(hint_report,hint_day,now)
assert hints=={'te-1':6,'te-2':4}
for stamp in (old_stamp,future_stamp,'invalid','2026-11-27T11:55:00'):
    assert hints_fn({**hint_report,'generatedAt':stamp},hint_day,now)=={}
assert hints_fn(hint_report,hint_day+dt.timedelta(days=1),now)=={}
assert hints_fn({'date':hint_day.isoformat(),'generatedAt':fresh_stamp},hint_day,now)=={}
hint_row=['te-1',None,None,None,None,'scheduled']
assert priority_fn(hints,{},hint_row,hint_day,hint_day,now)==6
hint_row[5]='live'
assert priority_fn(hints,{},hint_row,hint_day,hint_day,now)==6
for status in ('completed','retired','walkover','cancelled','postponed','unknown','unconfirmed'):
    hint_row[5]=status
    assert priority_fn(hints,{},hint_row,hint_day,hint_day,now)==0
hint_row[5]='scheduled'
for state in ({'lastAttemptAt':fresh_stamp},{'lastAttemptAt':future_stamp},{'lastError':'network'},
              {'winnerComplete':True},{'lastSourceMarketOutcomes':{'checkedAt':fresh_stamp,'outcomes':{'moneyline':'source_reports_zero'}}}):
    assert priority_fn(hints,state,hint_row,hint_day,hint_day,now)==0
assert priority_fn(hints,{},hint_row,hint_day+dt.timedelta(days=1),hint_day,now)==0
collector_code=(ROOT/'scripts/refresh-market-odds.py').read_text()
assert '+active_recovery_priority(recovery_hints,old,row,day,today,now)' in collector_code
assert "active_recovery_hints(read(D/'odds-history/update-health.json'),today,now)" in collector_code
print('PASS: current active audit hints rank only eligible missing fixtures; conflicts, stale reports and provider failures cannot boost priority.')

# Zero offers are temporary; separate alternate-source advisory actions
# without converting a candidate into an accepted link or a price.
zero_actions=R['tennis_zero_offer_actions']
zprimary={'byCategory':{'singles':{'source_reports_zero':ids('te-1','te-2','te-3','te-4','te-5','te-6','te-7','te-8','te-9','te-10'),
                                     'identity_rejected':ids('te-10','te-11')}}}
zalternate={'groups':{'no_verified_alternate_link':ids('te-1','te-2','te-3'),
                       'unconfirmed_or_duplicate_fixture_start':ids('te-4'),
                       'verified_link_missing_fresh_archive_pair':ids('te-5'),
                       'ambiguous_alternate_link':ids('te-6'),
                       'no_recent_alternate_board':ids('te-7'),
                       'alternate_link_evidence_mismatch':ids('te-6')}}
zreview={'groups':{'competition_review_required':ids('te-1'),
                    'no_review_candidate':ids('te-2','te-3','te-4','te-5','te-6'),
                    'no_recent_review_board':ids('te-7')}}
zscope={'byScope':{'active':ids('te-1','te-2','te-4','te-5','te-6','te-7','te-9','te-10','te-11'),
                    'terminal':ids('te-3'),'status_review':ids('te-8')}}
z=zero_actions(zprimary,zalternate,zreview,zscope)
assert z['matches']==9
assert z['actions']=={
    'competition_review_required':{'matches':1,'matchIds':['te-1']},
    'no_current_alternate_candidate':{'matches':1,'matchIds':['te-2']},
    'retain_terminal_history':{'matches':1,'matchIds':['te-3']},
    'verify_fixture_start':{'matches':1,'matchIds':['te-4']},
    'inspect_verified_alternate_archive':{'matches':1,'matchIds':['te-5']},
    'review_conflicting_evidence':{'matches':1,'matchIds':['te-6']},
    'insufficient_alternate_evidence':{'matches':2,'matchIds':['te-7','te-9']},
    'verify_fixture_status':{'matches':1,'matchIds':['te-8']}}
assert sum(v['matches'] for v in z['byScope'].values())==9
assert zero_actions({},zalternate,zreview,zscope)['actions']=={}
assert zero_actions({'byCategory':{'a':{'source_reports_zero':ids('te-1')}}},{},{},{})['actions']=={
    'verify_fixture_status':{'matches':1,'matchIds':['te-1']}}
assert "tennis_zero_offer_actions(tennis_report['sourceGapAudit'],tennis_report['alternateSourceAudit'],tennis_report['alternateReviewEvidence'],tennis_report['recoveryStatusScope'])" in report_code
print('PASS: exact primary zero-offer IDs partition into advisory recovery actions without implying alternate availability.')

# Distinguish source page shapes without relaxing exact participant proof.
page_shapes=[('<div>Unavailable</div>','no_recognized_match_structure'),
 ('<div id="oddsMenu-1">Winner</div>','winner_menu_without_scoreboard'),
 ('<table class="gDetail"><tr><td>Match</td></tr></table>','detail_table_without_scoreboard'),
 ('<div id="oddsMenu-1-data"><table><tr><td class="k1">2.1</td></tr></table></div>','winner_cells_without_scoreboard')]
for body,shape in page_shapes:
 try:P['parse'](('<div>'+body+'</div>').encode(),players,'te-101',fresh_stamp);raise AssertionError('Unverified page accepted')
 except P['ParticipantIdentityError'] as e:
  assert e.identity_evidence['reason']=='scoreboard_missing'
  assert e.identity_evidence['pageStructure']==shape
  page_batch={}
  record_gap(page_batch,'te-101','men-singles','scheduled','identity_rejected',fresh_stamp,{'identityEvidence':e.identity_evidence})
  entry=page_batch['winnerFixtureOutcomes']['te-101']
  assert entry['identityPageStructure']==shape
  page_attempt={'recentWinnerFixtureOutcomes':{audit_day:{'te-101':entry}}}
  assert gap_audit({'te-101'},audit_day,now,page_attempt)['missingScoreboardPageStructures']=={shape:{'matches':1,'matchIds':['te-101']}}
  assert gap_audit({'te-101'},audit_day,now+dt.timedelta(hours=2),page_attempt)['missingScoreboardPageStructures']=={}
assert gap_report['missingScoreboardPageStructures']=={'unspecified':{'matches':1,'matchIds':['te-2']}}
page_base={**audit_batch,'audit':{'winnerFixtureOutcomes':{'te-101':entry}}}
page_attempt={'lastHourlyAttemptByFixtureDate':{audit_day:page_base},
 'recentWinnerFixtureOutcomes':{audit_day:{'te-101':{**entry,'identityPageStructure':'no_recognized_match_structure'}}}}
assert gap_audit({'te-101'},audit_day,now,page_attempt)['reasonCounts']=={'conflicting_attempt':1}
assert gap_audit({'te-101'},audit_day,now,page_attempt)['missingScoreboardPageStructures']=={}
page_saved=M['recent_winner_fixture_outcomes']({'recentWinnerFixtureOutcomes':{audit_day:{'te-101':entry}}},{'finishedAt':now.isoformat()},now.date())
assert page_saved[audit_day]['te-101']['identityPageStructure']=='winner_cells_without_scoreboard'
print('PASS: missing-scoreboard page shapes remain rejected and survive fresh rolling diagnostics; stale and conflicting evidence excluded.')

# Join kickoff reviews only to unresolved current IDs and identical snapshot.
kickoff_gap=R['tennis_kickoff_gap_evidence']
def kickoff_ids(*values):return {'matches':len(values),'matchIds':list(values)}
kickoff_fixture={'updatedAt':fresh_stamp,'matches':[]}
for mid in ('te-1','te-2','te-3','te-4','te-5','te-5','te-6','te-7'):
    row=[None]*12;row[0]=mid;kickoff_fixture['matches'].append(row)
kickoff_alt={'groups':{'unconfirmed_or_duplicate_fixture_start':kickoff_ids('te-1','te-2','te-3','te-4','te-5','te-6','te-7')}}
kickoff_quality={'date':now.date().isoformat(),'generatedAt':now.isoformat(),'snapshotUpdatedAt':fresh_stamp,
    'missingStartReviewQueue':{'matchesByLane':{'no_verified_detail_time':[{'matchId':mid} for mid in ('te-1','te-2','te-3','te-6','te-6')], 'candidate_clock':[{'matchId':'te-4'}]}},
    'untimedCatalogueReview':{'batchValid':True,'checkedAt':fresh_stamp,'matches':[
        {'matchId':'te-1','reason':'unique_pair_review_only'},
        {'matchId':'te-2','reason':'missing_unambiguous_full_names'},
        {'matchId':'te-99','reason':'unique_pair_review_only'}]}}
k=kickoff_gap(kickoff_fixture,kickoff_alt,kickoff_quality,now.date().isoformat(),now)
assert k['matches']==7 and k['sameSnapshotQualityAvailable'] and k['recentCatalogueReviewAvailable']
assert k['groups']=={'unique_pair_review_only':kickoff_ids('te-1'),'missing_unambiguous_full_names':kickoff_ids('te-2'),
    'no_verified_detail_or_catalogue_time':kickoff_ids('te-3'),'detail_clock_review_required':kickoff_ids('te-4'),
    'duplicate_or_missing_canonical_row':kickoff_ids('te-5'),'conflicting_review_evidence':kickoff_ids('te-6'),
    'canonical_start_review_required':kickoff_ids('te-7')}
assert sum(v['matches'] for v in k['groups'].values())==7
for q in ({**kickoff_quality,'snapshotUpdatedAt':old_stamp},{**kickoff_quality,'date':'2026-11-28'},{**kickoff_quality,'generatedAt':future_stamp},{}):
    stale=kickoff_gap(kickoff_fixture,kickoff_alt,q,now.date().isoformat(),now)
    assert not stale['sameSnapshotQualityAvailable'] and stale['groups']['no_current_fixture_quality']['matches']==6
stale_cat={**kickoff_quality,'untimedCatalogueReview':{**kickoff_quality['untimedCatalogueReview'],'checkedAt':old_stamp}}
k=kickoff_gap(kickoff_fixture,kickoff_alt,stale_cat,now.date().isoformat(),now)
assert k['sameSnapshotQualityAvailable'] and not k['recentCatalogueReviewAvailable']
assert k['groups']['no_verified_detail_or_catalogue_time']==kickoff_ids('te-1','te-2','te-3')
assert kickoff_gap(kickoff_fixture,{},kickoff_quality,now.date().isoformat(),now)['matches']==0
assert "tennis_kickoff_gap_evidence(tennis_fixture,tennis_report['alternateSourceAudit'],tennis_quality,day,now)" in report_code
print('PASS: kickoff gap evidence uses exact current IDs and same snapshot; no stale or conflicting candidate promotion.')

# Detail recovery uses only existing eligible request slots.
detail_priority=M['detail_field_gap_priority']
detail_row=['te-123','12:30','event','player/a','player/b','scheduled',None,'',[],None,'singles','Thailand','2026-11-27',[None,None],[],'men',{}]
assert detail_priority({},detail_row,{},now.date(),now.date(),now)==6
assert detail_priority({'lastAttemptAt':fresh_stamp},detail_row,{},now.date(),now.date(),now)==0
assert detail_priority({'lastError':'network'},detail_row,{},now.date(),now.date(),now)==0
assert detail_priority({},detail_row,{},now.date()-dt.timedelta(days=1),now.date(),now)==0
detail_row[5]='completed'
assert detail_priority({},detail_row,{},now.date(),now.date(),now)==6
detail_row[9]='R16'
assert detail_priority({},detail_row,{'surface':'CLAY','venue':'O'},now.date(),now.date(),now)==0
detail_row[9]=None
detail_row[16]={'matchFields':{'matchId':'te-123','participants':detail_row[3:5],'discipline':'singles','sourceDate':detail_row[12],'source':'https://www.tennisexplorer.com/match-detail/?id=123','surface':'HARD','venue':'I','round':'QF'}}
assert detail_priority({},detail_row,{},now.date(),now.date(),now)==0
detail_row[16]['matchFields']['matchId']='te-999'
assert detail_priority({},detail_row,{},now.date(),now.date(),now)==6
# Missing Bangkok time and an explicitly unlinked tournament are ordering
# hints only; keep retry gates, dates, and existing fixture identity checks.
gap_meta=list(detail_row);gap_meta[1]='';gap_meta[11]='unconfirmed'
assert detail_priority({},gap_meta,{},now.date(),now.date(),now)==9
assert detail_priority({},gap_meta,{'eventIdentity':'unlinked_source_group'},now.date(),now.date(),now)==11
assert detail_priority({},detail_row,{'eventIdentity':'unlinked_source_group'},now.date(),now.date(),now)==8
assert detail_priority({'lastAttemptAt':fresh_stamp},gap_meta,{'eventIdentity':'unlinked_source_group'},now.date(),now.date(),now)==0
assert detail_priority({'lastError':'network'},gap_meta,{'eventIdentity':'unlinked_source_group'},now.date(),now.date(),now)==0
assert detail_priority({},gap_meta,{},now.date()+dt.timedelta(days=4),now.date(),now)==0
assert detail_priority({},gap_meta,{},now.date()+dt.timedelta(days=1),now.date(),now)==9
print('PASS: missing match detail fields receive bounded priority without bypassing eligibility or exact identity.')

# Daily coverage bonus is bounded and applies to tomorrow's eligible fixtures.
daily_priority=M['daily_column_gap_priority']
gap_row=['te-123','12:30','event','player/a','player/b','scheduled',None,'',[None,None],None,'singles','Thailand',now.date().isoformat(),[],[],'men',{}]
assert daily_priority({},gap_row,{},now.date(),now.date(),now)==12
assert daily_priority({},gap_row,{},now.date()+dt.timedelta(days=1),now.date(),now)==12
assert daily_priority({},gap_row,{},now.date()+dt.timedelta(days=4),now.date(),now)==0
assert daily_priority({'lastAttemptAt':fresh_stamp},gap_row,{},now.date(),now.date(),now)==0
assert daily_priority({'lastError':'network'},gap_row,{},now.date(),now.date(),now)==0
assert daily_priority({'winnerComplete':True},gap_row,{},now.date(),now.date(),now)==0
gap_row[9]='QF'
assert daily_priority({},gap_row,{'surface':'CLAY','venue':'O'},now.date(),now.date(),now)==8
gap_row[8]=[1.5,2.5]
assert daily_priority({},gap_row,{},now.date(),now.date(),now)==0
gap_row[8]=[None,None];gap_row[5]='completed'
assert daily_priority({},gap_row,{},now.date(),now.date(),now)==0
print('PASS: bounded daily A/B gap priority, future dates, completed match and cooldown protection.')
untimed_eligible=M['untimed_price_recovery_eligible']
gap_row[5]='scheduled';gap_row[1]=None;gap_row[11]='source-date-unknown-time'
assert untimed_eligible({},gap_row,now.date(),now.date(),now)
assert not untimed_eligible({'lastAttemptAt':fresh_stamp},gap_row,now.date(),now.date(),now)
assert not untimed_eligible({'lastError':'network'},gap_row,now.date(),now.date(),now)
assert not untimed_eligible({'winnerComplete':True},gap_row,now.date(),now.date(),now)
assert not untimed_eligible({},gap_row,now.date()+dt.timedelta(days=1),now.date(),now)
gap_row[8]=[1.5,2.5]
assert not untimed_eligible({},gap_row,now.date(),now.date(),now)
gap_row[8]=[None,None];gap_row[1]='12:30';gap_row[11]='Thailand'
assert not untimed_eligible({},gap_row,now.date(),now.date(),now)
gap_row[1]=None;gap_row[11]='source-date-unknown-time';gap_row[5]='completed'
assert not untimed_eligible({},gap_row,now.date(),now.date(),now)
print('PASS: untimed pair eligibility, existing prices, terminal states and retry gate.')

