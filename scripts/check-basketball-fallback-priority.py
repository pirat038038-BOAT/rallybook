"""Offline regression: active basketball recovery demand and verified prices."""
import datetime as dt
import runpy
from pathlib import Path
from zoneinfo import ZoneInfo

F=runpy.run_path(str(Path(__file__).with_name('refresh-sports-odds-fallback.py')))
now=dt.datetime(2026,12,15,10,tzinfo=ZoneInfo('Asia/Bangkok'))
row={'id':'espn-basketball-1','provider':'ESPN','date':'2026-12-15','start':'2026-12-15T11:00:00+07:00','status':'scheduled','aId':'1','bId':'2','discipline':'teams'}
q={'provider':'ESPN','market':'match_winner','phase':'prematch','checkedAt':'2026-12-15T09:30:00+07:00','sameBookmaker':True,'identityVerified':True,'sides':[{'bookmaker':'Example','price':1.8},{'bookmaker':'Example','price':2.1}]}
q.update(source='https://example.com/odds',rowBinding={k:row[k] for k in ('id','provider','aId','bId','start')})
gap=F['winner_gap']
assert gap(row,'basketball',now)==2
assert gap({**row,'priceQuotes':[q]},'basketball',now)==0
assert gap({**row,'priceQuotes':[{**q,'checkedAt':'2026-12-15T08:30:00+07:00'}]},'basketball',now)==1
assert gap({**row,'priceQuotes':[{**q,'phase':'live'}]},'basketball',now)==2
assert gap({**row,'priceQuotes':[{**q,'rowBinding':{'id':row['id'],'aId':'9','bId':'2','start':row['start']}}]},'basketball',now)==2
assert gap({**row,'priceQuotes':[{**q,'conflict':True}]},'basketball',now)==2
assert gap({**row,'priceQuotes':[{**q,'phase':'opening'}]},'basketball',now)==2
active=F['active_gap_map']
assert active([row,row],'basketball',now)=={}
assert active([{**row,'sourceConflicts':['identity']}],'basketball',now)=={}
assert active([{**row,'aId':'0'}],'basketball',now)=={}
assert active([{**row,'discipline':'ebasketball'}],'basketball',now)=={}
before=active([row],'basketball',now)
after=active([row],'basketball',now+dt.timedelta(hours=2))
report=F['recovery_metrics'](before,after)
assert report['missingToFresh']==0 and report['notComparableBefore']==1
print('PASS basketball active fixture demand and verified quote recovery priority')

# Independently projected verified prices survive a newer incomplete refresh.
select=F['C']['C']['basketball_select_active']
stale={**q,'checkedAt':'2026-12-15T08:30:00+07:00'}
unverified={**q,'identityVerified':False}
selected={**row,'prices':[1.8,2.1],'priceInfo':stale,'priceQuotes':[unverified]}
assert select(selected,now)['priceInfo']==stale
assert gap(selected,'basketball',now)==1
assert stale in selected['priceQuotes']
assert select({**row,'priceQuotes':[unverified]},now)['prices']==[None,None]
conflict={**q,'sides':[{'bookmaker':'Example','price':1.9},{'bookmaker':'Example','price':2.1}]}
assert select({**row,'priceQuotes':[q,conflict]},now)['prices']==[None,None]
assert select({**row,'priceQuotes':[q,conflict,stale]},now)['priceInfo']==stale
assert select({**row,'priceQuotes':[q]},now+dt.timedelta(hours=2))['prices']==[None,None]
tomorrow={**row,'id':'espn-basketball-2','date':'2026-12-16','start':'2026-12-16T11:00:00+07:00'}
days=F['basketball_daily_gap_maps']([row,tomorrow],now,['2026-12-15','2026-12-16','2026-12-17'])
assert days=={'2026-12-15':{row['id']:2},'2026-12-16':{tomorrow['id']:2},'2026-12-17':{}}
print('PASS verified selected-pair preservation, stale distinction, same-time conflicts and forward daily denominators')
