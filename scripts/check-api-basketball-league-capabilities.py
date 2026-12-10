"""Offline contract for league coverage; no API calls or credentials."""
import datetime as dt,pathlib,runpy,tempfile,unittest,copy
ROOT=pathlib.Path(__file__).resolve().parents[1]
L=runpy.run_path(str(ROOT/'scripts/api-basketball-league-capabilities.py'))
T=dt.datetime(2026,12,1,7,tzinfo=dt.timezone.utc)
def league():
 return {'id':12,'name':'NBA','type':'League','logo':'https://example.org/logo.png','country':{'name':'USA','code':'US','flag':'https://example.org/flag.png'},'seasons':[{'season':'2026-2027','start':'2026-10-01','end':'2027-06-01','coverage':{'games':{'statistics':{'teams':True,'players':False}},'standings':True,'players':True,'odds':False}},{'season':2024,'coverage':{'odds':True}}]}
class Catalogue(unittest.TestCase):
 def test_coverage(self):
  d=L['normalize']([league()],T)
  self.assertFalse(d['coverageIsEntitlement'])
  self.assertEqual(d['seasonCount'],2)
  self.assertEqual(d['leagues'][0]['seasons'][0]['coverage'],{'standings':True,'players':True,'odds':False,'teamStatistics':True,'playerStatistics':False})
  self.assertIsNone(d['leagues'][0]['seasons'][1]['coverage']['standings'])
  self.assertNotIn('logo',str(d));self.assertNotIn('flag',str(d))
 def test_duplicate_and_malformed(self):
  g=league()
  self.assertEqual(L['normalize']([g,g,None,{'id':True,'name':'Bad'}],T)['leagues'],[])
  g['seasons'] += [copy.deepcopy(g['seasons'][0]),{'season':'x'},{'season':2025,'start':'2025-12-31','end':'2025-01-01'}]
  self.assertEqual(L['normalize']([g],T)['seasonCount'],1)
 def test_corrupt_and_wrong_schema_cache(self):
  with tempfile.TemporaryDirectory() as tmp:
   p=pathlib.Path(tmp);L['publish'](p,[league()],T)
   path=L['path'](p);path.write_bytes(b'invalid gzip')
   self.assertTrue(L['due'](p,T));self.assertEqual(L['coverage'](p,'12','2026-2027',T),{})
   L['M']['save'](path,{'provider':'API-Basketball','checkedAt':T.isoformat(),'leagues':[None]})
   self.assertTrue(L['due'](p,T));self.assertEqual(L['coverage'](p,'12','2026-2027',T),{})
   self.assertTrue(L['publish'](p,[league()],T)['saved'])
   self.assertFalse(L['publish'](p,[league()],T-dt.timedelta(minutes=1))['saved'])
 def test_cache(self):
  with tempfile.TemporaryDirectory() as tmp:
   p=pathlib.Path(tmp)
   self.assertTrue(L['due'](p,T))
   self.assertTrue(L['publish'](p,[league()],T)['saved'])
   self.assertFalse(L['due'](p,T+dt.timedelta(days=6)))
   self.assertTrue(L['due'](p,T+dt.timedelta(days=7)))
   self.assertEqual(L['coverage'](p,'12','2026-2027',T)['odds'],False)
   self.assertEqual(L['coverage'](p,'12','2024',T)['odds'],True)
   self.assertEqual(L['coverage'](p,'12','2025',T),{})
   self.assertEqual(L['coverage'](p,'12','2026-2027',T+dt.timedelta(days=8)),{})
   self.assertFalse(L['publish'](p,[],T)['saved'])
   self.assertFalse(L['due'](p,T))
 def test_partial_catalogue_retention(self):
  with tempfile.TemporaryDirectory() as tmp:
   p=pathlib.Path(tmp);a=league();b=copy.deepcopy(a);b['id']=14;b['name']='Other League'
   self.assertTrue(L['publish'](p,[a,b],T)['saved'])
   original=L['path'](p).read_bytes();later=T+dt.timedelta(days=7)
   for rows in ([a],[a,dict(b,seasons=[])],[a,dict(b,seasons=b['seasons'][:1])]):
    result=L['publish'](p,rows,later)
    self.assertFalse(result['saved']);self.assertTrue(result['priorCatalogueRetained'])
    self.assertEqual(L['path'](p).read_bytes(),original)
   c=copy.deepcopy(b);c['seasons'][0]['coverage']['odds']=None
   self.assertFalse(L['publish'](p,[a,c],later)['saved'])
   self.assertTrue(L['due'](p,later))
   c=copy.deepcopy(b);c['seasons'][0]['coverage']['odds']=True
   self.assertTrue(L['publish'](p,[a,c],later)['saved'])
   self.assertTrue(L['coverage'](p,'14','2026-2027',later)['odds'])
   self.assertEqual(L['catalogue'](p)['checkedAt'],later.isoformat())
   bad=L['catalogue'](p);bad['leagues'].append(copy.deepcopy(bad['leagues'][0]))
   L['M']['save'](L['path'](p),bad)
   self.assertEqual(L['catalogue'](p),{})
   self.assertTrue(L['due'](p,later))
 def test_observed_scope_coverage(self):
  with tempfile.TemporaryDirectory() as tmp:
   p=pathlib.Path(tmp);day='2026-12-01';source=L['SOURCE']
   L['publish'](p,[league()],T)
   r={'sourceMatchId':'1','id':'api-basketball-1','leagueId':'12','season':'2026-2027','date':day,'provider':'API-Basketball','source':source,'checkedAt':T.isoformat()}
   other={**r,'sourceMatchId':'2','id':'api-basketball-2','leagueId':'99'}
   bad={**r,'sourceMatchId':'3','id':'wrong'}
   board={'sport':'basketball','date':day,'provider':'API-Basketball','source':source,'sourceOnly':True,'checkedAt':T.isoformat(),'matches':[r,other,bad]}
   bp=p/'basketball-api'/(day+'.json.gz');L['M']['save'](bp,board);before=bp.read_bytes()
   report=L['observed_scope_coverage'](p,T,[day,'2026-12-02'])
   self.assertEqual((report['measuredDays'],report['observedFixtureDateRows'],report['invalidRows'],report['observedScopes'],report['matchedScopes'],report['unmatchedScopes']),(1,2,1,2,1,1))
   self.assertEqual(report['scopes'][0]['standings'],True);self.assertEqual(report['scopes'][0]['odds'],False)
   self.assertIsNone(report['scopes'][1]['standings'])
   stale=L['observed_scope_coverage'](p,T+dt.timedelta(days=8),[day])
   self.assertIsNone(stale['matchedScopes']);self.assertEqual(stale['observedScopes'],2)
   self.assertIsNone(L['observed_scope_coverage'](p,T,['2026-12-02'])['observedScopes'])
   self.assertEqual(bp.read_bytes(),before)
if __name__=='__main__':unittest.main(verbosity=2)
