"""Offline free endpoint allowlist and credential-free reporting regression."""
import datetime as dt,pathlib,runpy,unittest,json
ROOT=pathlib.Path(__file__).resolve().parents[1]
P=runpy.run_path(str(ROOT/'scripts/probe-balldontlie-basketball-free.py'))
NOW=dt.datetime(2026,12,1,9,tzinfo=dt.timezone.utc)
class Probe(unittest.TestCase):
 def test_scheduled_rotation(self):
  for hour,scope in [(0,'nba'),(6,'wnba'),(12,'ncaab'),(18,'ncaaw')]:
   self.assertEqual(P['select_scope']('schedule','',NOW.replace(hour=hour)),scope)
  self.assertEqual(P['select_scope']('workflow_dispatch','nba',NOW),'nba')
  with self.assertRaises(P['Stop']):P['select_scope']('pull_request','nba',NOW)
 def test_free_scopes(self):
  for scope in ('nba','wnba','ncaab','ncaaw'):
   paths=[x[1] for x in P['plan'](scope,NOW)]
   self.assertEqual(len(paths),3)
   self.assertFalse(any('/odds' in p or '/stats' in p or '/active' in p for p in paths))
   self.assertEqual(paths[-1].split('/')[-1],'games' if scope in ('nba','wnba') else 'conferences')
 def test_conference_and_budget(self):
  calls=[];delays=[]
  def fake(path,params,key):
   calls.append((path,params));self.assertEqual(key,'private-test')
   if path.endswith('/conferences'):return {'data':[{'id':7,'name':'private name'}]}
   if path.endswith('/standings'):
    self.assertEqual(params,{'conference_id':7,'season':2026})
    return {'data':[{'team':{'id':2},'wins':8,'losses':2}]}
   return {'data':[{'id':3,'name':'private name'}],'meta':{'next_cursor':5}}
  result=P['probe']('ncaab','private-test',NOW,fake,delays.append)
  self.assertEqual(result['requests'],4)
  self.assertEqual(delays,[16]*3)
  self.assertEqual(result['endpoints']['standings']['withWinLoss'],1)
  self.assertTrue(result['endpoints']['players']['nextPage'])
  self.assertNotIn('private',json.dumps(result).replace('private_probe',''))
 def test_fail_closed(self):
  calls=[]
  def denied(*args):
   calls.append(args);raise P['Stop']('unauthorized_or_tier_restricted')
  r=P['probe']('nba','secret',NOW,denied,lambda n:None)
  self.assertEqual(r['requests'],1);self.assertEqual(r['status'],'stopped')
  self.assertEqual(len(calls),1)
  r=P['probe']('nba','',NOW,denied,lambda n:None)
  self.assertEqual(r['status'],'missing_secret');self.assertEqual(r['requests'],0)
if __name__=='__main__':unittest.main(verbosity=2)
