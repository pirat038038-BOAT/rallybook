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
def league_cache(rows,stamp=t):
    return {'days':{'2026-12-01':{'checkedAt':stamp.isoformat(),'matches':rows}}}
fixtures=[lr,dict(lr,sourceLeagueId=3,competition='Italian Serie A'),dict(lr,sourceLeagueId=32,competition='Copa del Rey')]
lc=league_cache(fixtures)
assert pick(lc,{},t,'2026-12-01')==1
attempts={'attempts':{'1':{'checkedAt':t.isoformat(),'status':'ok'}}}
assert pick(lc,attempts,t,'2026-12-01')==3
assert pick(league_cache(fixtures,t+dt.timedelta(days=1)),attempts,t+dt.timedelta(days=1),'2026-12-02')==3
assert pick(lc,{},t+dt.timedelta(hours=13),'2026-12-01') is None
assert pick(league_cache([dict(lr,status='completed')]),{},t,'2026-12-01') is None
assert pick(league_cache([dict(lr,competition='Copa del Rey')]),{},t,'2026-12-01') is None
assert pick(league_cache([lr,dict(lr,competition='wrong',status='completed')]),{},t,'2026-12-01') is None
assert pick(league_cache([lr,dict(lr,sourceLeagueId=24,competition='Premier League',date='2026-12-01')]),{},t,'2026-12-01')==24
assert pick(league_cache([lr]),{'attempts':{'1':{'checkedAt':(t-dt.timedelta(hours=5)).isoformat(),'status':'partial_table'}}},t,'2026-12-01') is None
assert pick(league_cache([lr]),{'attempts':{'1':{'checkedAt':(t-dt.timedelta(hours=6)).isoformat(),'status':'partial_table'}}},t,'2026-12-01')==1
assert pick(league_cache([lr]),{'attempts':{'1':{'checkedAt':(t-dt.timedelta(days=6)).isoformat(),'status':'unsupported_table_scope'}}},t,'2026-12-01') is None
assert len(M['REVIEWED_LEAGUES'])==27
assert M['TABLES'].parent==ROOT/'data'
print('PASS: exact reviewed league IDs, fresh data, today-first priority, ambiguous labels, cooldowns')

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

# A real local Git remote exercises reservation during dirty hourly refresh
# and concurrent commits; no GitHub or provider network is used.
import json
import tempfile
import subprocess
with tempfile.TemporaryDirectory() as tmp:
    root=pathlib.Path(tmp)
    remote=root/'remote.git'
    work=root/'work'
    other=root/'other'
    def git(cwd,*args):
        return subprocess.check_output(['git',*args],cwd=cwd,text=True,stderr=subprocess.STDOUT).strip()
    git(root,'init','--bare',str(remote))
    work.mkdir()
    git(work,'init','-b','main')
    git(work,'config','user.name','offline test')
    git(work,'config','user.email','test@example.invalid')
    (work/'data').mkdir()
    (work/'data'/'sportapi-ai-quota.json').write_text('{"slots":{}}')
    (work/'fixture.txt').write_text('old')
    git(work,'add','.')
    git(work,'commit','-m','initial')
    git(work,'remote','add','origin',str(remote))
    git(work,'push','origin','main')
    git(root,'clone','-b','main',str(remote),str(other))
    git(other,'config','user.name','offline test')
    git(other,'config','user.email','test@example.invalid')
    (other/'other-sport.txt').write_text('concurrent change')
    git(other,'add','.')
    git(other,'commit','-m','concurrent unrelated update')
    git(other,'push','origin','main')
    head=git(work,'rev-parse','HEAD')
    (work/'fixture.txt').write_text('uncommitted football data')
    git(work,'add','fixture.txt')
    before=git(work,'status','--porcelain')
    reserve=M['reserve_remote']
    assert reserve(work,t,lambda:t)==(4,'reserved')
    assert git(work,'rev-parse','HEAD')==head
    assert git(work,'status','--porcelain')==before
    assert (work/'fixture.txt').read_text()=='uncommitted football data'
    assert json.loads((work/'data'/'sportapi-ai-quota.json').read_text())=={'slots':{}}
    assert git(remote,'show','main:other-sport.txt')=='concurrent change'
    assert git(remote,'show','main:fixture.txt')=='old'
    assert json.loads(git(remote,'show','main:data/sportapi-ai-quota.json'))['slots']=={'2026-12-01T08':4}
    assert reserve(work,t,lambda:t)==(0,'hour_already_reserved')
    later=t+dt.timedelta(hours=1)
    assert reserve(work,later,lambda:later)==(4,'reserved')
    assert reserve(work,later,lambda:later+dt.timedelta(hours=1))==(0,'hour_changed')
    assert json.loads(git(remote,'show','main:data/sportapi-ai-quota.json'))['slots']=={'2026-12-01T08':4,'2026-12-01T09':4}
    git(other,'pull','--ff-only','origin','main')
    (other/'data'/'sportapi-ai-fixture-health.json').write_text(json.dumps({'blockedUntil':int((t+dt.timedelta(days=1)).timestamp())}))
    git(other,'add','.')
    git(other,'commit','-m','provider cooldown')
    git(other,'push','origin','main')
    next_hour=t+dt.timedelta(hours=2)
    assert reserve(work,next_hour,lambda:next_hour)==(0,'provider_cooldown')
    assert git(work,'status','--porcelain')==before
    # Final verified data commit can be rebased without a stale ledger conflict.
    git(work,'commit','-m','verified fixture data')
    git(work,'pull','--rebase','origin','main')
    assert (work/'fixture.txt').read_text()=='uncommitted football data'
    assert json.loads((work/'data'/'sportapi-ai-quota.json').read_text())['slots']=={'2026-12-01T08':4,'2026-12-01T09':4}
print('PASS: isolated remote quota reservation, dirty/staged refresh preservation, concurrent main change, duplicate hour, cooldown, and later verified rebase')

history={}
record=M['record_rank_history']
record(history,tab,t.isoformat())
record(history,{**tab,'rows':[tr2,{**tr,'rank':3}]},(t+dt.timedelta(hours=1)).isoformat())
record(history,tab,t.isoformat())
assert history['rankHistory']['1']['2026/27']['2026-12-01']['ranks']['11']==3
record(history,{**tab,'leagueId':3,'season':'2027/28'},(t+dt.timedelta(days=100)).isoformat())
assert '1' not in history['rankHistory']
assert '2027/28' in history['rankHistory']['3']
print('PASS: real daily rank observations, same-day update, older observation rejected, retention across leagues')

# Observed results are not a backfill or a canonical match database.
record_results=M['record_result_day'];prune=M['prune_results']
h={}
r={**row,'sourceStatus':'FT','start':'2026-12-01T07:00:00Z'}
stats={'received':5,'valid':4,'rejected':1}
record_results(h,'2026-12-01',[r,{**r,'id':'future','start':'2026-12-01T10:00:00Z'},{**r,'id':'live','status':'live'},{**r,'id':'bad','score':[None,0]}],stats,t)
assert h['days']['2026-12-01']['matches']==[r]
assert h['days']['2026-12-01']['rejected']==1
assert prune(h,t)['uniqueFinalMatches']==1
# Later validated corrections replace the old observation, not append it.
corrected={**r,'score':[1,1]}
record_results(h,'2026-12-01',[corrected],stats,t+dt.timedelta(minutes=5))
record_results(h,'2026-12-01',[r],stats,t)
assert h['days']['2026-12-01']['matches']==[corrected]
record_results(h,'2026-12-01',[r,r],stats,t+dt.timedelta(minutes=6))
assert h['days']['2026-12-01']['matches']==[]
record_results(h,'2026-12-01',[r],stats,t+dt.timedelta(minutes=7))
record_results(h,'2026-11-30',[{**r,'sourceDate':'2026-11-30','start':'2026-11-30T10:00:00Z'}],stats,t)
assert prune(h,t)['ambiguousIds']==1 and prune(h,t)['uniqueFinalMatches']==0
assert prune(h,t+dt.timedelta(days=90))['sourceDays']==0
assert M['RESULTS'].parent==ROOT/'data'
print('PASS: observed football final-score history, future/live/invalid exclusion, corrections, duplicates, private scope and 90-day retention')

# One spare slot can recover an older result day without increasing the budget.
gap=M['historical_gap']
assert gap('2026-12-01',{},t,{'2026-11-30','2026-12-01'})=='2026-11-29'
gaps={'days':{'2026-11-29':{'checkedAt':t.isoformat()}}}
assert gap('2026-12-01',gaps,t,{'2026-11-30','2026-12-01'})=='2026-11-28'
gaps['days']['2026-11-29']['checkedAt']='2026-11-29T15:00:00+00:00'
assert gap('2026-12-01',gaps,t,{'2026-11-30','2026-12-01'})=='2026-11-29'
assert planned('2026-12-01',{},t,{})==['2026-11-30','2026-12-01','2026-11-29']
assert planned('2026-12-01',{},t+dt.timedelta(hours=1),{})==['2026-11-30','2026-12-01','2026-12-02']
assert planned('2026-12-01',future,t,{})==['2026-11-30','2026-12-01','2026-11-29']
all_revisited={'days':{(t.date()-dt.timedelta(days=i)).isoformat():{'checkedAt':t.isoformat()} for i in range(1,90)}}
assert gap('2026-12-01',all_revisited,t,set()) is None
assert planned('2026-12-01',{},t,all_revisited)==['2026-11-30','2026-12-01','2026-12-02']
assert len(planned('2026-12-01',{},t,{}))<=3
print('PASS: recent historical source-day recovery, after-day observation checks, current-date priority and unchanged optional slot budget')

# Missing dates first, then partial days with a 24-hour cooldown.
partial={'days':{(t.date()-dt.timedelta(days=i)).isoformat():{'checkedAt':(t-dt.timedelta(days=1)).isoformat(),'rejected':0,'unresolved':0} for i in range(2,15)}}
partial['days']['2026-11-28']['rejected']=1
partial['days']['2026-11-27']['unresolved']=2
assert gap('2026-12-01',partial,t,{'2026-11-30','2026-12-01'})=='2026-11-28'
partial['days']['2026-11-28']['checkedAt']=t.isoformat()
assert gap('2026-12-01',partial,t,{'2026-11-30','2026-12-01'})=='2026-11-27'
del partial['days']['2026-11-25']
assert gap('2026-12-01',partial,t,{'2026-11-30','2026-12-01'})=='2026-11-25'
evidence={}
record_results(evidence,'2026-12-01',[r,{**r,'id':'live','status':'live'},{**r,'id':'invalid','score':[None,0]}],stats,t)
assert evidence['days']['2026-12-01']['unresolved']==2
assert prune(evidence,t)['daysWithRejectedRows']==1
assert prune(evidence,t)['daysWithUnresolvedRows']==1
print('PASS: missing-day priority, partial-history revisit cooldown and explicit unresolved evidence')

# A successful retained cache can initialize the archive without a new API call.
seed=M['seed_result_history']
cache_stamp=t+dt.timedelta(seconds=1)
check=t+dt.timedelta(minutes=10)
seed_cache={'days':{'2026-12-01':{'checkedAt':cache_stamp.isoformat(),'matches':[r]}}}
seed_receipt={'provider':'SportAPI.ai','checkedAt':t.isoformat(),'dates':{'2026-12-01':{'status':'ok','received':2,'valid':1,'rejected':1}}}
seeded={}
assert seed(seeded,seed_cache,seed_receipt,check)==1
assert seeded['days']['2026-12-01']['checkedAt']==cache_stamp.isoformat()
assert seeded['days']['2026-12-01']['origin']=='verified_fixture_cache'
assert seeded['days']['2026-12-01']['matches']==[r]
assert seed(seeded,seed_cache,seed_receipt,check)==0
assert seed({},seed_cache,{**seed_receipt,'provider':'other'},check)==0
assert seed({},seed_cache,{**seed_receipt,'dates':{}},check)==0
assert seed({},seed_cache,{**seed_receipt,'checkedAt':(t-dt.timedelta(minutes=5)).isoformat()},check)==0
assert seed({},seed_cache,{**seed_receipt,'dates':{'2026-12-01':{'status':'ok','received':3,'valid':2,'rejected':1}}},check)==0
assert seed({},seed_cache,seed_receipt,t)==0
print('PASS: result history recovery from verified cache, original timestamps, exact receipt counts, no overwrite and no new API request')

# Private observed form never presents an incomplete sample as a full sequence.
F=runpy.run_path(str(ROOT/'scripts/sportapi-ai-observed-form.py'))
def form_row(mid,day,home,away,score,league=1,state='FT'):
    return {'id':mid,'provider':'SportAPI.ai','sourceDate':day,'sourceLeagueId':league,
            'sourceTeamIds':[home,away],'a':str(home),'b':str(away),'competition':str(league),
            'start':day+'T07:00:00+00:00','score':score,'status':'completed','sourceStatus':state}
fr=[form_row('f1','2026-11-29',1,2,[2,0]),
    form_row('f2','2026-11-29',3,1,[1,1]),
    form_row('f3','2026-11-29',1,4,[0,2]),
    form_row('f4','2026-11-29',1,2,[1,0],2),
    form_row('f5','2026-11-29',1,5,[3,2],1,'AET'),
    form_row('f6','2026-11-29',1,6,[1,0],1,'PENS')]
form_history={'days':{'2026-11-29':{'checkedAt':t.isoformat(),'matches':fr}}}
form=F['build'](form_history,t)
assert form['eligibleMatches']==4
a=next(x for x in form['teams'] if x['sourceTeamId']==1 and x['sourceLeagueId']==1)
for n in (5,10,15,20,25):
    v=a['scopes']['all'][str(n)]
    assert (v['observed'],v['wins'],v['draws'],v['losses'],v['goalsFor'],v['goalsAgainst'],v['goalDifference'])==(3,1,1,1,3,3,0)
    assert not v['sampleFull'] and v['requested']==n
assert a['scopes']['home']['5']['observed']==2
assert a['scopes']['away']['5']['draws']==1
b=next(x for x in form['teams'] if x['sourceTeamId']==2 and x['sourceLeagueId']==1)
assert b['scopes']['home']['5']['observed']==0 and b['scopes']['home']['5']['wins'] is None
form_history['days']['2026-11-28']={'checkedAt':t.isoformat(),'matches':[form_row('f1','2026-11-28',1,2,[2,0])]}
assert F['build'](form_history,t)['eligibleMatches']==3
assert F['OUT'].parent==ROOT/'data'
print('PASS: observed regulation football form, 5/10/15/20/25 samples, home/away orientation, league isolation, unknowns and duplicate rejection')

# H2H has a stable A/B orientation regardless of home team on each date.
hrows=[form_row('h1','2026-11-27',1,2,[2,0]),
       form_row('h2','2026-11-28',2,1,[3,1]),
       form_row('h3','2026-11-29',2,1,[1,1]),
       form_row('h4','2026-11-29',1,2,[4,0],2),
       form_row('h5','2026-11-29',1,2,[4,0],1,'PENS')]
hhistory={'days':{date:{'checkedAt':t.isoformat(),'matches':[x for x in hrows if x['sourceDate']==date]} for date in ('2026-11-27','2026-11-28','2026-11-29')}}
h=F['build'](hhistory,t)['headToHead']
assert len(h)==2
pair=next(x for x in h if x['sourceLeagueId']==1)
assert pair['sourceTeamIds']==[1,2]
assert pair['a']=='1' and pair['b']=='2'
for n in F['WINDOWS']:
    v=pair['scopes']['all'][str(n)]
    assert (v['observed'],v['wins'],v['draws'],v['losses'],v['goalsFor'],v['goalsAgainst'])==(3,1,1,1,4,4)
    assert not v['sampleFull']
assert pair['scopes']['aHome']['5']['wins']==1
assert pair['scopes']['bHome']['5']['losses']==1
assert pair['scopes']['bHome']['5']['draws']==1
assert pair['scopes']['all']['5']['latestKickoff'].startswith('2026-11-29')
print('PASS: private football H2H, stable A/B orientation, home/away, league separation and observed sample windows')

# Checkpoint each completed fixture date before a later request can time out.
with tempfile.TemporaryDirectory() as temp:
    temp=pathlib.Path(temp)
    checkpoint=M['checkpoint_fixtures']
    glob=checkpoint.__globals__
    original={k:glob[k] for k in ('CACHE','RESULTS','REPORT')}
    try:
        for k in original:glob[k]=temp/(k+'.json')
        cache={'days':{'2026-11-30':{'checkedAt':t.isoformat(),'matches':[]}}}
        archive={'days':{}}
        current=['2026-11-30','2026-12-01']
        report={'dates':{'2026-11-30':{'status':'ok'}},
                'currentSourceDates':current,'plannedSourceDates':current+['2026-12-02']}
        checkpoint(cache,archive,report,t)
        saved=json.loads(glob['REPORT'].read_text())
        assert saved['status']=='partial' and saved['currentWindowStatus']=='partial'
        assert json.loads(glob['CACHE'].read_text())['days']==cache['days']
        report['dates']['2026-12-01']={'status':'ok'}
        report['dates']['2026-12-02']={'status':'reserved'}
        checkpoint(cache,archive,report,t)
        saved=json.loads(glob['REPORT'].read_text())
        assert saved['currentWindowStatus']=='ok' and saved['status']=='partial'
        report['dates']['2026-12-02']={'status':'invalid_or_unavailable'}
        checkpoint(cache,archive,report,t)
        assert json.loads(glob['REPORT'].read_text())['status']=='partial'
        report['dates']['2026-12-02']={'status':'ok'}
        checkpoint(cache,archive,report,t)
        assert json.loads(glob['REPORT'].read_text())['status']=='ok'
        assert json.loads(glob['CACHE'].read_text())['days']['2026-11-30']['checkedAt']==t.isoformat()
        assert json.loads(glob['RESULTS'].read_text())==archive
    finally:
        glob.update(original)
print('PASS: incremental football collection checkpoints, partial/complete evidence, original freshness and retained observations')

# Standings gaps must explain why no provider request was made.
why=M['standings_skip_reason']
ready={'requests':3,'currentWindowStatus':'ok','quota':q}
ticket={'count':4,'hour':M['hour'](t)}
assert why(ready,ticket,t) is None
assert why({**ready,'blockedUntil':int(t.timestamp())+3600},ticket,t)=='provider_cooldown'
assert why({**ready,'requests':4},ticket,t)=='reservation_exhausted'
assert why(ready,ticket,t+dt.timedelta(hours=1))=='reservation_expired'
assert why({**ready,'currentWindowStatus':'partial'},ticket,t)=='current_fixture_window_partial'
assert why({**ready,'quota':{}},ticket,t)=='quota_unverified'
# A failed optional date does not invalidate two successful current dates.
assert why({**ready,'status':'partial','optionalDatePurpose':'historical_revisit'},ticket,t) is None
print('PASS: explicit football standings skip reasons, quota safety, and optional-date failure isolation')

# Extended private horizon only uses a spare near-future slot (or one daily
# rotation). The two current source dates and historical priority stay intact.
near_dates=sorted({d for i in range(1,8) for d in M['PROBE']['source_dates_for_bangkok']((t.astimezone(M['TZ']).date()+dt.timedelta(days=i)).isoformat())}-set(M['PROBE']['source_dates_for_bangkok']('2026-12-01')))
near_cache={'days':{d:{'checkedAt':t.isoformat(),'matches':[]} for d in near_dates}}
# Use a non-history hour and a fully revisited archive.
extended=planned('2026-12-01',near_cache,t+dt.timedelta(hours=1),all_revisited)
assert extended==['2026-11-30','2026-12-01','2026-12-09']
assert planned('2026-12-01',{},t+dt.timedelta(hours=1),all_revisited)==['2026-11-30','2026-12-01','2026-12-02']
assert planned('2026-12-01',near_cache,t,{})==['2026-11-30','2026-12-01','2026-11-29']
coverage=M['future_coverage'](near_cache,t)
assert coverage['horizonDays']==14 and len(coverage['days'])==14
assert coverage['days']['2026-12-03']['window']=='complete'
assert coverage['days']['2026-12-09']['window']=='partial'
assert coverage['days']['2026-12-15']['window']=='unavailable'
print('PASS: extended private 14-day football horizon, current/near/historical priority, source-window freshness')

# Older history rotation uses only the existing historical slot. Retention
# includes today and 89 previous source dates.
older=M['historical_gap']
assert older('2026-12-01',{},t,set(),15,89)=='2026-11-16'
assert older('2026-12-01',{},t,set(),90,120) is None
midnight=t.replace(hour=0)
# At UTC midnight the Bangkok day still equals Dec 1.
assert planned('2026-12-01',{},midnight,{})==['2026-11-30','2026-12-01','2026-11-16']
assert planned('2026-12-01',{},t,{})==['2026-11-30','2026-12-01','2026-11-29']
hc=M['historical_coverage']({'days':{
    '2026-11-30':{'checkedAt':t.isoformat(),'matches':[],'rejected':1},
    '2026-11-16':{'checkedAt':t.isoformat(),'matches':[]},
    '2026-11-15':{'checkedAt':(t+dt.timedelta(days=1)).isoformat(),'matches':[]}
}},t)
assert hc['retentionSourceDays']==90
assert sum(x['expectedSourceDays'] for x in hc['groups'].values())==89
assert hc['groups']['1-14']['observedSourceDays']==1
assert hc['groups']['1-14']['partialEvidenceDays']==1
assert hc['groups']['15-30']['observedSourceDays']==1
assert hc['groups']['15-30']['afterDayObserved']==1
assert hc['groups']['15-30']['missingSourceDays']==15
print('PASS: bounded older football history rotation, near-date priority and observed source-day gap counts')

# Explicit provider season must survive fixture normalization; absent and
# contradictory season fields never authorize a historical rank join.
season_row={'id':100,'home_id':2,'away_id':3,'league_id':1,'home_team':'Alpha','away_team':'Beta','league_name':'League','kickoff_utc':'2026-12-01T10:00:00Z','status':'FT','home_score':1,'away_score':0}
def normalized_season(**fields):
    return M['PROBE']['normalize_fixtures']({'success':True,'data':[{**season_row,**fields}]},'2026-12-01')[0]
assert normalized_season(season='2026/27')['sourceSeason']=='2026/27'
assert normalized_season(season_name='2026/27')['sourceSeasonBasis']=='explicit_fixture_field'
assert 'sourceSeason' not in normalized_season()
assert 'sourceSeason' not in normalized_season(season='2026/27',season_name='2027/28')
assert 'sourceSeason' not in normalized_season(season=True)
assert 'sourceSeason' not in normalized_season(season='unknown')
print('PASS: explicit fixture season normalization (6 cases)')
