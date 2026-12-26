"""Offline verification for ESPN football scoreboard metadata."""
import pathlib,runpy
ROOT=pathlib.Path(__file__).resolve().parents[1]
M=runpy.run_path(str(ROOT/'scripts/refresh-sports-daily.py'))
def event(state):
    return {'id':'42','date':'2026-11-29T12:00:00Z','competitions':[{'status':{'type':{'state':state,'completed':state=='post'}},'competitors':[{'id':'12','homeAway':'away','team':{'displayName':'Away'},'score':'0'},{'id':'11','homeAway':'home','team':{'displayName':'Home'},'score':'1','winner':True}],'venue':{'fullName':'Field','capacity':'20000','address':{'city':'Town','country':'Country'}},'attendance':0,'neutralSite':False,'officials':[{'fullName':'Referee','position':{'displayName':'Main'}},{'fullName':'Referee','position':{'displayName':'Main'}},{}]}]}
row=M['normalize'](event('post'),'football','League','2026-11-29T14:00:00Z')
m=row['matchMetadata']
assert m['eventId']=='42' and m['teamIds']==['11','12'] and m['homeAwayVerified']
assert m['venue']['capacity']==20000 and m['attendance']==0 and m['neutralSite'] is False
assert m['officials']==[{'name':'Referee','role':'Main'}]
assert M['normalize'](event('pre'),'football','League','stamp')['matchMetadata']['attendance'] is None
bad=event('post');bad['competitions'][0]['venue']={'capacity':-1};bad['competitions'][0]['attendance']=True
m=M['normalize'](bad,'football','League','stamp')['matchMetadata']
assert m['venue']['capacity'] is None and m['attendance'] is None
assert 'matchMetadata' not in M['normalize'](event('post'),'basketball','League','stamp')
details=event('post')
details['competitions'][0]['details']=[
 {'id':'1','type':{'text':'Goal'},'clock':{'displayValue':"45'+2"},'team':{'id':'11'},'scoringPlay':True,'athletesInvolved':[{'id':'7','displayName':'Player'},{'id':'7','displayName':'Player'}]},
 {'id':'1','type':{'text':'Goal'},'clock':{'displayValue':"45'+2"},'team':{'id':'11'}},
 {'type':{'text':'Yellow Card'},'clock':{'displayValue':"50'"},'team':{'id':'12'},'yellowCard':True},
 {'type':{'text':'Goal'},'clock':{'displayValue':"60'"},'team':{'id':'99'}},
 {'type':{'text':'Goal'},'team':{'id':'11'}}
]
events=M['normalize'](details,'football','League','stamp')['matchMetadata']['events']
assert len(events)==2 and events[0]['clock']=="45'+2" and events[0]['scoringPlay'] is True
assert events[0]['athletes']==[{'id':'7','name':'Player'}] and events[1]['yellowCard'] is True
assert M['normalize'](event('post'),'football','League','stamp')['matchMetadata']['events'] is None
def athlete(i,starter):
    return {'athlete':{'id':str(i),'displayName':f'Player {i}'},'starter':starter,'position':{'abbreviation':'DF'},'jersey':i}
lineup=event('post')
lineup['rosters']=[{'team':{'id':'11'},'formation':'4-3-3','roster':[athlete(i,True) for i in range(1,12)]+[athlete(12,False),athlete(13,None)]},
 {'team':{'id':'12'},'formation':'4-4-4','roster':[athlete(21,True)]},
 {'team':{'id':'99'},'roster':[athlete(100,True)]}]
ls=M['normalize'](lineup,'football','League','stamp')['matchMetadata']['lineups']
assert len(ls)==2 and ls[0]['elevenConfirmed'] and ls[0]['formation']=='4-3-3'
assert ls[0]['players'][-1]['starter'] is None and not ls[1]['elevenConfirmed'] and ls[1]['formation'] is None
assert M['normalize'](event('post'),'football','League','stamp')['matchMetadata']['lineups'] is None
lineup['rosters'][1]['roster'].append(athlete(21,False))
assert len(M['normalize'](lineup,'football','League','stamp')['matchMetadata']['lineups'])==1
lineup['rosters'][1]['roster']=[athlete(1,True)]
assert M['normalize'](lineup,'football','League','stamp')['matchMetadata']['lineups']==[]
# Per-match metrics: absent is not zero; duplicate conflicting values are omitted.
stats_entry={'played':True,'stats':[{'name':'minutesPlayed','value':'90'},{'name':'goals','value':0},{'name':'assists','value':1},{'name':'assists','value':2},{'name':'yellowCards','value':True},{'name':'redCards','value':-1},{'name':'seasonGoals','value':100}]}
assert M['football_player_match_stats'](stats_entry)=={'minutesPlayed':90,'goals':0,'played':True}
assert M['football_player_match_stats']({'played':False,'stats':[{'name':'minutesPlayed','value':30}]})=={}
assert M['football_player_match_stats']({'stats':[{'name':'goals','value':0},{'name':'goals','value':0}]})=={'goals':0}
assert M['football_player_match_stats']({'statistics':{'goals':5}})=={}
explicit=event('post')
explicit['rosters']=[{'team':{'id':'11'},'roster':[{**athlete(1,True),**stats_entry}]}]
assert M['normalize'](explicit,'football','League','stamp')['matchMetadata']['lineups'][0]['players'][0]['matchStats']=={'minutesPlayed':90,'goals':0,'played':True}
print('PASS: football metadata, events, lineup identity, formation and explicit per-match statistics')

# Regulation halves: require two explicit IDs, final state and score reconciliation.
half=event('post')
c=half['competitions'][0]
c['status']['type']['name']='STATUS_FULL_TIME'
c['competitors'][0]['linescores']=[{'period':2,'value':0},{'period':1,'value':0}]
c['competitors'][1]['linescores']=[{'period':2,'value':1},{'period':1,'value':0}]
def halves(e):return M['normalize'](e,'football','League','stamp')['matchMetadata']['regulationHalves']
assert halves(half)=={'basis':'ESPN explicit period IDs, regulation final','periods':[1,2],'scores':[[0,1],[0,0]]}
import copy
for patch in ([{'value':0},{'value':1}],[{'period':1,'value':0},{'period':1,'value':1}],[{'period':1,'value':0},{'period':2,'value':2}],[{'period':1,'value':False},{'period':2,'value':1}],[{'period':1,'value':0},{'period':2,'value':1},{'period':3,'value':0}]):
    bad=copy.deepcopy(half);bad['competitions'][0]['competitors'][1]['linescores']=patch
    assert halves(bad) is None
bad=copy.deepcopy(half);bad['competitions'][0]['status']['type']['name']='STATUS_FINAL_PEN'
assert halves(bad) is None
assert halves(event('post')) is None
print('PASS: explicit regulation half scores and rejection of ambiguous periods')

# Dated table snapshots: only pre-kickoff, matching season, exact IDs and scope.
R=runpy.run_path(str(ROOT/'scripts/football-rank-history.py'))
rank_state={}
rank_key='ESPN|soccer/eng.1|2026'
rank_table={'sport':'football','provider':'ESPN','source':'ESPN source','checkedAt':'2026-11-29T09:00:00Z','rows':[{'teamId':'11','scope':'League','season':'2026','seasonYear':2026,'rank':2},{'teamId':'12','scope':'League','season':'2026','seasonYear':2026,'rank':5}]}
rank_row={'id':'espn-football-42','provider':'ESPN','aId':'11','bId':'12','start':'2026-11-29T12:00:00Z','tableKeys':[rank_key]}
R['capture'](rank_state,rank_key,rank_table)
R['capture'](rank_state,rank_key,{**rank_table,'checkedAt':'2026-11-29T13:00:00Z','rows':[{**x,'rank':9} for x in rank_table['rows']]})
idx=R['index'](rank_state)
assert R['match_ranks'](idx,rank_row)['ranks']==[2,5]
assert R['match_ranks'](idx,{**rank_row,'start':'2026-11-29T09:00:00Z'}) is None
assert R['match_ranks'](idx,{**rank_row,'start':'2026-12-08T12:00:00Z'}) is None
assert R['match_ranks'](idx,{**rank_row,'sourceConflicts':True}) is None
assert R['match_ranks'](idx,{**rank_row,'tableKeys':[rank_key,'ESPN|soccer/eng.2|2026']}) is None
assert R['match_ranks'](idx,{**rank_row,'aId':'99'}) is None
amb={}
R['capture'](amb,rank_key,{**rank_table,'rows':rank_table['rows']+[rank_table['rows'][0]]})
assert R['match_ranks'](R['index'](amb),rank_row) is None
print('PASS: dated football rank capture, scope and no look-ahead')

assert R['match_ranks'](idx,{**rank_row,'id':'fake'}) is None
ties={}
R['capture'](ties,rank_key,{**rank_table,'rows':[{**x,'rank':2} for x in rank_table['rows']]})
assert R['match_ranks'](R['index'](ties),rank_row) is None

# Football field recovery: same competition, complete kickoff, unambiguous
# pair, independent source provenance; never replace existing values or scores.
FR=runpy.run_path(str(ROOT/'scripts/football-daily-field-recovery.py'))
fr_base={'id':'espn-football-100','provider':'ESPN','source':'https://www.espn.com/','checkedAt':'2026-11-30T08:00:00Z','date':'2026-11-30','start':'2026-11-30T12:00:00Z','competition':'Premier League','a':'Team A','b':'Team B','aId':'11','bId':'12','kickoffConfirmed':True,'time':None,'country':'','status':'scheduled','score':[None,None]}
fr_source={**fr_base,'id':'scores24-football-200','provider':'Scores24','source':'https://scores24.live/','a':'Team A','b':'Team B','aId':'21','bId':'22','time':'19:00','country':'England','countryBasis':'league','gender':'men','discipline':'teams','round':'Round 10'}
def fr_test(*rows):
    values=copy.deepcopy(list(rows))
    counts=FR['recover'](values)
    return values,counts
values,counts=fr_test(fr_base,fr_source)
assert counts=={'time':1,'country':1,'gender':1,'discipline':1,'round':1}
assert values[0]['time']=='19:00' and values[0]['country']=='England' and values[0]['score']==[None,None]
assert values[0]['fieldEvidence']['country']['sourceMatchId']=='scores24-football-200'
assert fr_base['country']==''
for changed in ({'competition':'Different league'},{'start':'2026-11-30T12:01:00Z'},{'sourceConflicts':True},{'a':'Other team'}):
    assert fr_test(fr_base,{**fr_source,**changed})[1]=={}
assert fr_test({**fr_base,'gender':'women'},fr_source)[1]=={}
assert fr_test(fr_base,{**fr_source,'a':'Team B','b':'Team A'})[1]=={}
assert fr_test({**fr_base,'kickoffConfirmed':False},fr_source)[1]=={}
assert fr_test({**fr_base,'kickoffConfirmed':None},fr_source)[1]=={}
assert fr_test(fr_base,fr_source,{**fr_source,'id':'scores24-football-201'})[1]=={}
assert 'country' not in fr_test(fr_base,fr_source,{**fr_source,'id':'ai-football-300','provider':'AiScore','country':'Scotland'})[1]
assert 'time' not in fr_test(fr_base,{**fr_source,'time':'18:00'})[1]
assert 'country' not in fr_test(fr_base,{**fr_source,'countryBasis':'unknown'})[1]
assert 'country' not in fr_test(fr_base,{**fr_source,'fieldEvidence':{'country':{'provider':'AiScore'}}})[1]
row=copy.deepcopy(fr_base)
FR['fill_prior'](row,values[0])
assert row['time']=='19:00' and row['fieldEvidence']['country']['provider']=='Scores24'
assert FR['recover']([row,copy.deepcopy(fr_source)])=={}
print('PASS: exact football missing-field recovery, conflicting sources, time validation, and preserved provenance')

def fixture_defaults(r):
    return {'aId':'11','bId':'12','winner':None,'periodScores':[[],[]],'prices':[None,None],'sourceContexts':[],'priceQuotes':[],**r}
merged=M['deduplicate']([fixture_defaults(fr_base),fixture_defaults(fr_source)])
assert len(merged)==1 and merged[0]['time']=='19:00'
assert merged[0]['fieldEvidence']['time']['provider']=='Scores24'
other=fixture_defaults({**fr_source,'competition':'Different league','id':'ai-football-900','provider':'AiScore','source':'https://www.aiscore.com/'})
merged=M['deduplicate']([fixture_defaults(fr_base),fixture_defaults(fr_source),other])
assert len(merged)==2
assert {r['competition'] for r in merged}=={'Premier League','Different league'}

bad_prior=copy.deepcopy(values[0]);bad_prior['fieldEvidence']['country']={'provider':'Scores24','checkedAt':'invalid'}
row=copy.deepcopy(fr_base);FR['fill_prior'](row,bad_prior)
assert not row['country']
bad_prior['time']='18:00'
FR['clean_evidence'](bad_prior)
assert 'time' not in bad_prior['fieldEvidence'] and 'country' not in bad_prior['fieldEvidence']

# Reuse exactly one ESPN future board request, without altering other jobs.
import datetime as dt
from concurrent.futures import Future


def test_early_football():
    class Pool:
        def __init__(self):
            self.submitted = []
        def submit(self, fetch, job):
            self.submitted.append(job)
            future = Future()
            future.set_result(fetch(job))
            return future
        def map(self, fetch, jobs):
            self.later = list(jobs)
            return map(fetch, self.later)

    today = dt.date(2027, 1, 1)
    current = [('beta', sport, None, None, today) for sport in M['FEEDS']]
    # A prioritized existing badminton fallback keeps its early slot.
    early = [('ai', sport, None, None, None) for sport in ('football','basketball','volleyball')]
    early.append(('scores24','badminton',None,None,today))
    tomorrow = ('beta','badminton',None,None,today+dt.timedelta(days=1))
    def espn(offset):
        return ('espn','football','soccer/all','Football',today+dt.timedelta(days=offset))
    scores = ('scores24','football',None,None,today)
    rest = [('ai','badminton',None,None,None), scores, espn(0), tomorrow, espn(1), espn(-1), espn(-2)]
    jobs = current + early + rest
    for hour in (None, 0, 1, 2, 3):
        pool = Pool()
        results = list(M['current_beta_wave'](jobs, today, lambda j:j, pool, rotation=hour))
        if hour is None:
            assert pool.submitted == current + early and pool.later == rest and results == jobs
            continue
        beta = current[hour:] + current[:hour]
        if hour % 2 == 0:
            beta = [current[-1], tomorrow] + [j for j in beta if j != current[-1]]
        assert pool.submitted == early + [scores, espn(0), espn(-1)] + beta
        assert results == beta + early + [j for j in rest if j not in beta]
        assert sorted(map(str,pool.submitted + pool.later)) == sorted(map(str,jobs))


test_early_football()
print('PASS existing football requests start early, retaining Beta rotation, merge order and request count')

day=dt.date(2026,12,2);stamp=dt.datetime(2026,12,2,13,30,tzinfo=dt.timezone.utc)
jobs=[('espn','football','soccer/all','Football',day+dt.timedelta(days=i)) for i in range(3)]
jobs += [('scores24','football',None,None,day+dt.timedelta(days=2)),('espn','basketball','basketball/nba','NBA',day+dt.timedelta(days=2))]
old={};visited=set()
for i in range(6):
 planned,selected=M['football_upcoming_jobs'](jobs,day,2,stamp,old)
 assert len(planned)==len(jobs) and planned[:2]==jobs[:2] and planned[3:]==jobs[3:]
 assert planned[2][-1]==selected and selected not in visited
 visited.add(selected)
 old=M['football_upcoming_observations'](old,[{'provider':'ESPN','feed':'soccer/all','date':selected.isoformat(),'status':'failed'}],day,stamp.isoformat())
assert visited=={day+dt.timedelta(days=n) for n in range(2,8)}
assert M['football_upcoming_jobs'](jobs,day,7,stamp,old)==(jobs,None)
assert M['football_upcoming_jobs'](jobs[:2],day,2,stamp,old)==(jobs[:2],None)
selected=day+dt.timedelta(days=4)
ok={'provider':'ESPN','feed':'soccer/all','date':selected.isoformat(),'status':'ok','accepted':3}
old=M['football_upcoming_observations'](old,[ok],day,stamp.isoformat())
later=stamp+dt.timedelta(hours=1)
old=M['football_upcoming_observations'](old,[{**ok,'status':'failed'}],day,later.isoformat())
assert old[selected.isoformat()]['lastAccepted']==3 and old[selected.isoformat()]['lastUsableAt']==stamp.isoformat()
assert old[selected.isoformat()]['attemptedAt']==later.isoformat()
# A long-range attempt (including failure) uses the same slot and cooldown.
plan,far=M['football_upcoming_jobs'](jobs,day,2,later,old)
assert far==day+dt.timedelta(days=14) and len(plan)==len(jobs) and plan[:2]+plan[3:]==jobs[:2]+jobs[3:]
old=M['football_upcoming_observations'](old,[{**ok,'date':far.isoformat(),'status':'failed'}],day,later.isoformat())
assert M['football_upcoming_jobs'](jobs,day,2,later+dt.timedelta(hours=3),old)[1] in visited
assert M['football_upcoming_jobs'](jobs,day,2,later+dt.timedelta(hours=4),old)[1]==day+dt.timedelta(days=30)
# A future row needs valid exact identity and Bangkok kickoff date.
base_days=[day+dt.timedelta(days=i) for i in range(-2,3)]
row={'id':'espn-football-42','provider':'ESPN','date':'2026-12-06','start':'2026-12-05T18:00:00Z','a':'Home','b':'Away','aId':'1','bId':'2','status':'scheduled'}
normal={**row,'id':'espn-football-43','date':'2026-12-02','start':'2026-12-02T12:00:00Z'}
valid,extra=M['football_future_rows']([normal,row],base_days,day,{})
assert valid==[normal,row] and extra=={selected}
for state in ('postponed','cancelled'):
 changed=dict(row,status=state,score=[None,None])
 known={row['id']:{row['date']}}
 assert M['football_future_rows']([changed],base_days,day,known)==([changed],{selected})
 assert M['football_future_rows']([changed],base_days,day,{})==([],set())
 assert M['football_future_rows']([dict(changed,score=[0,0])],base_days,day,known)==([],set())
completed=dict(row,status='completed',score=['0','0'],winner='draw')
assert M['football_final_proofs']([completed])[row['id']]['score']==['0','0']
assert not M['football_final_proofs']([row,completed])
assert not M['football_final_proofs']([dict(completed,sourceConflicts=['ambiguous'])])
for offset in (14,30):
 far=day+dt.timedelta(days=offset)
 check={**row,'date':far.isoformat(),'start':far.isoformat()+'T12:00:00Z'}
 assert M['football_future_rows']([check],base_days,day,{})==([check],{far})
for invalid in ({**row,'aId':False},{**row,'bId':'-1'},{**row,'aId':'0'},{**row,'a':' TBD '},{**row,'provider':'Scores24'},{**row,'start':'2026-12-05T12:00:00Z'},{**row,'start':'2026-12-06T12:00:00'},{**row,'aId':'2'},{**row,'status':'unconfirmed'},{**row,'date':'2027-03-03','start':'2027-03-03T12:00:00Z'}):
 assert M['football_future_rows']([normal,invalid],base_days,day,{})==([normal],set())
assert M['football_future_rows']([row],base_days,day,{'espn-football-42':{'2026-12-05'}})==([],set())
assert M['football_future_rows']([row,{**row,'date':'2026-12-07','start':'2026-12-07T12:00:00Z'}],base_days,day,{})==([],set())
assert M['football_future_rows']([],base_days,day,{})==([],set())
print('PASS football upcoming ESPN rotation, fixed request count, date evidence, retained attempts and duplicate-day quarantine')

# A deep slot needs a recently checked near week plus evidence at D+14 and D+30.
deep_old={}
def note(obs,observed_day,scan_day,ts,status='ok'):
 return M['football_upcoming_observations'](obs,[{'provider':'ESPN','feed':'soccer/all','date':observed_day.isoformat(),'status':status,'accepted':2}],scan_day,ts.isoformat())


def test_football_week_rollover():
    today = dt.date(2026,12,26)
    midnight = dt.datetime(2026,12,25,17,tzinfo=dt.timezone.utc)
    week = [today+dt.timedelta(days=n) for n in range(2,8)]
    queue = [('espn','football','soccer/all','Football',today+dt.timedelta(days=i)) for i in range(3)]
    seen = {}
    for date in week:
        seen = note(seen,date,today-dt.timedelta(days=1),midnight-dt.timedelta(seconds=1))
    # Yesterday's D+8 observation is one second old, but the new D+7
    # has never been tried inside the Bangkok week. Do not skip it.
    def select(observations):
        return M['football_upcoming_jobs'](queue,today,2,midnight,observations)[1]
    assert select(seen) == week[-1]
    attempted = note(seen,week[-1],today,midnight,'failed')
    assert select(attempted) == today+dt.timedelta(days=14)
    for offset in (14,30):
        seen = note(seen,today+dt.timedelta(days=offset),today,midnight)
    assert select(seen) == week[-1]
    assert select(note(seen,week[-1],today,midnight)) == today+dt.timedelta(days=60)

    # Exercise two actual daily rollovers with the single hourly slot.
    seen, sampled = {}, set()
    for hour in range(48):
        now = dt.datetime(2026,12,31,tzinfo=M['TZ']) + dt.timedelta(hours=hour)
        anchor = now.date()
        jobs = [(*j[:4],anchor+dt.timedelta(days=i)) for i,j in enumerate(queue)]
        planned, selected = M['football_upcoming_jobs'](jobs,anchor,2,now,seen)
        assert len(planned) == 3 and planned[:2] == jobs[:2]
        seen = note(seen,selected,anchor,now)
        sampled.add((selected-anchor).days)
    assert {2,3,4,5,6,7,14,30,60,90} <= sampled


test_football_week_rollover()
print('PASS Bangkok week rollover takes priority without freezing distant milestones on failure')

for n in [2,3,4,5,6,7,14,30]:
 deep_old=note(deep_old,day+dt.timedelta(days=n),day,stamp)
plan,first=M['football_upcoming_jobs'](jobs,day,2,stamp,deep_old)
assert first==day+dt.timedelta(days=60) and plan[:2]+plan[3:]==jobs[:2]+jobs[3:] and len(plan)==len(jobs)
deep_old=note(deep_old,first,day,stamp,'failed')
assert M['football_upcoming_jobs'](jobs,day,2,stamp+dt.timedelta(hours=1),deep_old)[1] in visited
tomorrow=day+dt.timedelta(days=1);nextstamp=stamp+dt.timedelta(days=1)
for n in [2,3,4,5,6,7,14,30]:
 deep_old=note(deep_old,tomorrow+dt.timedelta(days=n),tomorrow,nextstamp)
nextjobs=[(*j[:4],j[4]+dt.timedelta(days=1)) for j in jobs]
assert M['football_upcoming_jobs'](nextjobs,tomorrow,2,nextstamp,deep_old)[1]==tomorrow+dt.timedelta(days=90)
for offset in (60,90,91):
 target=day+dt.timedelta(days=offset);r={**row,'date':target.isoformat(),'start':target.isoformat()+'T12:00:00Z'}
 assert M['football_future_rows']([r],base_days,day,{})==(([r],{target}) if offset<=90 else ([],set()))
print('PASS D+60/D+90 rotating single-slot budget, rolling cooldown, year transition and D+91 exclusion')

tentative=event('pre')
tentative['competitions'][0]['timeValid']=False
tentative_row=M['normalize'](tentative,'football','League','stamp')
assert tentative_row['time'] is None and tentative_row['kickoffConfirmed'] is False
assert M['FOOTBALL_FILL']['key'](tentative_row) is None

# Standings require both teams in the same dated competition table.
lookup=M['FOOTBALL_FILL']['domestic_standings']
scoped={'id':'betapilive-football-x','provider':'Betapilive','countryBasis':'league','country':'Germany','competition':'Germany. Bundesliga','a':'Augsburg','b':'1. Koln','aId':'aa','bId':'bb','date':'2026-12-05','start':'2026-12-05T12:00Z'}
key='ESPN|soccer/ger.1|2026'
url='https://site.api.espn.com/apis/v2/sports/soccer/ger.1/standings?season=2026&groups=50'
stamp='2026-12-05T01:00Z'
entries=[dict(name=n,teamId=i,rank=k,checkedAt=stamp,source=url,seasonYear=2026,scope='League',season='2026-27') for n,i,k in [('Augsburg','1',4),('FC Cologne','2',8)]]
table=dict(sport='football',provider='ESPN',source=url,checkedAt=stamp,rows=entries)
pair,ctx=lookup(scoped,{key:table})
assert [x['rank'] for x in pair]==[4,8] and ctx['teamIds']==['1','2']
for change in ({'country':'Austria'},{'gender':'women'},{'competition':'Germany. Bundesliga Women'},{'sourceConflicts':True},{'start':'2026-12-05T00:00Z'}):
 assert lookup({**scoped,**change},{key:table}) is None
assert lookup(scoped,{key:{**table,'rows':entries+[dict(entries[0],teamId='3')]}}) is None
T=runpy.run_path(str(ROOT/'scripts/team-match-form.py'))
prior={'teams':{'1':[[2,'League']],'2':[[4,'League']]},'end':'2026-07-01','checkedAt':'2026-11-01','source':url.replace('2026','2025'),'season':'2025-26'}
formrow={**scoped,'footballStandingContext':ctx}
assert [r['rank'] for r in T['previous_ranks'](formrow,{key:prior})]==[2,4]
other='ESPN|soccer/ger.2|2026';division={**prior,'source':prior['source'].replace('ger.1','ger.2')}
assert T['previous_ranks'](formrow,{other:division})[0]['source']==division['source']
assert T['previous_ranks'](formrow,{other:{**division,'checkedAt':'2026-06-01'}})==[None,None]
sc='Scores24|football|germany-bundesliga';parallel={**formrow,'sourceContexts':[{'tableKey':sc,'teamIds':['1','2']}]}
assert T['previous_ranks'](parallel,{key:prior,sc:{**prior,'source':'https://scores24.live/','season':'Bundesliga 2025-2026'}})[0]['rank']==2
assert T['previous_ranks'](parallel,{key:prior,sc:{**prior,'teams':{'1':[[3,'League']]}}})[0] is None
print('PASS scoped domestic standings, verified previous divisions, duplicate identities, football season consensus and source conflicts')

# Use only the approved SportAPI.ai projection and a unique kickoff in Bangkok.
import datetime as datetime
P=runpy.run_path(str(ROOT/'scripts/football-published-standings.py'))
day='2026-12-05'
fixture={'id':'espn-football-201','provider':'ESPN','country':'Russia','competition':'Russian Premier','a':'Team A','b':'Team B','aId':'1','bId':'2','start':'2026-12-05T10:00Z','time':'17:00','standings':[None,None]}
ts='2026-12-05T08:00:00+00:00';clock=datetime.datetime.fromisoformat(ts)
a={'rank':2,'played':3,'wins':2,'draws':1,'losses':0,'points':7};b={**a,'rank':5}
source={'time':'17:00','competition':'Russian Premier League','checkedAt':ts,'a':'Team B','b':'Team A','standings':{'season':'2026/27','a':b,'b':a,'checkedAt':ts}}
def published(matches,enabled=True):
 return {'provider':'SportAPI.ai','enabled':enabled,'checkedAt':ts,'days':{day:{'window':'complete','sourceCheckedAt':{day:ts},'matches':matches}}}
observed=P['project']([fixture],day,published([source]),{},clock)
assert [s['rank'] for s in observed[fixture['id']]['standings']]==[2,5]
assert P['project']([fixture],day,published([]),observed,clock)==observed
assert not P['project']([fixture],day,published([],False),observed,clock)
for row in ({**fixture,'country':'Chile'},{**fixture,'time':'16:59'},{**fixture,'gender':'women'},{**fixture,'sourceConflicts':True},{**fixture,'standings':[{'rank':8},None]}):
 assert not P['project']([row],day,published([source]),{},clock)
for entries in ([source,source],[{**source,'standings':{**source['standings'],'checkedAt':'2026-12-06T08:00:00Z'}}],[{**source,'standings':{**source['standings'],'b':{**a,'played':1}}}]):
 assert not P['project']([fixture],day,published(entries),{},clock)
assert not P['project']([fixture,dict(fixture,id='duplicate')],day,published([source]),{},clock)
print('PASS registered football API standings: approved display, Bangkok date and both teams, reversal, WDL, historical retention, conflicts and ambiguity')


# Prioritize unresolved retained source dates only within existing equal-age
# rotation slots. No additional requests, no starvation, no milestone bypass.
rotation_day=dt.date(2026,12,2)
rotation_stamp=dt.datetime(2026,12,2,13,30,tzinfo=dt.timezone.utc)
rotation_jobs=[('espn','football','soccer/all','Football',rotation_day+dt.timedelta(days=i)) for i in range(3)]
rotation_jobs += [('scores24','football',None,None,rotation_day+dt.timedelta(days=2)),('espn','basketball','basketball/nba','NBA',rotation_day+dt.timedelta(days=2))]
def demand_row(n):
 return {'total':n,'states':{'unmatched':n}}
d4=rotation_day+dt.timedelta(days=4);d5=rotation_day+dt.timedelta(days=5);d7=rotation_day+dt.timedelta(days=7)
board={'sport':'football','checkedAt':rotation_stamp.isoformat(),'dateCoverage':{'timezone':'Asia/Bangkok','referenceDate':rotation_day.isoformat(),'byDate':{
 d4.isoformat():demand_row(30),d5.isoformat():demand_row(5),d7.isoformat():{'total':4,'states':{'unmatched':5}},
 (rotation_day+dt.timedelta(days=31)).isoformat():demand_row(99)}}}
demand=M['football_upcoming_demand'](board,rotation_day,rotation_stamp)
assert demand=={d4:30,d5:5}
plan,pick=M['football_upcoming_jobs'](rotation_jobs,rotation_day,2,rotation_stamp,{},demand)
assert pick==d4 and len(plan)==len(rotation_jobs) and plan[:2]+plan[3:]==rotation_jobs[:2]+rotation_jobs[3:]
observed=note({},d4,rotation_day,rotation_stamp)
assert M['football_upcoming_jobs'](rotation_jobs,rotation_day,2,rotation_stamp,observed,demand)[1]==d5
assert not M['football_upcoming_demand'](board,rotation_day,rotation_stamp+dt.timedelta(hours=7))
assert not M['football_upcoming_demand'](board,rotation_day,rotation_stamp-dt.timedelta(seconds=1))
assert not M['football_upcoming_demand']({**board,'sport':'basketball'},rotation_day,rotation_stamp)
assert not M['football_upcoming_demand']({**board,'dateCoverage':{**board['dateCoverage'],'timezone':'UTC'}},rotation_day,rotation_stamp)
assert M['football_upcoming_jobs'](rotation_jobs,rotation_day,7,rotation_stamp,{},demand)==(rotation_jobs,None)
fresh_near={}
for n in range(2,8):fresh_near=note(fresh_near,rotation_day+dt.timedelta(days=n),rotation_day,rotation_stamp)
assert M['football_upcoming_jobs'](rotation_jobs,rotation_day,2,rotation_stamp,fresh_near,{rotation_day+dt.timedelta(days=8):100})[1]==rotation_day+dt.timedelta(days=14)
print('PASS demand-aware football rotation retains fixed request budget, date freshness and milestone priority')


# D+110 represents the retained 25 March 2027 Nations League demand
# from the Dec 5 board. No placeholder start may become a price binding.
far_today=dt.date(2026,12,5)
far_now=dt.datetime(2026,12,5,3,30,tzinfo=dt.timezone.utc)
far_day=far_today+dt.timedelta(days=110)
far_jobs=[('espn','football','soccer/all','Football',far_today+dt.timedelta(days=i)) for i in range(3)]
far_jobs+= [('espn','basketball','basketball/nba','NBA',far_today+dt.timedelta(days=2))]
far_old={}
for n in (2,3,4,5,6,7,14,30):far_old=note(far_old,far_today+dt.timedelta(days=n),far_today,far_now)
for n in (60,90):far_old=note(far_old,far_today+dt.timedelta(days=n),far_today,far_now-dt.timedelta(days=2))
far_board={'sport':'football','checkedAt':far_now.isoformat(),'dateCoverage':{'timezone':'Asia/Bangkok','referenceDate':far_today.isoformat(),'byDate':{far_day.isoformat():{'total':8,'states':{'unmatched':8}}}}}
far_demand=M['football_upcoming_demand'](far_board,far_today,far_now)
assert far_day.isoformat()=='2027-03-25' and far_demand=={far_day:8}
far_plan,picked=M['football_upcoming_jobs'](far_jobs,far_today,2,far_now,far_old,far_demand)
assert picked==far_day and len(far_plan)==len(far_jobs) and far_plan[:2]+far_plan[3:]==far_jobs[:2]+far_jobs[3:]
far_old=note(far_old,far_day,far_today,far_now,'failed')
assert M['football_upcoming_jobs'](far_jobs,far_today,2,far_now,far_old,far_demand)[1]!=far_day
assert M['football_upcoming_jobs'](far_jobs,far_today,2,far_now,{},far_demand)[1]!=far_day
far_row={'id':'espn-football-987','provider':'ESPN','date':far_day.isoformat(),'start':far_day.isoformat()+'T15:00:00Z','time':'22:00','a':'Team A','b':'Team B','aId':'1','bId':'2','status':'scheduled','kickoffConfirmed':True}
assert M['football_future_rows']([far_row],[far_today],far_today,{})==([far_row],{far_day})
for wrong in ({'kickoffConfirmed':False},{'kickoffConfirmed':None},{'time':None},{'time':'21:59'},{'sourceConflicts':['test']},{'a':'TBD Home','aId':'0'}):
 assert M['football_future_rows']([{**far_row,**wrong}],[far_today],far_today,{})==([],set()),wrong
assert M['football_future_rows']([far_row],[far_today],far_today,{'espn-football-987':{'2027-03-26'}})==([],set())
confirmed=event('pre');confirmed['competitions'][0]['timeValid']=True
assert M['normalize'](confirmed,'football','League','stamp')['kickoffConfirmed'] is True
print('PASS evidence-directed D+110 Nations League sampling, fixed slot budget and explicit kickoff guards')


# Reuse the same dated board slot to prioritize a missing board only when
# equally due, after fixed milestone priorities. A stale or mismatched
# replay cannot influence scheduling, and newly available files cancel hints.
import tempfile as missing_tempfile
with missing_tempfile.TemporaryDirectory() as tmp:
 folder=pathlib.Path(tmp)
 missing_day=rotation_day+dt.timedelta(days=11)
 other_day=rotation_day+dt.timedelta(days=12)
 mapping={'sport':'football','checkedAt':rotation_stamp.isoformat(),'dateCoverage':{'timezone':'Asia/Bangkok','referenceDate':rotation_day.isoformat(),'byDate':{
  missing_day.isoformat():demand_row(1),other_day.isoformat():demand_row(20)}}}
 replay={'footballRetainedReplay':{'mode':'retained_identity_replay_only','sourceCheckedAt':mapping['checkedAt'],'evaluatedAt':rotation_stamp.isoformat(),'unresolvedDateInventory':[
  {'date':missing_day.isoformat(),'unresolved':1,'sameDateBoardMissing':1},
  {'date':other_day.isoformat(),'unresolved':20,'sameDateBoardAvailable':20}]}}
 hints=M['football_missing_board_demand'](mapping,replay,rotation_day,rotation_stamp,folder)
 assert hints=={missing_day:1}
 for invalid in ({**replay['footballRetainedReplay'],'sourceCheckedAt':'wrong'},
                 {**replay['footballRetainedReplay'],'evaluatedAt':(rotation_stamp-dt.timedelta(hours=7)).isoformat()},
                 {**replay['footballRetainedReplay'],'unresolvedDateInventory':[{'date':missing_day.isoformat(),'unresolved':2,'sameDateBoardMissing':2}]}):
  assert not M['football_missing_board_demand'](mapping,{'footballRetainedReplay':invalid},rotation_day,rotation_stamp,folder)
 old=dict(fresh_near)
 for n in (14,30):old=note(old,rotation_day+dt.timedelta(days=n),rotation_day,rotation_stamp-dt.timedelta(hours=5))
 # The daily deep milestone wins when due. Mark it as already sampled
 # so this test exercises the intended ordinary distant-board slot.
 old=note(old,rotation_day+dt.timedelta(days=60),rotation_day,rotation_stamp-dt.timedelta(hours=2))
 demand=M['football_upcoming_demand'](mapping,rotation_day,rotation_stamp)
 plan,pick=M['football_upcoming_jobs'](rotation_jobs,rotation_day,2,rotation_stamp,old,demand,hints)
 assert pick==missing_day and len(plan)==len(rotation_jobs) and plan[:2]+plan[3:]==rotation_jobs[:2]+rotation_jobs[3:]
 old=note(old,missing_day,rotation_day,rotation_stamp)
 assert M['football_upcoming_jobs'](rotation_jobs,rotation_day,2,rotation_stamp,old,demand,hints)[1]!=missing_day
 (folder/(missing_day.isoformat()+'.json.gz')).touch()
 assert not M['football_missing_board_demand'](mapping,replay,rotation_day,rotation_stamp,folder)
print('PASS missing football board priority uses same snapshot, actual absence and fixed request budget')

# Football-Data.org fallback: explain gaps per source league without
# expanding publication scope or accepting explicitly unconfirmed kickoff.
F=runpy.run_path(str(ROOT/'scripts/football-data-free-recovery.py'))
context={'provider':'ESPN','feed':'soccer/eng.1','seasonYear':2026,'tableKey':'ESPN|soccer/eng.1|2026','teamIds':['1','2']}
fixture={'status':'scheduled','provider':'ESPN','country':'England','competition':'Premier League','gender':'men','sourceContexts':[context]}
assert F['target'](fixture)==('soccer/eng.1',2026)
assert F['target']({**fixture,'sourceContexts':[None,context]})==('soccer/eng.1',2026)
for invalid in (None,{},[None,'bad']):assert F['target']({**fixture,'sourceContexts':invalid}) is None
pending={**fixture,'kickoffConfirmed':False}
unsupported={**fixture,'sourceContexts':None}
conflict={**fixture,'sourceConflicts':['test']}
assert F['target'](pending) is None
scores,summary=F['inspect_targets']([{'matches':[fixture,pending,unsupported,conflict]}])
assert scores=={('soccer/eng.1',2026):10}
assert summary['ineligibleFixturesWithGaps']==3 and summary['excludedGap_pendingKickoff']==1
report=F['league_gap_report']([{'matches':[fixture,pending,unsupported,conflict]}])[0]
assert report['missingFields']==40 and report['eligibleMissingFields']==10
assert report['excludedGapReasons']=={'pendingKickoff':1,'noSupportedLeagueContext':1,'sourceConflict':1}
print('PASS football standings fallback eligibility and per-league gap reasons')
