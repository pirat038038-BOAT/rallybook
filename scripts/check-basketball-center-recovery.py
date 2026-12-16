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
# History gets six of the existing hourly opportunities, but never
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
# Window-local fairness: recent activity must not hide historical starvation.
men_feed='basketball/mens-college-basketball'
women_feed='basketball/womens-college-basketball'
nba_feed='basketball/nba'
historical_jobs=[{**job(feed,feed,False,3),'historical':True} for feed in (nba_feed,men_feed,women_feed)]
def checkpoint(clock,hours,feed,window=None):
    value=dict(at=(clock-dt.timedelta(hours=hours)).isoformat(),feed=feed,kind='new')
    if window is not None:value['window']=window
    return value
state={'a':checkpoint(historical_time,24,nba_feed,'historical'),
       'b':checkpoint(historical_time,12,men_feed,'historical'),
       'c':checkpoint(historical_time,1,nba_feed,'recent'),
       'd':checkpoint(historical_time,6,women_feed,'historical')}
assert rank(historical_jobs,state,historical_time)['feed']==nba_feed
assert rank(historical_jobs,state,normal_time)['feed']==nba_feed  # fallback window
state['e']=checkpoint(historical_time,0,nba_feed,'historical')
assert rank(historical_jobs,state,historical_time)['feed']==men_feed
state['f']=checkpoint(historical_time,0,men_feed,'historical')
assert rank(historical_jobs,state,historical_time)['feed']==women_feed
# Existing checkpoints without a window remain usable.
legacy={'a':checkpoint(historical_time,1,nba_feed),
        'b':checkpoint(historical_time,2,men_feed),
        'c':checkpoint(historical_time,3,women_feed)}
assert rank(historical_jobs,legacy,historical_time)['feed']==women_feed
# Recent jobs use their own clock; historical attempts do not suppress them.
recent_jobs=[{**j,'historical':False} for j in historical_jobs]
assert rank(recent_jobs,state,normal_time)['feed']!=nba_feed
assert rank(recent_jobs,state,historical_time)['feed']!=nba_feed
# Exhaust all Bangkok hours, including midnight across UTC day boundaries.
bangkok=MODULE['TZ']
day=dt.datetime(2026,12,14,tzinfo=bangkok)
slots=[h for h in range(24) if MODULE['historical_slot']((day+dt.timedelta(hours=h)).astimezone(dt.timezone.utc))]
assert slots==[0,4,8,12,16,20]
for h in range(24):
    clock=(day+dt.timedelta(hours=h)).astimezone(dt.timezone.utc)
    assert rank([old,fresh],{},clock)==(old if h in slots else fresh)
    assert rank([old],{},clock)==old
    assert rank([fresh],{},clock)==fresh
    report=MODULE['queue_report']([old,fresh],rank([old,fresh],{},clock),clock)
    assert report['historicalSlotsPerDay']==6 and report['recentSlotsPerDay']==18
    assert report['maxSummaryAttempts']==1
assert MODULE['MAX_SUMMARY_ATTEMPTS']==1
print('PASS recovery scheduling, queue accounting and window-local feed fairness')

# Historical repairs cannot consume the recent repair reservation.
recent_new={**fresh,'mid':'recent-new','historical':False}
recent_repair={**fresh,'mid':'recent-repair','repair':True,'historical':False}
old_repair={**old,'mid':'old-repair','repair':True}
state={'old-repair':{**checkpoint(normal_time,1,nba_feed,'historical'),'kind':'repair'}}
assert rank([recent_new,recent_repair],state,normal_time)==recent_repair
state['recent-repair']={**checkpoint(normal_time,0,nba_feed,'recent'),'kind':'repair'}
assert rank([recent_new,recent_repair],state,normal_time)==recent_new
state['recent-new-1']=checkpoint(normal_time,0,nba_feed,'recent')
state['recent-new-2']=checkpoint(normal_time,0,nba_feed,'recent')
# Distinct timestamps reflect the actual order of hourly attempts.
state['recent-repair']['at']=(normal_time-dt.timedelta(hours=3)).isoformat()
state['recent-new-1']['at']=(normal_time-dt.timedelta(hours=2)).isoformat()
state['recent-new-2']['at']=(normal_time-dt.timedelta(hours=1)).isoformat()
assert rank([recent_new,recent_repair],state,normal_time)==recent_repair
# When the scheduled window is empty, the borrowed window uses its own cadence.
assert rank([old,old_repair],state,normal_time)==old
assert rank([recent_new,recent_repair],state,historical_time+dt.timedelta(days=1))==recent_repair
assert rank([recent_new],state,normal_time)==recent_new
assert rank([recent_repair],state,normal_time)==recent_repair
for clock, candidate, expected in ((normal_time,old,True),(historical_time,fresh,True),
                                    (normal_time,fresh,False),(historical_time,old,False)):
    report=MODULE['queue_report']([candidate],candidate,clock)
    assert report['windowFallback'] is expected
    assert report['selectedWindow']==report['selected']['window']
empty=MODULE['queue_report']([],None,normal_time)
assert empty['selectedWindow'] is None and empty['windowFallback'] is False
print('PASS independent recent/historical repair cadence and explicit window fallback')
