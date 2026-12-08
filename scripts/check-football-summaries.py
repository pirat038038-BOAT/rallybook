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


# Regulation halves are admitted only with explicit period IDs and full-time totals.
import copy
halves_doc=copy.deepcopy(doc)
halves_doc['rosters']=[]
comp=halves_doc['header']['competitions'][0]
comp['status']['type']['name']='STATUS_FULL_TIME'
comp['competitors'][0]['linescores']=[{'period':1,'value':0},{'period':2,'value':1}]
comp['competitors'][1]['linescores']=[{'period':1,'value':1},{'period':2,'value':1}]
halves=M['normalize_summary'](halves_doc,row,'soccer/eng.1','halves-source','halves-checked',P)
assert halves['regulationHalves']['scores']==[[1,1],[0,1]]
assert M['enrich'](row,{row['id']:halves})['regulationHalvesSource']=='halves-source'
assert M['retain_sections'](halves,item)['regulationHalvesCheckedAt']=='halves-checked'
for change in ('extra-time','bad-total','missing-period'):
    bad=copy.deepcopy(comp)
    if change=='extra-time':bad['status']['type']['name']='STATUS_FINAL_AET'
    elif change=='bad-total':bad['competitors'][0]['linescores'][0]['value']=2
    else:bad['competitors'][0]['linescores'][0].pop('period')
    assert M['regulation_halves'](bad) is None
print('PASS: explicit regulation halves from exact ESPN summaries, section retention and rejection guards')
