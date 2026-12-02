import pathlib,runpy
M=runpy.run_path(str(pathlib.Path(__file__).with_name('basketballapi-net-connection.py')))
calls=[]
def fake(key,path):
 calls.append(path)
 if path=='/usage':return 'ok',{'data':{'plan':'Free key','limits':{'per_day':100,'per_minute':10},'remaining':50,'key':'never-print'}}
 return 'ok',{'meta':{'plan':'Free key','total':60,'next_cursor':'private-cursor'},'data':[{'id':'gm_PRIVATE','home':{'id':'tm_HOME','name':'private-home'},'away':{'id':'tm_AWAY','name':'private-away'},'competition':{'id':'cp_LEAGUE','name':'private-league'},'date':'2026-12-02','tip_off':'2026-12-02T01:00:00Z','status':'final','home_score':80,'away_score':70}]}
r=M['run']('test-secret',fake,'2026-12-02')
assert r['status']=='ok' and r['calls']==2 and r['pageCounts']['finalScore']==1 and r['hasMore']
assert r['pageCounts']['identityFields']==1 and r['distinctCompetitions']==1 and r['pageCounts']['kickoffField']==1
assert r['reportedTotal']==60 and len(calls)==2 and 'private' not in str(r) and 'secret' not in str(r) and 'never-print' not in str(r)
assert M['run']('',fake)['status']=='missing_secret'
calls.clear()
def denied(key,path):
 calls.append(path)
 return 'ok',{'data':{'plan':'Live','limits':{'per_day':10000,'per_minute':60},'remaining':100}}
assert M['run']('test',denied)['status']=='free_plan_unconfirmed' and calls==['/usage']
assert M['run']('test',lambda *args:('unauthorized',None))['status']=='unauthorized'
print('PASS manual free-plan validation, bounded calls, aggregate-only results, no secret leakage')

def window(key,path):
 assert path=='/usage'
 return 'ok',{'data':{'plan':'Free key','limits':{'per_day':100,'per_minute':10},'remaining':50,'window':{'from':'2026-12-01','to':'2026-12-01'}}}
assert M['run']('test',window,'2026-12-02')['status']=='date_outside_account_window'
def bad_rows(key,path):
 status,doc=fake(key,path)
 if path=='/usage':return status,doc
 row=doc['data'][0]
 doc['data']=[row,row,{**row,'id':'gm_OTHER','tip_off':'2026-12-02T01:00:00','away':row['home']}]
 return status,doc
r=M['run']('test',bad_rows,'2026-12-02')
assert r['pageCounts']['duplicateGameId']==2 and r['pageCounts']['invalidIdentity']==1 and r['pageCounts']['invalidKickoff']==1
assert r['distinctCompetitions']==0 and r['pageCounts'].get('identityFields',0)==0
print('PASS account date-window gate and documented ID prefixes, duplicate games, same-team conflict and offset-aware kickoff')

assert M['run']('test',window,'2026-12-02')['quotaChargedCallsMax']==0
def day_rows(key,path):
 status,doc=fake(key,path)
 if path=='/usage':return status,doc
 row=doc['data'][0]
 doc['data']=[{**row,'tip_off':'2026-12-02T20:00:00Z'},
              {**row,'id':'gm_SECOND','home_score':70,'away_score':70},
              {**row,'id':'gm_THIRD','status':'no_result','date':'2026-12-01'},
              {**row,'id':'gm_FOURTH','status':'unexpected'}]
 return status,doc
r=M['run']('test',day_rows,'2026-12-02')
assert r['quotaChargedCallsMax']==1 and r['calls']==2
assert r['bangkokDayCounts']=={'2026-12-03':1,'2026-12-02':3}
assert r['pageCounts']['venueDateMatchesQuery']==3 and r['pageCounts']['venueDateMissingOrMismatch']==1
assert r['pageCounts']['finalScore']==1 and r['pageCounts']['invalidFinalScore']==1 and r['pageCounts']['noResult']==1 and r['pageCounts']['unknownStatus']==1
print('PASS unmetered usage, venue date versus Bangkok date, terminal status and tied-final rejection')

# Public runners can test the code, but cannot run credentialed private probes.
import tempfile,json,os
from unittest.mock import patch
guard=runpy.run_path(str(pathlib.Path(__file__).with_name('basketball-private-context.py')))['private_main_context']
with tempfile.TemporaryDirectory() as tmp:
 p=pathlib.Path(tmp)/'event.json'
 env={'GITHUB_ACTIONS':'true','GITHUB_REF':'refs/heads/main','GITHUB_REPOSITORY':'pirat038038-BOAT/rallybook','GITHUB_EVENT_NAME':'workflow_dispatch','GITHUB_EVENT_PATH':str(p)}
 assert not guard(env,('workflow_dispatch',))
 for repo,expected in [({'full_name':env['GITHUB_REPOSITORY'],'private':True,'visibility':'private'},True),
                       ({'full_name':env['GITHUB_REPOSITORY'],'private':False,'visibility':'public'},False),
                       ({'full_name':env['GITHUB_REPOSITORY'],'private':True,'visibility':'public'},False),
                       ({'full_name':env['GITHUB_REPOSITORY'],'private':'true'},False),
                       ({'full_name':'other/repo','private':True},False),({},False)]:
  p.write_text(json.dumps({'repository':repo}))
  assert guard(env,('workflow_dispatch',))==expected
 p.write_text(json.dumps({'repository':{'full_name':env['GITHUB_REPOSITORY'],'private':True}}))
 assert not guard(dict(env,GITHUB_REF='refs/heads/test'),('workflow_dispatch',))
 assert not guard(dict(env,GITHUB_EVENT_NAME='schedule'),('workflow_dispatch',))
 assert guard(dict(env,GITHUB_EVENT_NAME='schedule'),('schedule',))
 p.write_text(json.dumps({'repository':{'full_name':env['GITHUB_REPOSITORY'],'private':False}}))
 # Execute both entry points with a dummy key. They must stop before network.
 with patch.dict(os.environ,{**env,'BASKETBALLAPI_NET_KEY':'dummy','BALLDONTLIE_FREE_KEY':'dummy'},clear=True),patch('urllib.request.build_opener',side_effect=AssertionError('network called')):
  for script in ('basketballapi-net-connection.py','probe-balldontlie-basketball-free.py'):
   try:runpy.run_path(str(pathlib.Path(__file__).with_name(script)),run_name='__main__')
   except SystemExit as e:assert 'Private main' in str(e)
   else:raise AssertionError('public probe was not blocked')
print('PASS private repository gate, unknown visibility fail-closed and public entry points stop before network')
