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
if __name__=='__main__':unittest.main(verbosity=2)
