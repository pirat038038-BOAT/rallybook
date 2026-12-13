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
print('PASS recovery scheduling: 9 assertions')
