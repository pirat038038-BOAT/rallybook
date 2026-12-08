"""Offline team directory checks: no real API calls."""
import datetime as dt,pathlib,runpy,tempfile,unittest
ROOT=pathlib.Path(__file__).resolve().parents[1]
T=runpy.run_path(str(ROOT/'scripts/api-basketball-team-directory.py'))
NOW=dt.datetime(2026,12,1,7,tzinfo=dt.timezone.utc)
P={'league':'12','season':'2026-2027'}
class Directory(unittest.TestCase):
 def test_scope(self):
  self.assertTrue(T['valid_scope']('12','2026-2027'))
  self.assertTrue(T['valid_scope']('12','2027'))
  for lid,s in [('0','2027'),('../2','2027'),('12','../2027'),('12',2027),('12',None)]:
   self.assertFalse(T['valid_scope'](lid,s))
 def test_selection_and_cooldown(self):
  g={'league':{'id':12,'season':'2026-2027'}}
  other={'league':{'id':14,'season':2027}}
  with tempfile.TemporaryDirectory() as tmp:
   d=pathlib.Path(tmp)
   self.assertEqual(T['choose'](d,[g,g,other],NOW),P)
   T['store'](d,P,[],NOW,denied=True)
   self.assertEqual(T['choose'](d,[g,g,other],NOW),{'league':'14','season':'2027'})
   self.assertEqual(T['choose'](d,[g],NOW+dt.timedelta(days=7)),P)
 def test_corrupt_cache_recovery(self):
  with tempfile.TemporaryDirectory() as tmp:
   d=pathlib.Path(tmp);g={'league':{'id':12,'season':'2026-2027'}}
   T['store'](d,P,[{'id':1,'name':'Example'}],NOW)
   p=T['path'](d,'12','2026-2027');p.write_bytes(b'bad gzip')
   self.assertEqual(T['choose'](d,[g],NOW),P)
   T['M']['save'](p,{'provider':'API-Basketball','leagueId':'12','season':'2026-2027','sourceOnly':True,'attemptedAt':NOW.isoformat(),'teams':None})
   self.assertEqual(T['choose'](d,[g],NOW),P)
   self.assertEqual(T['store'](d,P,[{'id':1,'name':'Example'}],NOW)['normalized'],1)
   old=p.read_bytes()
   self.assertEqual(T['store'](d,P,[],NOW-dt.timedelta(minutes=1))['status'],'newer_cache_retained')
   self.assertEqual(p.read_bytes(),old)
 def test_data_retention(self):
  row={'id':1,'name':'Example','national':False,'country':{'name':'USA','code':'US'},'logo':'https://example.org/logo.png'}
  with tempfile.TemporaryDirectory() as tmp:
   d=pathlib.Path(tmp)
   self.assertEqual(T['store'](d,P,[row],NOW)['normalized'],1)
   doc=T['M']['read'](T['path'](d,'12','2026-2027'),{})
   self.assertEqual(doc['teams'][0]['teamId'],'1')
   self.assertEqual(doc['teams'][0]['national'],False)
   self.assertNotIn('logo',str(doc))
   self.assertEqual(T['store'](d,P,[row,row,{'id':True,'name':'bad'}],NOW+dt.timedelta(days=1))['normalized'],0)
   retained=T['M']['read'](T['path'](d,'12','2026-2027'),{})
   self.assertEqual(retained['teams'],doc['teams'])
   self.assertEqual(retained['checkedAt'],doc['checkedAt'])
 def test_partial_directory_retention(self):
  g={'league':{'id':12,'season':'2026-2027'}}
  rows=[{'id':1,'name':'Alpha'},{'id':2,'name':'Beta'}]
  with tempfile.TemporaryDirectory() as tmp:
   d=pathlib.Path(tmp);p=T['path'](d,'12','2026-2027')
   T['store'](d,P,rows,NOW)
   prior=T['M']['read'](p,{})
   t=NOW+dt.timedelta(days=7)
   result=T['store'](d,P,[rows[0],{'id':True,'name':'Invalid'}],t)
   self.assertEqual(result['status'],'partial_retained')
   current=T['M']['read'](p,{})
   self.assertEqual(current['teams'],prior['teams'])
   self.assertEqual(current['checkedAt'],prior['checkedAt'])
   self.assertEqual(current['attemptedAt'],t.isoformat())
   self.assertIsNone(T['choose'](d,[g],t+dt.timedelta(hours=23)))
   self.assertEqual(T['choose'](d,[g],t+dt.timedelta(days=1)),P)
   t+=dt.timedelta(days=1)
   self.assertEqual(T['store'](d,P,[rows[0]],t)['status'],'partial_retained')
   self.assertEqual(T['M']['read'](p,{})['checkedAt'],prior['checkedAt'])
   t+=dt.timedelta(days=1)
   self.assertEqual(T['store'](d,P,rows+[{'id':3,'name':'Gamma'}],t)['status'],'ok')
   self.assertEqual(len(T['M']['read'](p,{})['teams']),3)
   self.assertEqual(T['M']['read'](p,{})['checkedAt'],t.isoformat())
  with tempfile.TemporaryDirectory() as tmp:
   d=pathlib.Path(tmp);p=T['path'](d,'12','2026-2027')
   self.assertEqual(T['store'](d,P,[rows[0],{'id':False,'name':'Bad'}],NOW)['status'],'partial')
   self.assertEqual(len(T['M']['read'](p,{})['teams']),1)
   self.assertEqual(T['choose'](d,[g],NOW+dt.timedelta(days=1)),P)
if __name__=='__main__':unittest.main(verbosity=2)
