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
fr_base={'id':'espn-football-100','provider':'ESPN','source':'https://www.espn.com/','checkedAt':'2026-11-30T08:00:00Z','date':'2026-11-30','start':'2026-11-30T12:00:00Z','competition':'Premier League','a':'Team A','b':'Team B','time':None,'country':'','status':'scheduled','score':[None,None]}
fr_source={**fr_base,'id':'scores24-football-200','provider':'Scores24','source':'https://scores24.live/','a':'Team B','b':'Team A','time':'19:00','country':'England','countryBasis':'league','gender':'men','discipline':'teams','round':'Round 10'}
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
