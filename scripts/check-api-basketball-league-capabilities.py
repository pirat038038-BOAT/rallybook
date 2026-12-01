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
 def test_failed_refresh_preserves_verified_catalogue(self):
  with tempfile.TemporaryDirectory() as tmp:
   p=pathlib.Path(tmp)
   L['publish'](p,[league()],T)
   later=T+dt.timedelta(days=8)
   self.assertTrue(L['due'](p,later))
   self.assertFalse(L['publish'](p,[],later)['saved'])
   doc=L['M']['read'](L['path'](p),{})
   self.assertEqual(doc['checkedAt'],T.isoformat())
   self.assertEqual(doc['attemptStatus'],'empty')
   self.assertEqual(len(doc['leagues']),1)
   self.assertEqual(L['coverage'](p,'12','2024',later),{})
   self.assertFalse(L['due'](p,later+dt.timedelta(hours=23)))
   self.assertTrue(L['due'](p,later+dt.timedelta(hours=24)))
 def test_first_attempt_denied_or_failed(self):
  with tempfile.TemporaryDirectory() as tmp:
   p=pathlib.Path(tmp)
   self.assertFalse(L['record_failure'](p,T,'reserved_limit'))
   self.assertTrue(L['due'](p,T))
   for reason,hours in L['RETRY_HOURS'].items():
    self.assertTrue(L['record_failure'](p,T,reason))
    self.assertFalse(L['due'](p,T+dt.timedelta(minutes=hours*60-1)))
    self.assertTrue(L['due'](p,T+dt.timedelta(hours=hours)))
    self.assertEqual(L['coverage'](p,'12','2024',T),{})
   self.assertTrue(L['publish'](p,[league()],T)['saved'])
   doc=L['M']['read'](L['path'](p),{})
   self.assertEqual(doc['attemptStatus'],'ok')
   self.assertEqual(doc['checkedAt'],T.isoformat())
if __name__=='__main__':unittest.main(verbosity=2)
