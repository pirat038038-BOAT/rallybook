"""Offline MoviOdds badminton overlay regression tests. No secrets or API calls."""
import datetime as dt
import pathlib
import runpy
import tempfile

M=runpy.run_path(str(pathlib.Path(__file__).with_name('free-odds-supplement.py')))
now=dt.datetime(2026,12,10,3,tzinfo=dt.timezone.utc)
start=now-dt.timedelta(minutes=35)
poll=now-dt.timedelta(seconds=20)
source=dict(id='9991',sport='badminton',league='Open MS',home='Alpha Chen',away='Beta Lee',
            kickoff_utc=start.isoformat(),in_play=True,score='21-19,22-24,9-7',
            group_status={'940002':dict(polled_at=poll.isoformat())})
def fixture(**updates):
 return M['valid_supplemental']({**source,**updates},'badminton',now)
row=fixture()
assert row['status']=='live' and row['score']==[1,1] and row['winner'] is None
assert row['periodScores']==[[21,22,9],[19,24,7]]
assert fixture(score='30-29,0-0')['score']==[1,0]
assert fixture(score='21-20')['score']==[0,0]
assert fixture(score=None)['score']==[None,None]
for invalid in ['31-29','30-26','15-12,5-3','21-18,21-10','21-19,19-21,21-19','1-2,1-2,1-2,1-2','1-2,'*10000,True]:
 assert fixture(score=invalid)['status']=='unconfirmed'
assert fixture(kickoffConfirmed=False) is None and fixture(sourceConflicts=['conflict']) is None
assert fixture(gender='women') is None and fixture(league='Open')['gender']==''
for label,code in [('MS','MS'),('WD','WD'),('MD','MD'),('XD','XD'),('WS','WS'),("Women's Singles",'WS'),('Mixed Doubles','XD')]:
 assert M['badminton_category'](fixture(league='Open '+label))==code
def leg(side):
 return dict(group_name='Match Winner',group_id=940002,sel_id=123 if side=='H' else 456,
             fixture_id=source['id'],side=side,odds_dec=1.5 if side=='H' else 2.8,
             ts=(poll-dt.timedelta(seconds=1)).isoformat(),phase='inplay')
def parse(q):
 return M['market_row'](q,source,row,'badminton',now)
a,b=[parse(leg(s)) for s in ('H','A')]
def pair(records):
 r=dict(row)
 M['supplemental_price'](r,records,'badminton')
 return r
assert pair([b,a,b])['prices']==[1.5,2.8]
assert pair([a,b])['priceInfo']['stage']=='inplay'
assert pair([a,b])['priceInfo']['observationBasis']=='market_polled_at'
assert pair([a,b,dict(a,price=1.6)])['prices']==[None,None]
for change in [dict(sourceMarketGroupId='42'),dict(checkedAt=now.isoformat()),dict(sourceMatchId='42'),
               dict(sourceSelectionId=a['sourceSelectionId']),dict(source='wrong'),dict(phase='source_display'),
               dict(stage='prematch'),dict(a='Beta Lee'),dict(identityVerified=False),dict(bookmaker='other'),
               dict(observationBasis='last_price_change',quotedAt=b['checkedAt']),dict(price=True)]:
 assert pair([a,{**b,**change}])['prices']==[None,None],change
for change in [dict(label=source['away']),dict(phase='prematch'),dict(fixture_id=None),dict(conflict=True),dict(handicap='1')]:
 assert not parse({**leg('H'),**change})
with tempfile.TemporaryDirectory() as tmp:
 root=pathlib.Path(tmp)
 path=root/'moviodds-daily'/'badminton'/(row['date']+'.json.gz')
 def send(m,stamp):
  M['import_board'](dict(matches=[m]),'badminton',stamp,root)
  return M['read'](path,{})['matches'][0]
 pre=start-dt.timedelta(minutes=5)
 bets=[dict(leg(s),phase='prematch',ts=pre.isoformat()) for s in ('H','A')]
 first=send(dict(source,quotes=bets,in_play=False,score=None,group_status={}),pre)
 assert first['priceInfo']['observationBasis']=='last_price_change' and first['status']=='scheduled'
 assert send(source,now)['prices']==[None,None]
 current=send(dict(source,quotes=[leg('H'),leg('A')]),now)
 assert current['priceInfo']['phase']=='live'
 for age,status in [(60,'live'),(61,'unconfirmed')]:
  M['reconcile_overlays'](root,now+dt.timedelta(minutes=age))
  assert M['read'](path,{})['matches'][0]['status']==status
 assert len(M['read'](root/'odds-history'/'badminton'/path.name,{})['records'])==4
print('PASS: badminton source-only draws, live game validation, phase expiry, strict paired observations, retained history')
