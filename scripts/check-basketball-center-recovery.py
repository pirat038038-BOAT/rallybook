"""Offline regression for the existing one-summary recovery scheduler."""
import datetime as dt
import runpy
from pathlib import Path

MODULE=runpy.run_path(str(Path(__file__).with_name('refresh-basketball-center-details.py')))
rank=MODULE['rank_jobs']
now=dt.datetime.fromisoformat('2026-12-13T08:00:00+00:00')
def job(mid,feed,repair,gaps,start=1):
    return dict(mid=mid,feed=feed,repair=repair,gaps=gaps,start=start,day='2026-12-12')
def attempt(hours,feed,kind):
    return dict(at=(now-dt.timedelta(hours=hours)).isoformat(),feed=feed,kind=kind)
new=job('new','basketball/nba',False,3)
repair=job('repair','basketball/nba',True,2)
women=job('women','basketball/womens-college-basketball',True,1)
assert rank([],{},now) is None
assert rank([new,repair],{},now)==repair
assert rank([new,repair],{'x':attempt(1,'basketball/nba','repair')},now)==new
assert rank([new,repair],{'x':attempt(1,'basketball/nba','new'),'y':attempt(2,'basketball/nba','repair')},now)==new
assert rank([new,repair],{'x':attempt(1,'basketball/nba','new'),'y':attempt(2,'basketball/nba','new')},now)==repair
assert rank([new],{},now)==new
assert rank([repair,women],{'x':attempt(1,'basketball/nba','new')},now)==women
assert rank([repair,women],{},now)==repair
assert rank([repair],{'x':attempt(1,'basketball/nba','repair')},now)==repair
# History gets two of the existing hourly opportunities, but never
# increases the number of selected jobs. All timestamps below are UTC.
historical_time=dt.datetime.fromisoformat('2026-12-14T09:00:00+00:00')
normal_time=dt.datetime.fromisoformat('2026-12-14T10:00:00+00:00')
old={**job('old','basketball/nba',False,3,start=1),'historical':True}
older={**job('older','basketball/nba',False,3,start=0),'historical':True}
fresh={**job('fresh','basketball/nba',False,3,start=2),'historical':False}
assert MODULE['historical_slot'](historical_time)
assert not MODULE['historical_slot'](normal_time)
assert rank([old,fresh],{},historical_time)==old
assert rank([old,fresh],{},normal_time)==fresh
assert rank([fresh],{},historical_time)==fresh
assert rank([old],{},normal_time)==old
assert rank([old,older],{},historical_time)==older
assert MODULE['HISTORY_DAYS']==31 and MODULE['RECENT_DAYS']==8
inventory=MODULE['queue_report']([old,fresh],old,historical_time)
assert inventory['eligibleJobs']==2 and inventory['maxSummaryAttempts']==1
assert inventory['preferredWindow']=='historical' and inventory['selected']['window']=='historical'
assert sum(g['new']+g['repair'] for g in inventory['groups'])==2
assert MODULE['queue_report']([],None,normal_time)['selected'] is None
print('PASS recovery scheduling and queue accounting: 21 assertions')
