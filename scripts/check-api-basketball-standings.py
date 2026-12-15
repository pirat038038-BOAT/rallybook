"""Offline API-Basketball standings regression."""
import datetime as dt,pathlib,runpy,tempfile,unittest,copy
ROOT=pathlib.Path(__file__).resolve().parents[1]
S=runpy.run_path(str(ROOT/'scripts/api-basketball-standings.py'))
T=dt.datetime(2026,12,1,7,tzinfo=dt.timezone.utc)
P={'league':'12','season':'2026-2027'}
def row():
 return {'position':1,'stage':'Regular Season','group':{'name':'Eastern','points':None},'team':{'id':137,'name':'Example'},'league':{'id':12,'season':'2026-2027'},'games':{'played':15,'win':{'total':4},'lose':{'total':11}},'points':{'for':1559,'against':1682},'form':'LLLLL'}
class Standings(unittest.TestCase):
 def test_groups_and_values(self):
  a=row();b=copy.deepcopy(a);b['group']['name']='Division'
  tables=S['normalize']([[a],[b]],P)
  self.assertEqual(len(tables),2)
  self.assertEqual(tables[0]['rows'][0]['wins'],4)
  self.assertEqual(tables[0]['rows'][0]['losses'],11)
  self.assertIsNone(tables[0]['rows'][0]['leaguePoints'])
  self.assertEqual(tables[0]['rows'][0]['pointsFor'],1559)
 def test_rankless_verified_record(self):
  a=row();a['position']=None
  b=copy.deepcopy(a);b['team']['id']=138;b['position']=3
  tables=S['normalize']([[a,b]],P)
  self.assertEqual([r['rank'] for r in tables[0]['rows']],[3,None])
  self.assertEqual(tables[0]['rows'][1]['wins'],4)
  self.assertEqual(tables[0]['rows'][1]['losses'],11)
  self.assertEqual(tables[0]['rows'][1]['played'],15)
  for change in ({'played':14},{'played':None},{'played':0},{'win':{'total':True}},{'lose':{'total':None}}):
   bad=copy.deepcopy(a);bad['games'].update(change)
   self.assertEqual(S['normalize']([[bad]],P),[])
  for value in (True,-1,1.5,'2'):
   self.assertEqual(S['normalize']([[dict(a,position=value)]],P),[])
  with tempfile.TemporaryDirectory() as tmp:
   d=pathlib.Path(tmp)
   self.assertEqual(S['store'](d,P,[[a,b]],T)['rows'],2)
   doc=S['M']['read'](S['path'](d,'12','2026-2027'),{})
   self.assertTrue(doc['sourceOnly'])
   self.assertIsNone(doc['tables'][0]['rows'][1]['rank'])
 def test_fixture_standings_projection(self):
  with tempfile.TemporaryDirectory() as tmp:
   d=pathlib.Path(tmp);a=row();b=copy.deepcopy(a);b['team']={'id':138,'name':'Other'};b['position']=None
   S['store'](d,P,[[a,b]],T)
   fixture={'provider':'API-Basketball','source':S['SOURCE'],'leagueId':'12','season':'2026-2027','aId':137,'bId':138,'a':'Example','b':'Other'}
   before=copy.deepcopy(fixture)
   result=S['project_fixture_standings'](d,fixture,T)
   self.assertEqual([r['rank'] for r in result],[1,None])
   self.assertEqual(result[1]['winPct'],26.67)
   self.assertEqual(result[0]['checkedAt'],T.isoformat())
   self.assertEqual(fixture,before)
   for change in ({'leagueId':'14'},{'season':'2025-2026'},{'provider':'ESPN'},{'aId':138}):
    self.assertEqual(S['project_fixture_standings'](d,{**fixture,**change},T),[None,None])
   self.assertIsNone(S['project_fixture_standings'](d,{**fixture,'a':'Wrong'},T)[0])
   self.assertEqual(S['project_fixture_standings'](d,fixture,T-dt.timedelta(minutes=1)),[None,None])
   self.assertEqual(S['project_fixture_standings'](d,fixture,T+dt.timedelta(days=8)),[None,None])
   c=copy.deepcopy(a);c['group']['name']='Division'
   S['store'](d,P,[[a,b,c]],T)
   shared=S['project_fixture_standings'](d,fixture,T)
   self.assertEqual(shared[0]['rank'],1)
   self.assertEqual(shared[0]['group'],'Eastern')
   self.assertEqual(shared[1]['wins'],4)
   # Both teams occur in two shared tables: the scope is ambiguous.
   e=copy.deepcopy(b);e['group']['name']='Division'
   S['store'](d,P,[[a,b,c,e]],T)
   self.assertEqual(S['project_fixture_standings'](d,fixture,T),[None,None])
   # Name disagreement must not authorize a shared-table narrowing.
   self.assertEqual(S['project_fixture_standings'](d,{**fixture,'b':'Wrong'},T),[None,None])
   # No modification to the fixture, or fabricated historical rank.
   self.assertEqual(fixture,before)
   self.assertEqual(shared[0]['basis'],'latest_source_only_table_not_at_kickoff')
 def test_historical_standings_observations(self):
  with tempfile.TemporaryDirectory() as tmp:
   d=pathlib.Path(tmp);a=row();b=copy.deepcopy(a);b['team']={'id':138,'name':'Other'};b['position']=2
   self.assertEqual(S['store'](d,P,[[a,b]],T)['status'],'ok')
   fixture={'provider':'API-Basketball','source':S['SOURCE'],'leagueId':'12','season':'2026-2027','aId':137,'bId':138,'a':'Example','b':'Other','status':'completed','start':(T+dt.timedelta(hours=2)).isoformat()}
   historical=S['historical_fixture_standings']
   later=T+dt.timedelta(hours=6)
   changed=copy.deepcopy(a);changed['position']=3
   self.assertEqual(S['store'](d,P,[[changed,b]],later)['status'],'ok')
   self.assertEqual([v['rank'] for v in historical(d,fixture,later)],[1,2])
   self.assertEqual(historical(d,fixture,later)[0]['checkedAt'],T.isoformat())
   self.assertEqual(historical(d,fixture,later)[0]['basis'],'observed_native_standings_before_kickoff')
   self.assertEqual(S['project_fixture_standings'](d,fixture,later)[0]['rank'],3)
   for change in ({'start':T.isoformat()},{'start':(T+dt.timedelta(days=2)).isoformat()},{'status':'scheduled'},{'sourceConflicts':True},{'season':'2025-2026'}):
    self.assertEqual(historical(d,{**fixture,**change},T+dt.timedelta(days=3)),[None,None])
   self.assertIsNone(historical(d,{**fixture,'a':'Wrong'},later)[0])
   self.assertEqual(len(list((d/'basketball-api'/'standings-history').rglob('*.json.gz'))),2)
   # Two contradictory tables with one observation time are not ranked.
   S['store'](d,P,[[dict(changed,position=4),b]],later)
   self.assertEqual(historical(d,{**fixture,'start':(later+dt.timedelta(hours=1)).isoformat()},later+dt.timedelta(hours=2)),[None,None])
 def test_historical_missing_reason_diagnostics(self):
  with tempfile.TemporaryDirectory() as tmp:
   d=pathlib.Path(tmp);a=row();b=copy.deepcopy(a);b['team']={'id':138,'name':'Other'};b['position']=2
   f={'provider':'API-Basketball','source':S['SOURCE'],'leagueId':'12','season':'2026-2027','aId':137,'bId':138,'a':'Example','b':'Other','status':'completed','start':(T+dt.timedelta(hours=2)).isoformat()}
   later=T+dt.timedelta(hours=6)
   def reason(fixture):
    diagnostic={}
    S['historical_fixture_standings'](d,fixture,later,{},diagnostic)
    return diagnostic['reason']
   self.assertEqual(reason(f),'no_retained_table')
   self.assertEqual(reason({**f,'status':'scheduled'}),'invalid_fixture')
   S['store'](d,P,[[a,b]],T)
   self.assertEqual(reason(f),'both_ranked')
   self.assertEqual(reason({**f,'a':'Wrong'}),'one_ranked')
   self.assertEqual(reason({**f,'a':'Wrong','b':'Wrong'}),'no_unambiguous_ranked_team')
   self.assertEqual(reason({**f,'start':T.isoformat()}),'no_successful_pre_kickoff_table_within_24h')
 def test_missing_game_ids_do_not_schedule_fetch(self):
  with tempfile.TemporaryDirectory() as tmp:
   d=pathlib.Path(tmp)
   self.assertIsNone(S['choose'](d,[{'league':{'id':12,'season':'2026-2027'}}],T))
 def test_duplicate_cached_scope_projection(self):
  with tempfile.TemporaryDirectory() as tmp:
   d=pathlib.Path(tmp);a=row();b=copy.deepcopy(a);b['team']={'id':138,'name':'Other'};b['position']=2
   S['store'](d,P,[[a,b]],T)
   fixture={'provider':'API-Basketball','source':S['SOURCE'],'leagueId':'12','season':'2026-2027','aId':137,'bId':138,'a':'Example','b':'Other'}
   p=S['path'](d,'12','2026-2027');doc=S['M']['read'](p,{})
   original=copy.deepcopy(doc)
   table=doc['tables'][0];other=copy.deepcopy(table)
   table['rows']=table['rows'][:1];other['rows']=other['rows'][1:]
   doc['tables'].append(other)
   S['M']['save'](p,doc)
   before=p.read_bytes()
   self.assertEqual(S['project_fixture_standings'](d,fixture,T),[None,None])
   self.assertEqual(p.read_bytes(),before)
   S['M']['save'](p,original)
   self.assertEqual([v['rank'] for v in S['project_fixture_standings'](d,fixture,T)],[1,2])
 def test_batch_projection_cache(self):
  from unittest.mock import patch
  with tempfile.TemporaryDirectory() as tmp:
   d=pathlib.Path(tmp);a=row();b=copy.deepcopy(a);b['team']={'id':138,'name':'Other'}
   S['store'](d,P,[[a,b]],T)
   fixture={'provider':'API-Basketball','source':S['SOURCE'],'leagueId':'12','season':'2026-2027','aId':137,'bId':138,'a':'Example','b':'Other'}
   project=S['project_fixture_standings'];expected=project(d,fixture,T)
   before=S['path'](d,'12','2026-2027').read_bytes()
   actual=S['T']['scoped_cache'];cache={}
   with patch.dict(S['T'],{'scoped_cache':lambda *args:actual(*args)}) :
    # Count the actual cache reads with a wrapper, including missing scopes.
    calls=[]
    def read(*args):
     calls.append(args[0]);return actual(*args)
    with patch.dict(S['T'],{'scoped_cache':read}):
     for _ in range(50):self.assertEqual(project(d,fixture,T,cache),expected)
     for _ in range(10):self.assertEqual(project(d,{**fixture,'leagueId':'14'},T,cache),[None,None])
     self.assertEqual(len(calls),2)
     self.assertIsNone(project(d,{**fixture,'a':'Wrong'},T,cache)[0])
     self.assertEqual(len(calls),2)
   self.assertEqual(S['path'](d,'12','2026-2027').read_bytes(),before)
   self.assertEqual(project(d,fixture,T+dt.timedelta(days=8),{}),[None,None])
 def test_rejections(self):
  a=row()
  self.assertEqual(S['normalize']([[a,a]],P),[])
  for field,value in [('position',True),('stage',None),('group',{}),('league',{'id':13,'season':'2026-2027'}),('games',{'played':15,'win':{'total':3},'lose':{'total':11}})]:
   self.assertEqual(S['normalize']([[dict(a,**{field:value})]],P),[])
  self.assertEqual(S['normalize']([a],P),[])
 def test_corrupt_cache_recovery(self):
  with tempfile.TemporaryDirectory() as tmp:
   d=pathlib.Path(tmp);games=[{'id':1,'league':{'id':12,'season':'2026-2027'}}]
   S['store'](d,P,[[row()]],T)
   p=S['path'](d,'12','2026-2027');p.write_bytes(b'bad gzip')
   self.assertEqual(S['choose'](d,games,T),P)
   S['M']['save'](p,{'provider':'API-Basketball','leagueId':'12','season':'2026-2027','sourceOnly':True,'attemptedAt':T.isoformat(),'tables':[{'stage':'Regular','group':'East','rows':None}]})
   self.assertEqual(S['choose'](d,games,T),P)
   self.assertEqual(S['store'](d,P,[[row()]],T)['rows'],1)
   old=p.read_bytes()
   self.assertEqual(S['store'](d,P,[],T-dt.timedelta(minutes=1))['status'],'newer_cache_retained')
   self.assertEqual(p.read_bytes(),old)
 def test_cache_and_priority(self):
  games=[{'id':1,'league':{'id':12,'season':'2026-2027'}},{'id':2,'league':{'id':14,'season':2027}}]
  with tempfile.TemporaryDirectory() as tmp:
   d=pathlib.Path(tmp)
   self.assertEqual(S['choose'](d,games,T),P)
   self.assertEqual(S['store'](d,P,[[row()]],T)['rows'],1)
   self.assertEqual(S['choose'](d,games,T),{'league':'14','season':'2027'})
   self.assertEqual(S['choose'](d,games[:1],T+dt.timedelta(hours=6)),P)
   self.assertEqual(S['store'](d,P,[],T+dt.timedelta(hours=7),denied=True)['retainedTables'],1)
   self.assertIsNone(S['choose'](d,games[:1],T+dt.timedelta(days=1)))
   doc=S['M']['read'](S['path'](d,'12','2026-2027'),{})
   self.assertEqual(doc['checkedAt'],T.isoformat())
   self.assertEqual(doc['status'],'plan_restricted')
 def test_standings_gap_priority(self):
  with tempfile.TemporaryDirectory() as tmp:
   d=pathlib.Path(tmp)
   a=row();b=copy.deepcopy(a);b['team']={'id':138,'name':'Other'};b['position']=2
   S['store'](d,P,[[a,b]],T)
   q={'league':'14','season':'2026-2027'}
   c=copy.deepcopy(a);c['league']['id']=14;c['position']=None
   e=copy.deepcopy(b);e['league']['id']=14;e['position']=None
   S['store'](d,q,[[c,e]],T)
   def game(i,lid):
    return {'id':i,'league':{'id':lid,'season':'2026-2027'},'teams':{'home':{'id':137,'name':'Example'},'away':{'id':138,'name':'Other'}}}
   games=[game(i,12) for i in range(1,6)]+[game(6,14)]
   before={p:p.read_bytes() for p in d.rglob('*.json.gz')}
   self.assertEqual(S['choose'](d,games,T+dt.timedelta(hours=6)),q)
   self.assertIsNone(S['choose'](d,games,T+dt.timedelta(hours=5)))
   self.assertEqual({p:p.read_bytes() for p in d.rglob('*.json.gz')},before)
   # Duplicate IDs do not increase missing-cell priority.
   self.assertEqual(S['choose'](d,games+[game(6,14)],T+dt.timedelta(hours=6)),P)
 def test_scope_gap_weights_and_global_duplicate_ids(self):
  with tempfile.TemporaryDirectory() as tmp:
   d=pathlib.Path(tmp);q={'league':'14','season':'2026-2027'}
   a=row();b=copy.deepcopy(a);b['team']={'id':138,'name':'Other'}
   # Scope 12 lacks ranks; scope 14 lacks coherent season records.
   a['position']=None;b['position']=None
   S['store'](d,P,[[a,b]],T)
   c=row();e=copy.deepcopy(c);e['team']={'id':138,'name':'Other'}
   for v in (c,e):v['league']['id']=14;v['games']={}
   S['store'](d,q,[[c,e]],T)
   def game(i,lid):
    return {'id':i,'league':{'id':lid,'season':'2026-2027'},'teams':{'home':{'id':137,'name':'Example'},'away':{'id':138,'name':'Other'}}}
   games=[game(1,12),game(2,12),game(3,14)]
   later=T+dt.timedelta(hours=6)
   self.assertEqual(S['choose'](d,games,later),q)
   self.assertEqual(S['choose'](d,games+[game(3,12)],later),P)
   self.assertEqual(S['choose'](d,games+[{'id':3}],later),P)
   self.assertIsNone(S['choose'](d,[game(3,12),game(3,14)],later))
   self.assertIsNone(S['choose'](d,games,T+dt.timedelta(hours=5)))
 def test_partial_retention(self):
  a=row();b=copy.deepcopy(a);b['team']={'id':138,'name':'Other'};b['position']=2
  games=[{'id':1,'league':{'id':12,'season':'2026-2027'}}]
  with tempfile.TemporaryDirectory() as tmp:
   d=pathlib.Path(tmp);p=S['path'](d,'12','2026-2027')
   S['store'](d,P,[[a,b]],T)
   original=S['M']['read'](p,{})
   for i,rows in enumerate(([[a]],[[a],[dict(b,group={'name':'Other Group'}),dict(b,group={'name':'Other Group'})]],[[a,dict(b,position=None)]],[[a,dict(b,games={})]],[[a,b],None]),1):
    stamp=T+dt.timedelta(hours=6*i)
    self.assertEqual(S['store'](d,P,rows,stamp)['status'],'partial_retained')
    saved=S['M']['read'](p,{})
    self.assertEqual(saved['tables'],original['tables'])
    self.assertEqual(saved['checkedAt'],original['checkedAt'])
    self.assertEqual(saved['attemptedAt'],stamp.isoformat())
   self.assertIsNone(S['choose'](d,games,stamp+dt.timedelta(hours=23)))
   self.assertEqual(S['choose'](d,games,stamp+dt.timedelta(days=1)),P)
   c=copy.deepcopy(b);c['position']=3;c['team']={'id':139,'name':'Third'}
   later=stamp+dt.timedelta(days=1)
   self.assertEqual(S['store'](d,P,[[a,b,c]],later)['status'],'ok')
   saved=S['M']['read'](p,{})
   self.assertEqual(saved['checkedAt'],later.isoformat())
   self.assertEqual(len(saved['tables'][0]['rows']),3)
  with tempfile.TemporaryDirectory() as tmp:
   d=pathlib.Path(tmp);p=S['path'](d,'12','2026-2027')
   self.assertEqual(S['store'](d,P,[[a,dict(b,position=True)]],T)['status'],'partial')
   self.assertEqual(len(S['M']['read'](p,{})['tables'][0]['rows']),1)
   self.assertEqual(S['choose'](d,games,T+dt.timedelta(days=1)),P)
if __name__=='__main__':unittest.main(verbosity=2)
