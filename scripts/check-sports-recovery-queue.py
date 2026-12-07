"""Offline regression for recurring source/date recovery; no provider calls."""
import datetime as dt,pathlib,runpy
Q=runpy.run_path(str(pathlib.Path(__file__).with_name('sports-recovery-queue.py')))
now=dt.datetime(2026,12,7,11,tzinfo=Q['TZ']);today=now.date()
feeds={'football':[('soccer/all','Football')],'basketball':[('basketball/nba','NBA')],'volleyball':[],'badminton':[]}
day=lambda offset:(today+dt.timedelta(days=offset)).isoformat()
def report(provider,date,status,feed=None,**more):
 return dict(provider=provider,date=date,status=status,feed=feed,**more)
reports={'football':[report('ESPN',day(-2),'partial','soccer/all'),report('ESPN',day(-2),'ok','soccer/all'),report('Scores24',day(-1),'failed'),report('Scores24',day(-3),'ok')],
 'badminton':[report('Betapilive',day(1),'deferred'),report('Scores24',day(-2),'failed'),report('Scores24',day(-2),'ok',scope='exact_fixture_detail')]}
rows=Q['update']([],reports,today,now,feeds)
assert len(rows)==4
keys=lambda r:(r['sport'],r['provider'],r['feed'],r['date'])
by={keys(r):r for r in rows}
assert by['football','ESPN','soccer/all',day(-2)]['state']=='partial'
assert by['badminton','Scores24',None,day(-2)]['state']=='failed'
jobs=[('beta','badminton',None,None,today+dt.timedelta(days=1)),('ai','football',None,None,None),('scores24','football',None,None,today),('scores24','badminton',None,None,today-dt.timedelta(days=2)),('espn','football','soccer/all','Football',today-dt.timedelta(days=2)),('scores24','football',None,None,today-dt.timedelta(days=1))]
ordered,promoted=Q['prioritize'](jobs,rows,today,now,feeds)
assert promoted==('football','Scores24',None,day(-1))
assert ordered[:3]==jobs[:3] and sorted(map(str,ordered))==sorted(map(str,jobs))
assert ordered[3]==jobs[-1]
later=now+dt.timedelta(hours=1)
rows=Q['update'](rows,{'football':[report('Scores24',day(-1),'deferred')]},today,later,feeds,promoted)
by={keys(r):r for r in rows}
assert by[promoted]['firstObservedAt']==now.isoformat() and by[promoted]['lastPromotedAt']==later.isoformat()
assert Q['prioritize'](jobs,rows,today,later,feeds)[1]!=promoted
tomorrow=today+dt.timedelta(days=1);next_run=now+dt.timedelta(days=1)
rows=Q['update'](rows,{'football':[report('Scores24',day(-1),'ok')],'badminton':[report('Betapilive',day(1),'ok')]},tomorrow,next_run,feeds)
assert len(rows)==2 and all(r['date']==day(-2) for r in rows)
# Exact key closure, retention across midnight, future/unrelated/malformed
# observations cannot erase another provider or feed's pending issue.
assert Q['update'](rows,{'football':[report('ESPN',day(-2),'ok','basketball/nba')]},tomorrow,next_run,feeds)==rows
assert Q['update'](rows,{},today+dt.timedelta(days=10),now+dt.timedelta(days=10),feeds)==[]
assert Q['update']([],{'football':[report('untrusted',day(0),'failed'),report('ESPN',day(0),'failed','bad-feed'),report('Scores24',day(121),'failed'),{'provider':[],'status':[]}]},today,now,feeds)==[]
print('PASS: exact dated scope, rollover, closure, fair bounded promotion and malformed inputs')
