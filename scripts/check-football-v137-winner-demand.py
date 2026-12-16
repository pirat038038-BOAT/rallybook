"""Offline selected 1X2 gap and forward priority regression."""
import datetime as dt
import runpy
from pathlib import Path
from zoneinfo import ZoneInfo
F=runpy.run_path(str(Path(__file__).with_name('refresh-sports-odds-fallback.py')))
now=dt.datetime(2026,12,16,10,tzinfo=ZoneInfo('Asia/Bangkok'))
row=dict(id='espn-football-1',provider='ESPN',date='2026-12-16',start='2026-12-16T12:00:00+07:00',
         status='scheduled',aId='11',bId='12',a='Alpha',b='Beta')
q=dict(provider='ESPN',market='match_winner',phase='current',stage='prematch',period='match',
       identityVerified=True,sameBookmaker=True,checkedAt='2026-12-16T09:30:00+07:00',
       sides=[dict(bookmaker='Example',price=1.8),dict(bookmaker='Example',price=4.0)],
       draw=3.2,drawBookmaker='Example',rowBinding={k:row[k] for k in ('id','provider','aId','bId','start')})
gap=F['winner_gap'];active=F['active_gap_map']
assert gap(row,'football',now)==2
assert gap({**row,'priceQuotes':[q]},'football',now)==2
selected={**row,'priceInfo':q,'prices':[1.8,4.0]}
assert gap(selected,'football',now)==0
for patch in ({'draw':None},{'drawBookmaker':'Other'},{'sameBookmaker':False},{'identityVerified':False},
              {'stage':'inplay'},{'phase':'opening'},{'sourceConflicts':['identity']},
              {'checkedAt':'2026-12-16T10:30:00+07:00'},{'rowBinding':{**q['rowBinding'],'bId':'99'}}):
    assert gap({**selected,'priceInfo':{**q,**patch}},'football',now)==2,patch
assert gap({**selected,'prices':[2.0,4.0]},'football',now)==2
assert gap({**selected,'priceInfo':{**q,'checkedAt':'2026-12-16T08:30:00+07:00'}},'football',now)==1
assert active([row,row],'football',now)=={}
for patch in ({'aId':'0'},{'a':'TBD'},{'supplemental':True},{'sourceConflicts':['identity']},
              {'kickoffConfirmed':False},{'date':'2026-12-17'},{'start':'2026-12-16T09:00:00+07:00'}):
    assert active([{**row,**patch}],'football',now)=={},patch
tomorrow={**row,'id':'espn-football-2','date':'2026-12-17','start':'2026-12-17T12:00:00+07:00'}
later={**row,'id':'espn-football-3','date':'2026-12-18','start':'2026-12-18T12:00:00+07:00'}
outside={**row,'id':'espn-football-4','date':'2026-12-19','start':'2026-12-19T12:00:00+07:00'}
assert F['football_forward_gap_rows']([row,tomorrow,later,outside],now)==[(tomorrow,2),(later,2)]
assert F['football_forward_gap_rows']([tomorrow,tomorrow],now)==[]
assert F['football_daily_gap_maps']([selected,tomorrow,later],now,['2026-12-16','2026-12-17','2026-12-18'])=={
    '2026-12-16':{row['id']:0},'2026-12-17':{tomorrow['id']:2},'2026-12-18':{later['id']:2}}
assert F['recovery_metrics']({row['id']:2},{row['id']:0})['missingToFresh']==1
print('PASS selected football 1X2, valid active scope, missing/stale distinction and next two days')

# A complete exact-bound observation may restore missing selected cells.
recover=F['recover_selected_football']
verified={**q,'source':'https://example.com/fixture','observationBasis':'market_polled_at'}
probe={**row,'priceQuotes':[verified],'prices':[None,None]}
assert recover(probe,now) and probe['priceInfo']==verified and probe['prices']==[1.8,4.0]
assert not recover(probe,now)
for patch in ({'rowBinding':None},{'observationBasis':'last_price_change'},
              {'checkedAt':'2026-12-16T08:00:00+07:00'},{'draw':None}):
    candidate={**row,'priceQuotes':[{**verified,**patch}],'prices':[None,None]}
    assert not recover(candidate,now),patch
conflict={**verified,'draw':3.5}
candidate={**row,'priceQuotes':[verified,conflict],'prices':[None,None]}
assert not recover(candidate,now)
print('PASS missing-only restoration from a fresh exact-bound complete triplet; conflicting observations rejected')
