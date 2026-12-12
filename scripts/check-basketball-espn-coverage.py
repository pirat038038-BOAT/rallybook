"""Verify NCAA scope without network calls or importing the multi-sport runner."""
import ast,datetime as dt,pathlib
from urllib.parse import urlparse,parse_qs
path=pathlib.Path(__file__).with_name('refresh-sports-daily.py')
tree=ast.parse(path.read_text())
fn=next(n for n in tree.body if isinstance(n,ast.FunctionDef) and n.name=='espn_scoreboard_url')
ns={}
exec(compile(ast.Module(body=[fn],type_ignores=[]),str(path),'exec'),ns)
day=dt.date(2026,12,3)
for feed in ('basketball/mens-college-basketball','basketball/womens-college-basketball','basketball/nba','basketball/wnba','soccer/all','volleyball/womens-college-volleyball'):
 url=ns['espn_scoreboard_url'](feed,day)
 p=urlparse(url);q=parse_qs(p.query)
 assert p.scheme=='https' and p.netloc=='site.api.espn.com'
 assert p.path=='/apis/site/v2/sports/'+feed+'/scoreboard'
 expected={'dates':['20261203'],'limit':['1000']}
 if feed in ('basketball/mens-college-basketball','basketball/womens-college-basketball'):expected['groups']=['50']
 assert q==expected,(feed,q)
# Check the real collector uses the tested URL builder once per existing job.
calls=[n for n in ast.walk(tree) if isinstance(n,ast.Call) and isinstance(n.func,ast.Name) and n.func.id=='espn_scoreboard_url']
assert len(calls)==1
print('PASS explicit NCAA Division I group for both genders, unchanged NBA/WNBA and other sports, existing request count')

# Test the NCAA-only board parser with explicit synthetic event normalization.
import collections,re
board_fn=next(n for n in tree.body if isinstance(n,ast.FunctionDef) and n.name=='ncaa_scoreboard_rows')
def normalize(event,sport,label,checked,feed,meta,source_board=None):
 if event.get('malformed'):raise AttributeError('bad nested field')
 return {'id':'espn-basketball-'+event['id'],'gender':event.get('gender',''),'aId':'1','bId':'1' if event.get('sameTeam') else '2'}
scope={'collections':collections,'re':re,'normalize':normalize,'ncaa_event_identity':lambda event:None,'ncaa_final_consistent':lambda event,row:None}
exec(compile(ast.Module(body=[board_fn],type_ignores=[]),str(path),'exec'),scope)
board={'events':[{'id':'11'},{'id':'12','gender':'women'},None,{'id':'13'},{'id':'13','malformed':True},{'id':'14','malformed':True},{'id':'15','sameTeam':True},{'id':'16','gender':'men'}]}
rows,rejected=scope['ncaa_scoreboard_rows'](board,'basketball/womens-college-basketball','NCAA women','stamp')
assert [r['id'] for r in rows]==['espn-basketball-11','espn-basketball-12']
assert all(r['gender']=='women' for r in rows)
assert len(rejected)==6
assert sum(r['error']=='duplicate_event_id' for r in rejected)==2
assert any(r['error']=='feed_gender_conflict' for r in rejected)
assert any(r['error']=='invalid_team_identity' for r in rejected)
rows,rejected=scope['ncaa_scoreboard_rows']({'events':[{'id':'21'},{'id':'22','gender':'women'}]},'basketball/mens-college-basketball','NCAA men','stamp')
assert len(rows)==1 and rows[0]['gender']=='men' and len(rejected)==1
print('PASS NCAA partial response isolation, duplicate event rejection and feed-scoped gender evidence')

# Test actual identity gate independently from network and the generic parser.
identity_fn=next(n for n in tree.body if isinstance(n,ast.FunctionDef) and n.name=='ncaa_event_identity')
scope['dt']=dt
exec(compile(ast.Module(body=[identity_fn],type_ignores=[]),str(path),'exec'),scope)
from copy import deepcopy
good={'id':'31','date':'2026-12-03T01:00:00Z','competitions':[{'competitors':[
 {'id':'1','homeAway':'home','team':{'id':'1','displayName':'Home'}},
 {'id':'2','homeAway':'away','team':{'id':'2','displayName':'Away'}}]}]}
scope['ncaa_event_identity'](good)
bad=[]
for i in range(5):
 event=deepcopy(good);event['id']=str(32+i);bad.append(event)
bad[0]['date']='2026-12-03T01:00:00'
bad[1]['competitions'][0]['competitors'][1]['homeAway']='home'
bad[2]['competitions'][0]['competitors'][1]['team']['id']='9'
bad[3]['competitions'].append(deepcopy(good['competitions'][0]))
bad[4]['competitions'][0]['competitors'][0]['team']['displayName']=' '
rows,rejected=scope['ncaa_scoreboard_rows']({'events':[good,*bad]},'basketball/mens-college-basketball','NCAA men','stamp')
assert len(rows)==1 and rows[0]['id']=='espn-basketball-31'
assert [r['error'] for r in rejected]==['invalid_start_time','invalid_team_identity','invalid_team_identity','invalid_competition_identity','invalid_team_identity']
try:
 scope['ncaa_scoreboard_rows']({'leagues':[{'slug':'womens-college-basketball'}],'events':[good]},'basketball/mens-college-basketball','NCAA men','stamp')
except ValueError as e:assert str(e)=='NCAA feed league mismatch'
else:raise AssertionError('opposite league accepted')
print('PASS strict source event identity, two distinct ordered sides, nested team IDs, explicit timezone and feed league consistency')

# Exercise real NCAA normalization, with only the external odds dependency stubbed.
from zoneinfo import ZoneInfo
scope.update(TZ=ZoneInfo('Asia/Bangkok'),CONTEXT={'espn_quotes':lambda *args:[]})
for name in ('normalize','ncaa_final_consistent'):
 node=next(n for n in tree.body if isinstance(n,ast.FunctionDef) and n.name==name)
 exec(compile(ast.Module(body=[node],type_ignores=[]),str(path),'exec'),scope)
feed='basketball/womens-college-basketball'
meta={'slug':'womens-college-basketball','name':"NCAA Women's Basketball",'season':{'year':2027}}
event={'id':'100','date':'2026-12-02T20:30:00Z','competitions':[{'altGameNote':'Conference Challenge','status':{'type':{'state':'pre','completed':False}},'competitors':[{'id':'2','homeAway':'away','team':{'id':'2','displayName':'Away'},'score':'0'},{'id':'1','homeAway':'home','team':{'id':'1','displayName':'Home'},'score':'0'}]}]}
rows,rejected=scope['ncaa_scoreboard_rows']({'leagues':[meta],'events':[event]},feed,'NCAA women','stamp')
assert not rejected and len(rows)==1
r=rows[0]
assert (r['a'],r['b'],r['date'],r['time'],r['gender'])==('Home','Away','2026-12-03','03:30','women')
assert r['score']==[None,None] and r['winner'] is None
assert r['sourceContexts'][0]['tableKey']=='ESPN|basketball/womens-college-basketball|2027'
finished=deepcopy(event);finished['id']='101';c=finished['competitions'][0]
c['status']['type']={'state':'post','completed':True,'name':'STATUS_FINAL'}
c['competitors'][0].update(score='62',winner=False);c['competitors'][1].update(score='75',winner=True)
conflict=deepcopy(finished);conflict['id']='102'
conflict['competitions'][0]['competitors'][0]['winner']=True
conflict['competitions'][0]['competitors'][1]['winner']=False
both=deepcopy(finished);both['id']='103';both['competitions'][0]['competitors'][0]['winner']=True
tied=deepcopy(finished);tied['id']='104';tied['competitions'][0]['competitors'][0]['score']='75'
invalid=deepcopy(finished);invalid['id']='105';invalid['competitions'][0]['competitors'][0]['score']=''
unknown=deepcopy(finished);unknown['id']='106'
for p in unknown['competitions'][0]['competitors']:p.pop('winner',None)
rows,rejected=scope['ncaa_scoreboard_rows']({'leagues':[meta],'events':[finished,conflict,both,tied,invalid,unknown]},feed,'NCAA women','stamp')
assert [r['id'] for r in rows]==['espn-basketball-101','espn-basketball-106']
assert rows[0]['score']==['75','62'] and rows[0]['winner']==1
assert rows[1]['winner'] is None
assert [r['error'] for r in rejected]==['final_winner_conflict','final_winner_conflict','invalid_final_score','invalid_final_score']
print('PASS NCAA normalizer integration: Bangkok date, side ordering, season/gender, valid final and quarantine conflicting or invalid final')

# A league-table lookup year is weaker evidence than a season on the fixture.
import runpy
scope['BASKETBALL_FILL']=runpy.run_path(str(path.with_name('basketball-field-recovery.py')))
scoreboard=ns['espn_scoreboard_url'](feed,dt.date(2026,12,2))
observed='2026-12-02T19:30:00Z'
explicit=deepcopy(event)
explicit['season']={'year':2027,'slug':'regular-season'}
explicit['competitions'][0]['id']=explicit['id']
meta['season']['displayName']='2026-27'
no_event_season=deepcopy(explicit);no_event_season.pop('season')
events,rejected=scope['ncaa_scoreboard_rows']({'leagues':[meta],'events':[explicit]},feed,'NCAA women',observed,scoreboard)
assert not rejected and len(events)==1
verified=events[0]
assert verified['espnSeason']=={'year':2027,'phase':'regular-season','displayName':'2026-27'}
proof=verified['fieldEvidence']['espnSeason']
assert proof['source']==scoreboard and proof['sourceMatchId']=='100' and proof['teamIds']==['1','2'] and proof['checkedAt']==observed
latest=scope['normalize'](no_event_season,'basketball',meta['name'],'2026-12-02T20:00:00Z',feed,meta,scoreboard)
assert 'espnSeason' not in latest and latest['sourceContexts'][0]['seasonYear']==2027
wrong_season=scope['normalize'](no_event_season,'basketball',meta['name'],'2026-12-02T20:00:00Z',feed,{**meta,'season':{'year':2026}},scoreboard)
retain=scope['BASKETBALL_FILL']['retain_espn_event_season']
retain(wrong_season,verified);assert 'espnSeason' not in wrong_season
retain(latest,verified);assert latest['espnSeason']==verified['espnSeason'] and latest['fieldEvidence']['espnSeason']==proof
assert 'displayName' not in scope['normalize'](explicit,'basketball',meta['name'],observed,feed,{**meta,'season':{'year':2026,'displayName':'2025-26'}},scoreboard)['espnSeason']
bad_team=deepcopy(explicit);bad_team['competitions'][0]['competitors'][0]['team']['id']='11'
assert 'espnSeason' not in scope['normalize'](bad_team,'basketball',meta['name'],observed,feed,meta,scoreboard)
print('PASS explicit ESPN basketball event season, exact native IDs, retained provenance and conflicting lookup seasons')

# Volleyball NCAA scope: independent of free-text tournament title; no venue inference.
node=next(n for n in tree.body if isinstance(n,ast.FunctionDef) and n.name=='volleyball_espn_feed_metadata')
exec(compile(ast.Module(body=[node],type_ignores=[]),str(path),'exec'),scope)
for gender,slug in [('women','womens-college-volleyball'),('men','mens-college-volleyball')]:
    vfeed='volleyball/'+slug
    vmeta={'slug':slug,'name':'NCAA Volleyball','season':{'year':2027}}
    vr=scope['normalize'](deepcopy(event),'volleyball','NCAA Volleyball','stamp',vfeed,vmeta)
    assert vr['gender']==gender and vr['discipline']=='teams'
    assert vr['country']=='' and vr['countryBasis']=='venue'
    assert vr['sourceContexts'][0]['feed']==vfeed
    assert vr['competition']=='Conference Challenge'
    try:
        scope['normalize'](deepcopy(event),'volleyball','NCAA Volleyball','stamp',vfeed,dict(vmeta,slug='other'))
    except ValueError as e:assert str(e)=='Volleyball feed league mismatch'
    else:raise AssertionError('Wrong volleyball league accepted')
    bad=deepcopy(event);bad['competitions'][0]['altGameNote']="Men's Volleyball" if gender=='women' else "Women's Volleyball"
    try:
        scope['normalize'](bad,'volleyball','NCAA Volleyball','stamp',vfeed,vmeta)
    except ValueError as e:assert str(e)=='Volleyball feed gender conflict'
    else:raise AssertionError('Conflicting volleyball gender accepted')
assert 'discipline' not in scope['normalize'](deepcopy(event),'basketball','NCAA women','stamp',feed,meta)
print('PASS volleyball NCAA team discipline and gender scope, conflicting metadata rejected and no inferred venue')

# Volleyball availability must describe the exact Bangkok date, not any
# successful observation from the surrounding refresh window.
node=next(n for n in tree.body if isinstance(n,ast.FunctionDef) and n.name=='volleyball_day_health')
vfeeds={'volleyball':[('volleyball/womens-college-volleyball','NCAA women'),('volleyball/mens-college-volleyball','NCAA men')]}
health_scope={'FEEDS':vfeeds,'re':re}
exec(compile(ast.Module(body=[node],type_ignores=[]),str(path),'exec'),health_scope)
health=health_scope['volleyball_day_health']
day='2026-12-10'
reports=[{'provider':'Betapilive','date':day,'status':'failed','error':'Conservative source request budget reached; deferred to next hour'},
         {'provider':'Scores24','date':day,'status':'ok','matches':7},
         {'provider':'ESPN','date':day,'feed':vfeeds['volleyball'][0][0],'status':'ok','accepted':4},
         {'provider':'ESPN','date':day,'feed':vfeeds['volleyball'][1][0],'status':'ok','accepted':0},
         {'provider':'AiScore','date':None,'status':'ok','matches':10}]
status,errors,sources=health(day,reports,[])
assert status=='partial' and errors[0]['status']=='deferred'
assert reports[0]['status']=='failed' # original source report preserved
assert next(x for x in sources if x['provider']=='AiScore')['status']=='no_date_observation'
assert next(x for x in sources if x['provider']=='Scores24')['reportedRows']==7
assert health('2026-12-11',reports,[])[0]=='unavailable'
assert health(day,reports,[{'provider':'AiScore','date':day}])[0]=='partial'
healthy=[{**r,'status':'ok','matches':1} if r['provider']=='Betapilive' else r for r in reports]
assert health(day,healthy,[{'provider':'AiScore','date':day}])[0]=='ok'
failed=[{'provider':'Betapilive','date':day,'status':'failed','error':'HTTP 500'}]
assert health(day,failed,[])[1][0]['status']=='failed'
print('PASS volleyball exact-date health, quota deferral and empty board observations')

assert next(x for x in sources if x['provider']=='Betapilive')['reason']=='request_budget_or_backoff'
denied=[{'provider':'AiScore','date':None,'status':'failed','error':'HTTP Error 403: Forbidden'}]
assert next(x for x in health(day,denied,[])[2] if x['provider']=='AiScore')['reason']=='access_denied'
assert next(x for x in health(day,failed,[])[2] if x['provider']=='Betapilive')['reason']=='source_failure'
print('PASS volleyball source health reason classification')
