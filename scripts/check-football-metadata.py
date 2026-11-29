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
print('PASS: football metadata, events, explicit lineup identity, formation, unknown starters and cross-team conflicts')
