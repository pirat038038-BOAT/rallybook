"""Offline quota and calendar tests; no network requests."""
import datetime as dt
import pathlib
import runpy
ROOT=pathlib.Path(__file__).resolve().parents[1]
M=runpy.run_path(str(ROOT/'scripts/sportapi-ai-private-fixtures.py'))
plan=M['plan_slots']; UTC=dt.timezone.utc
t=dt.datetime(2026,12,1,8,tzinfo=UTC)
ledger={'slots':{}}
assert plan(ledger,t)==3
assert plan(ledger,t)==0
assert plan(ledger,t+dt.timedelta(hours=1))==3
assert plan(ledger,t+dt.timedelta(days=1))==3
# Conservative caps hold even if ledger includes allocations from future shared collectors.
assert plan({'slots':{'2026-12-01T00':119}},t)==1
assert plan({'slots':{'2026-12-01T00':120}},t)==0
assert plan({'slots':{'2026-12-02T00':3599}},t)==1
assert plan({'slots':{'2026-12-02T00':3600}},t)==0
assert plan({'slots':{'2026-11-30T00':3600}},t)==3
q={'dailyLimit':1000,'monthlyLimit':7000,'dailyRemaining':998,'monthlyRemaining':6998}
assert M['quota_ok'](q)
assert not M['quota_ok']({**q,'dailyRemaining':20})
assert not M['quota_ok']({**q,'monthlyRemaining':100})
assert not M['quota_ok']({**q,'monthlyLimit':10000})
assert not M['quota_ok']({})
assert M['PROBE']['source_dates_for_bangkok']('2026-12-01')==['2026-11-30','2026-12-01']
assert M['CACHE'].parent==ROOT/'data'
print('PASS: private SportAPI.ai UTC reservation, free-plan quota safeguards and Bangkok date mapping')

O=runpy.run_path(str(ROOT/'scripts/report-sportapi-ai-overlap.py'))
s={'id':'sportapi-ai-football-1','a':'Alpha','b':'Beta','competition':'League','start':'2026-12-01T08:00:00Z','date':'2026-12-01','sourceDate':'2026-12-01','provider':'SportAPI.ai'}
p={**s,'id':'primary-1','provider':'ESPN','start':'2026-12-01T15:00:00+07:00'}
assert O['compare']([s],[p])['exactCandidates']==1
assert O['compare']([s],[{**p,'a':'Beta','b':'Alpha'}])['noExactCandidate']==1
assert O['compare']([s],[{**p,'competition':'League Women'}])['noExactCandidate']==1
assert O['compare']([s],[{**p,'sourceConflicts':True}])['ambiguousOrInvalid']==1
assert O['compare']([s],[p,{**p,'id':'primary-2'}])['ambiguousOrInvalid']==1
assert O['compare']([s,{**s,'id':'source-2'}],[p])['ambiguousOrInvalid']==2
assert O['compare']([s],[{**p,'start':'2026-12-01T08:01:00Z'}])['noExactCandidate']==1
cache={'days':{'2026-12-01':{'checkedAt':t.isoformat(),'matches':[s]}}}
assert O['audit'](cache,[p],'2026-12-01',t)['status']=='partial_source_window'
assert O['audit'](cache,[p],'2026-12-01',t)['exactCandidates']==1
assert O['audit'](cache,[p],'2026-12-01',t+dt.timedelta(hours=3))['status']=='source_missing_or_stale'
assert O['audit'](cache,None,'2026-12-01',t)['status']=='primary_missing'
cache['days']['2026-11-30']={'checkedAt':t.isoformat(),'matches':[]}
assert O['audit'](cache,[p],'2026-12-01',t)['status']=='complete_source_window'
print('PASS: private fixture overlap, exact orientation/time/league, ambiguity, stale and partial windows')

planned=M['planned_dates']; day='2026-12-01'
assert planned(day,{},t)==['2026-11-30','2026-12-01','2026-12-02']
future={'days':{'2026-12-02':{'checkedAt':t.isoformat()}}}
assert planned(day,future,t)==['2026-11-30','2026-12-01','2026-12-03']
future={'days':{(dt.date.fromisoformat(day)+dt.timedelta(days=i)).isoformat():{'checkedAt':t.isoformat()} for i in range(1,8)}}
assert planned(day,future,t)==['2026-11-30','2026-12-01']
assert planned(day,future,t+dt.timedelta(hours=6))==['2026-11-30','2026-12-01','2026-12-02']
print('PASS: future date rotation, current-day priority, six-hour cache and unchanged daily/monthly ceilings')

P=runpy.run_path(str(ROOT/'scripts/project-sportapi-ai-board.py'))
row={'id':'sportapi-ai-football-1','provider':'SportAPI.ai','sourceDate':'2026-12-01','date':'2026-12-01','start':'2026-12-01T08:00:00Z','competition':'League','a':'A','b':'B','status':'completed','score':[2,0]}
pc={'days':{'2026-12-01':{'checkedAt':t.isoformat(),'matches':[row]},'2026-11-30':{'checkedAt':t.isoformat(),'matches':[]}}}
assert P['project'](pc,t,False)['days']=={}
pd=P['project'](pc,t,True)['days']['2026-12-01']
assert pd['window']=='complete' and len(pd['matches'])==1 and pd['matches'][0]['score']==[2,0]
assert pd['matches'][0]['time']=='15:00' and 'id' not in pd['matches'][0]
assert len(pd['sourceCheckedAt'])==2
assert P['project'](pc,t+dt.timedelta(hours=3),True)['days']['2026-12-01']['window']=='unavailable'
pc['days']['2026-12-01']['matches']=[row,row]
assert P['project'](pc,t,True)['days']['2026-12-01']['matches']==[]
print('PASS: SportAPI.ai gated minimal projection, expiry, duplicate rejection and Thai kickoff')
