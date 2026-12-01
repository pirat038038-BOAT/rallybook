"""Offline source-board and spare request policy tests."""
import datetime as dt,pathlib,runpy,unittest,tempfile,copy
ROOT=pathlib.Path(__file__).resolve().parents[1]
B=runpy.run_path(str(ROOT/'scripts/api-basketball-source-board.py'))
G=runpy.run_path(str(ROOT/'scripts/check-api-basketball-games-recovery.py'))
DAY=G['DAY'];STAMP=G['STAMP']
class SourceBoard(unittest.TestCase):
 def test_unmatched_retained(self):
  g=G['game']();g['venue']='Arena';g['week']='4';g['league']['type']='Cup'
  extra=copy.deepcopy(g);extra['id']=20;extra['teams']['home']['name']='Gamma'
  doc=B['snapshot']([g,extra],G['board']()['matches'],DAY,STAMP)
  self.assertEqual(len(doc['matches']),2)
  self.assertEqual(doc['counts']['matched'],1)
  self.assertEqual(doc['matches'][0]['score'],[80,60])
  self.assertEqual(doc['matches'][0]['periodScores'],[[20]*4,[15]*4])
  self.assertEqual(doc['matches'][0]['venue'],'Arena')
  self.assertEqual(doc['matches'][1]['canonicalId'],None)
  self.assertTrue(doc['sourceOnly'])
 def test_reject_and_status(self):
  g=G['game']();wrong=copy.deepcopy(g);wrong['id']=11;wrong['timestamp']=1
  other=copy.deepcopy(g);other['id']=12;other['date']='2026-12-02T00:00:00+07:00'
  doc=B['snapshot']([g,g,wrong,other,{},None],[],DAY,STAMP)
  self.assertEqual(doc['matches'],[])
  self.assertEqual(doc['counts']['duplicateSourceId'],2)
  self.assertEqual(doc['counts']['timestampConflict'],1)
  self.assertEqual(doc['counts']['wrongDate'],1)
  g['status']['short']='NS';doc=B['snapshot']([g],[],DAY,STAMP)
  self.assertIsNone(doc['matches'][0]['score'])
  self.assertIsNone(doc['matches'][0]['periodScores'])
 def test_persist_and_retain(self):
  with tempfile.TemporaryDirectory() as tmp:
   d=pathlib.Path(tmp);p=d/'sports-daily'/'basketball'/(DAY+'.json.gz')
   B['M']['save'](p,G['board']())
   out=B['publish'](d,[G['game']()],DAY,STAMP)
   self.assertEqual(out['normalized'],1);self.assertEqual(out['gameRecovery']['periodScores'],1)
   path=d/'basketball-api'/(DAY+'.json.gz');old=path.read_bytes()
   self.assertFalse(B['publish'](d,[],DAY,STAMP)['saved'])
   self.assertEqual(path.read_bytes(),old)
   self.assertEqual(len(B['M']['read'](p,{})['matches']),1)
 def test_rotation(self):
  local=dt.datetime.fromisoformat(DAY+'T10:00:00+07:00')
  self.assertEqual(B['secondary_date'](DAY,local),'2026-12-02')
  self.assertEqual(B['secondary_date']('2026-12-02',local),DAY)
  self.assertEqual(B['secondary_date'](DAY,local.replace(hour=12)),'2026-11-30')
  self.assertEqual(B['secondary_date'](DAY,local.replace(hour=23)),'2026-12-08')
if __name__=='__main__':unittest.main(verbosity=2)
