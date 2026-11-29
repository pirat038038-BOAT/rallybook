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
print('PASS: football scoreboard metadata, exact orientation, missing values, zero attendance and sport isolation')
