import datetime as dt
import gzip
import json
import pathlib
import runpy
import unittest
ROOT=pathlib.Path(__file__).resolve().parents[1]
M=runpy.run_path(str(ROOT/'scripts/basketball-daily-gaps.py'))
class GapTests(unittest.TestCase):
 def test_pending_and_zero(self):
  row=dict(id='m',date='2026-11-30',time='12:00',a='A',b='B',aId='1',bId='2',start='2026-11-30T05:00:00Z',country='US',gender='men',competition='NBA',status='scheduled',standings=[dict(rank=2,points=0,wins=0,draws=0,losses=2),None],prices=[None,2.1],priceInfo={'provider':'Scores24'})
  result=M['gaps'](row)
  self.assertNotIn('score',result)
  self.assertNotIn('winsA',result)
  self.assertNotIn('leaguePointsA',result)
  self.assertIn('rankB',result)
  self.assertIn('priceA',result)
  self.assertNotIn('priceB',result)
  form={'start':row['start'],'ids':['1','2'],'previous':[None,{'rank':4}],'records':[[0,0,0],[2,0,1]]}
  report=M['report']([row],{'m':form},row['date'],row['start'])
  self.assertNotIn('previousRankB',report['fields'])
  self.assertNotIn('winsB',report['fields'])
  self.assertIn('winsB',M['report']([row],{'m':dict(form,ids=['2','1'])},row['date'],row['start'])['fields'])
 def test_priority(self):
  today=dt.date(2026,11,30)
  jobs={k:{'provider':'Scores24'} for k in ['urgent','regular','next']}
  docs={('basketball',today.isoformat()):(None,{'matches':[{'sourceContexts':[{'tableKey':'urgent','teamIds':['1','2']},{'tableKey':'next','teamIds':['1','2'],'tableEligible':False}]}]})}
  result=M['table_priority'](docs,jobs,{},today)
  self.assertEqual(result[0][0],'urgent')
  self.assertEqual(set(k for k,v in result),set(jobs))
 def test_actual_archive(self):
  day='2026-11-30'
  p=ROOT/'dist/sports-daily/basketball'/(day+'.json.gz')
  f=ROOT/'dist/sports-detail/basketball/form'/(day+'.json.gz')
  if not p.exists():self.skipTest('archive absent')
  read=lambda p:json.loads(gzip.decompress(p.read_bytes()))
  rows=read(p)['matches']
  report=M['report'](rows,read(f)['matches'] if f.exists() else {},day,'2026-11-30T22:00:00+07:00')
  self.assertEqual(report['matches'],len(rows))
  self.assertTrue(all(0<v['missing']<=len(rows) for v in report['fields'].values()))
  print('Actual column gaps:',json.dumps({k:v['missing'] for k,v in report['fields'].items()},sort_keys=True))
if __name__=='__main__':unittest.main()
