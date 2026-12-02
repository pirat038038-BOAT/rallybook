import pathlib,runpy
M=runpy.run_path(str(pathlib.Path(__file__).with_name('basketballapi-net-connection.py')))
calls=[]
def fake(key,path):
 calls.append(path)
 if path=='/usage':return 'ok',{'data':{'plan':'Free key','limits':{'per_day':100,'per_minute':10},'remaining':50,'key':'never-print'}}
 return 'ok',{'meta':{'plan':'Free key','total':60,'next_cursor':'private-cursor'},'data':[{'id':'private-id','home':{'id':'h','name':'private-home'},'away':{'id':'a','name':'private-away'},'competition':{'id':'c','name':'private-league'},'tip_off':'2026-12-02T01:00:00Z','status':'final','home_score':80,'away_score':70}]}
r=M['run']('test-secret',fake,'2026-12-02')
assert r['status']=='ok' and r['calls']==2 and r['pageCounts']['finalScore']==1 and r['hasMore']
assert r['reportedTotal']==60 and len(calls)==2 and 'private' not in str(r) and 'secret' not in str(r) and 'never-print' not in str(r)
assert M['run']('',fake)['status']=='missing_secret'
calls.clear()
def denied(key,path):
 calls.append(path)
 return 'ok',{'data':{'plan':'Live','limits':{'per_day':10000,'per_minute':60},'remaining':100}}
assert M['run']('test',denied)['status']=='free_plan_unconfirmed' and calls==['/usage']
assert M['run']('test',lambda *args:('unauthorized',None))['status']=='unauthorized'
print('PASS manual free-plan validation, bounded calls, aggregate-only results, no secret leakage')
