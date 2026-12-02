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
def normalize(event,sport,label,checked,feed,meta):
 if event.get('malformed'):raise AttributeError('bad nested field')
 return {'id':'espn-basketball-'+event['id'],'gender':event.get('gender',''),'aId':'1','bId':'1' if event.get('sameTeam') else '2'}
scope={'collections':collections,'re':re,'normalize':normalize,'ncaa_event_identity':lambda event:None}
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
