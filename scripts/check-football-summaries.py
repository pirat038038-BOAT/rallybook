"""Offline summary enrichment identity and request cap."""
import pathlib,runpy,datetime as dt
ROOT=pathlib.Path(__file__).resolve().parents[1]
M=runpy.run_path(str(ROOT/'scripts/refresh-football-summaries.py'))
P=runpy.run_path(str(ROOT/'scripts/refresh-sports-daily.py'))['football_match_lineups']
start='2026-11-29T12:00:00Z'
row={'id':'espn-football-42','provider':'ESPN','status':'completed','winner':1,'aId':'11','bId':'12','start':start,'score':['2','1'],'tableKeys':['ESPN|soccer/eng.1|2026']}
doc={'header':{'id':'42','competitions':[{'date':start,'status':{'type':{'completed':True}},'competitors':[{'homeAway':'away','team':{'id':'12'},'score':'1'},{'homeAway':'home','team':{'id':'11'},'score':'2'}]}]},'rosters':[{'team':{'id':'11'},'roster':[{'athlete':{'id':'7','displayName':'Player'},'starter':True}]}]}
item=M['normalize_summary'](doc,row,'soccer/eng.1','source','checked',P)
assert item['lineups'][0]['players'][0]['id']=='7'
cache={row['id']:item}
assert M['enrich'](row,cache)['lineupSource']=='source'
assert M['enrich']({**row,'score':['3','1']},cache) is None
assert M['enrich']({**row,'sourceConflicts':True},cache) is None
for bad in [{**doc,'header':{**doc['header'],'id':'99'}},{**doc,'rosters':[]}]:
    try:M['normalize_summary'](bad,row,'soccer/eng.1','source','checked',P)
    except ValueError:pass
    else:raise AssertionError('invalid summary accepted')
now=dt.datetime(2026,11,30,tzinfo=dt.timezone.utc)
rows=[{**row,'id':f'espn-football-{i}'} for i in range(1,30)]
assert len(M['select_jobs'](rows,{},now,99))==8
assert not M['select_jobs']([row],{'attempts':{row['id']:{'at':now.isoformat()}}},now)
assert M['feed_for']({**row,'tableKeys':['ESPN|soccer/eng.1|2026','ESPN|soccer/eng.2|2026']}) is None
print('PASS: summary identity, exact score and time, no false lineups, bounded retry queue')

# Explicit team statistics, partial observations and section provenance.
stats_doc={**doc,'rosters':[],'boxscore':{'teams':[
 {'team':{'id':'11'},'statistics':[{'name':'possessionPct','displayValue':'55.2%'},{'name':'totalShots','value':10},{'name':'shotsOnTarget','value':4},{'name':'wonCorners','value':0},{'name':'yellowCards','value':True},{'name':'expectedGoals','value':'1.25'},{'name':'offsides','value':1},{'name':'offsides','value':2}]},
 {'team':{'id':'12'},'statistics':[{'name':'possessionPct','value':44.8},{'name':'totalShots','value':5},{'name':'shotsOnTarget','value':7},{'name':'redCards','value':0}]},
 {'team':{'id':'99'},'statistics':[{'name':'totalShots','value':99}]}]}}
stat_item=M['normalize_summary'](stats_doc,row,'soccer/eng.1','stats-source','stats-checked',P)
assert stat_item['lineups']==[]
assert stat_item['teamStats']=={'11':{'possessionPct':55.2,'totalShots':10,'shotsOnTarget':4,'wonCorners':0,'expectedGoals':1.25},'12':{'possessionPct':44.8,'redCards':0}}
merged=M['retain_sections'](item,stat_item)
assert merged['lineups']==item['lineups'] and merged['lineupCheckedAt']=='checked'
metadata=M['enrich'](row,{row['id']:merged})
assert metadata['teamStatsCheckedAt']=='stats-checked' and metadata['lineupCheckedAt']=='checked'
assert M['enrich'](row,{row['id']:stat_item})['teamStats']['11']['totalShots']==10
assert M['retain_sections'](stat_item,item)['teamStatsSource']=='stats-source'
assert M['retain_sections'](item,{**stat_item,'binding':{}})['lineups']==[]
print('PASS: explicit team statistics, exact team IDs, missing and conflicting values, cache section retention')

# Regulation halves must be explicit, ordered, final and reconciled to FT.
import copy
half_doc=copy.deepcopy(doc)
half_doc['rosters']=[]
comp=half_doc['header']['competitions'][0]
comp['status']['type']['name']='STATUS_FULL_TIME'
comp['competitors'][0]['linescores']=[{'period':2,'value':1},{'period':1,'value':0}]
comp['competitors'][1]['linescores']=[{'period':1,'value':1},{'period':2,'value':1}]
url='https://site.api.espn.com/apis/site/v2/sports/soccer/eng.1/summary?event=42'
checked='2026-11-30T00:00:00+00:00'
half=M['normalize_summary'](half_doc,row,'soccer/eng.1',url,checked,P)
assert half['regulationHalves']['scores']==[[1,1],[0,1]]
assert M['enrich'](row,{row['id']:half})['regulationHalvesSource']==url
assert M['enrich']({**row,'periodScoreConflict':True},{row['id']:half}) is None
assert M['enrich'](row,{row['id']:{**half,'source':'https://example.org/'}}) is None
assert M['enrich'](row,{row['id']:{**half,'regulationHalves':{**half['regulationHalves'],'scores':[[2,2],[0,1]]}}}) is None
assert M['retain_sections'](half,stat_item)['regulationHalvesCheckedAt']==checked
for change in ('extra_time','duplicate_period','wrong_total','wrong_display','missing_period'):
    bad=copy.deepcopy(half_doc)
    c=bad['header']['competitions'][0]
    periods=c['competitors'][0]['linescores']
    if change=='extra_time':c['status']['type']['name']='STATUS_EXTRA_TIME'
    elif change=='duplicate_period':periods[0]['period']=1
    elif change=='wrong_total':periods[0]['value']=2
    elif change=='wrong_display':periods[0]['displayValue']='0'
    else:periods[0].pop('period')
    assert M['regulation_halves'](c) is None,change
    try:M['normalize_summary'](bad,row,'soccer/eng.1',url,checked,P)
    except ValueError:pass
    else:raise AssertionError(change)
assert M['enrich']({**row,'score':['1','1']},{row['id']:half}) is None
print('PASS: explicit regulation halves, ordered final reconciliation, invalid periods and independent cache retention')

# Daily projection binds the original ESPN event, teams, time and final score.
F=runpy.run_path(str(ROOT/'scripts/team-match-form.py'))
daily={**row,'date':'2026-11-29'}
hist={**daily,'matchMetadata':M['enrich'](row,{row['id']:half})}
p=F['football_daily_halves'](daily,hist,now)
assert p and p['scores']==[[1,1],[0,1]] and p['id']==daily['id']
for patch in ({'aId':'99'},{'start':'2026-11-29T13:00:00Z'},{'score':['1','1']},{'sourceConflicts':True},{'periodScoreConflict':True},{'status':'live'}):
    assert F['football_daily_halves']({**daily,**patch},hist,now) is None
assert F['football_daily_halves'](daily,{**hist,'matchMetadata':{**hist['matchMetadata'],'regulationHalvesCheckedAt':'2027-01-01T00:00:00Z'}},now) is None
print('PASS: exact daily half projection and conflict rejection')

# Preserve prior explicit halves through a missing-section daily refresh.
R=runpy.run_path(str(ROOT/'scripts/football-daily-field-recovery.py'))
retained=copy.deepcopy(hist)
def blank():
    r=copy.deepcopy(retained)
    r['matchMetadata']['regulationHalves']=None
    return r
new=blank()
assert R['retain_regulation_halves'](new,retained,now)
assert new['matchMetadata']['regulationHalves']==retained['matchMetadata']['regulationHalves']
assert new['matchMetadata']['regulationHalvesCheckedAt']==checked
assert F['football_daily_halves'](daily,new,now)
for patch in ({'aId':'99'},{'score':['1','1']},{'sourceConflicts':True},{'periodScoreConflict':True},{'status':'live'},{'kickoffConfirmed':False}):
    assert not R['retain_regulation_halves']({**blank(),**patch},retained,now)
future=copy.deepcopy(retained);future['matchMetadata']['regulationHalvesCheckedAt']='2027-01-01T00:00:00Z'
assert not R['retain_regulation_halves'](blank(),future,now)
conflict=blank();conflict['matchMetadata']['regulationHalves']={**half['regulationHalves'],'scores':[[0,2],[1,0]]}
assert not R['retain_regulation_halves'](conflict,retained,now)
assert conflict['periodScoreConflict'] is True and not conflict['matchMetadata'].get('regulationHalves')
print('PASS: preserve exact prior halves and suppress conflicting or future evidence')

# Missing recent regulation halves receive a bounded lane, preserving older detail work.
recent=[{**row,'id':f'espn-football-{i}'} for i in range(100,110)]
older=[{**row,'id':f'espn-football-{i}','start':'2026-10-01T12:00:00Z'} for i in range(200,210)]
chosen=M['select_jobs'](recent+older,{},now)
assert len(chosen)==8
assert sum(j[0]['id'].startswith('espn-football-1') for j in chosen)==6
assert sum(j[0]['id'].startswith('espn-football-2') for j in chosen)==2
assert len(M['select_jobs'](recent,{},now))==8
assert len(M['select_jobs'](older,{},now))==8
assert M['select_jobs']([row,row],{},now)==[]
assert M['select_jobs']([{**row,'start':'2027-01-01T00:00:00Z'}],{},now)==[]
assert M['select_jobs']([{**row,'kickoffConfirmed':False}],{},now)==[]
assert M['select_jobs']([{**row,'supplemental':True}],{},now)==[]
assert M['select_jobs'](recent,{'attempts':{r['id']:{'at':now.isoformat()} for r in recent}},now)==[]
assert len(M['select_jobs'](recent+older,{},now,1))==1
print('PASS: prioritized missing recent halves, fairness, cooldown and unchanged request cap')
