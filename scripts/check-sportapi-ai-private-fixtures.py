"""Offline quota and calendar tests; no network requests."""
import datetime as dt
import pathlib
import runpy
ROOT=pathlib.Path(__file__).resolve().parents[1]
M=runpy.run_path(str(ROOT/'scripts/sportapi-ai-private-fixtures.py'))
plan=M['plan_slots']; UTC=dt.timezone.utc
t=dt.datetime(2026,12,1,8,tzinfo=UTC)
ledger={'slots':{}}
assert plan(ledger,t)==4
assert plan(ledger,t)==0
assert plan(ledger,t+dt.timedelta(hours=1))==4
assert plan(ledger,t+dt.timedelta(days=1))==4
# Conservative caps hold even if ledger includes allocations from future shared collectors.
assert plan({'slots':{'2026-12-01T00':119}},t)==1
assert plan({'slots':{'2026-12-01T00':120}},t)==0
assert plan({'slots':{'2026-12-02T00':3599}},t)==1
assert plan({'slots':{'2026-12-02T00':3600}},t)==0
assert plan({'slots':{'2026-11-30T00':3600}},t)==4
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

pick=M['pick_standings']
lr={'sourceLeagueId':1,'competition':'Spanish La Liga','date':'2026-12-02','status':'scheduled'}
def league_cache(rows,stamp=t):return {'days':{'2026-12-01':{'checkedAt':stamp.isoformat(),'matches':rows}}}
lc=league_cache([lr,dict(lr,sourceLeagueId=3,competition='Italian Serie A'),dict(lr,sourceLeagueId=32,competition='Spanish Copa Del Rey')])
assert pick(lc,{},t,'2026-12-01')==1
attempts={'attempts':{'1':{'checkedAt':t.isoformat(),'status':'ok'}}}
assert pick(lc,attempts,t,'2026-12-01')==3
assert pick(league_cache(lc['days']['2026-12-01']['matches'],t+dt.timedelta(days=1)),attempts,t+dt.timedelta(days=1),'2026-12-02')==3
assert pick(lc,{},t+dt.timedelta(hours=13),'2026-12-01') is None
assert pick(league_cache([dict(lr,status='completed')]),{},t,'2026-12-01') is None
assert pick(league_cache([dict(lr,competition='Copa del Rey')]),{},t,'2026-12-01') is None
assert pick(league_cache([lr,dict(lr,competition='wrong')]),{},t,'2026-12-01') is None
assert pick(league_cache([lr,dict(lr,sourceLeagueId=24,competition='Premier League',date='2026-12-01')]),{},t,'2026-12-01')==24
assert len(M['REVIEWED_LEAGUES'])==27
assert M['TABLES'].parent==ROOT/'data'
print('PASS: exact reviewed IDs, freshness, current fixture priority, cooldown and shared quota')

# A current standings pair requires two verified teams in the same league.
tr={'rank':1,'played':3,'wins':2,'draws':1,'losses':0,'points':7,'goalsFor':5,'goalsAgainst':1,'goalDifference':4,'teamId':11}
tr2={**tr,'teamId':22,'rank':2,'points':-1}
pairrow={'sourceLeagueId':1,'sourceTeamIds':[11,22],'status':'scheduled'}
tab={'leagueId':1,'status':'ok','season':'2026/27','checkedAt':t.isoformat(),'received':2,'rows':[tr,tr2]}
tabs={'tables':{'1':tab}}
pair=P['standings_pair'](pairrow,tabs,t)
assert pair['a']['rank']==1 and pair['b']['points']==-1 and pair['season']=='2026/27'
assert P['standings_pair']({**pairrow,'sourceTeamIds':[22,11]},tabs,t)['a']['rank']==2
assert P['standings_pair']({**pairrow,'sourceTeamIds':[11,33]},tabs,t) is None
assert P['standings_pair']({**pairrow,'sourceLeagueId':2},tabs,t) is None
assert P['standings_pair']({**pairrow,'status':'completed'},tabs,t) is None
assert P['standings_pair'](pairrow,tabs,t+dt.timedelta(hours=25)) is None
assert P['standings_pair'](pairrow,{'tables':{'1':{**tab,'rows':[tr,tr]}}},t) is None
assert P['standings_pair'](pairrow,{'tables':{'1':{**tab,'received':3}}},t) is None
print('PASS: same-provider standings pairs, orientation, season, deductions, missing IDs and expiration')

hist={}
record=M['record_rank_history']
record(hist,tab,t.isoformat())
record(hist,{**tab,'rows':[tr2,{**tr,'rank':3}]},(t+dt.timedelta(hours=1)).isoformat())
assert len(hist['rankHistory']['1']['2026/27'])==1
assert hist['rankHistory']['1']['2026/27']['2026-12-01']['ranks']['11']==3
record(hist,tab,t.isoformat())
assert hist['rankHistory']['1']['2026/27']['2026-12-01']['ranks']['11']==3
record(hist,{**tab,'season':'2027/28'},(t+dt.timedelta(days=100)).isoformat())
assert '2026/27' not in hist['rankHistory']['1']
print('PASS: observed daily rank history, same-day update, old observation rejection, season partition and retention')

hist2={'tables':{'1':tab}}
record(hist2,tab,(t-dt.timedelta(days=1)).isoformat())
record(hist2,tab,t.isoformat())
record(hist2,tab,(t+dt.timedelta(days=1)).isoformat())
pr=P['standings_pair'](pairrow,hist2,t)
assert pr['a']['rankHistory']==[{'date':'2026-11-30','rank':1},{'date':'2026-12-01','rank':1}]
assert pr['b']['rankHistory'][0]['rank']==2
assert P['rank_series'](hist2,1,'other',11,t)==[]
print('PASS: rank series scoped to provider IDs and season, no future observations')

gap=P['standings_gap']
gr={**pairrow,'competition':'Spanish La Liga'}
assert gap(gr,{},t)=='table_not_collected'
assert gap({**gr,'competition':'Cup'},tabs,t)=='outside_reviewed_scope'
assert gap(gr,tabs,t+dt.timedelta(hours=25))=='table_stale'
assert gap({**gr,'sourceTeamIds':[11,99]},tabs,t)=='pair_unverified'
print('PASS: missing table reasons remain source-specific and do not invent rank values')
