"""Offline regression: active basketball recovery demand and verified prices."""
import datetime as dt
import runpy
from pathlib import Path
from zoneinfo import ZoneInfo

F=runpy.run_path(str(Path(__file__).with_name('refresh-sports-odds-fallback.py')))
now=dt.datetime(2026,12,15,10,tzinfo=ZoneInfo('Asia/Bangkok'))
row={'id':'espn-basketball-1','provider':'ESPN','date':'2026-12-15','start':'2026-12-15T11:00:00+07:00','status':'scheduled','aId':'1','bId':'2','discipline':'teams'}
q={'provider':'ESPN','market':'match_winner','phase':'prematch','checkedAt':'2026-12-15T09:30:00+07:00','sameBookmaker':True,'identityVerified':True,'sides':[{'bookmaker':'Example','price':1.8},{'bookmaker':'Example','price':2.1}]}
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
