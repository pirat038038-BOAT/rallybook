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
 def test_exact_source_recovery(self):
  row=dict(id='m',provider='ESPN',a='A',b='B',aId='10',bId='20',competition='League',start='2026-11-30T12:00:00Z',status='scheduled',score=[None,None],periodScores=[[],[]],sourceContexts=[{'provider':'Scores24','providerMatchId':'s1','teamIds':['1','2']}])
  source=dict(id='scores24-basketball-s1',provider='Scores24',source='https://scores24.live/en/basketball/m-test',checkedAt='2026-11-30T14:00:00Z',a='B',b='A',competition='League',start='2026-11-30T19:00:00+07:00',time='19:00',country='US',gender='men',status='completed',score=['70','80'],winner=2,periodScores=[['35','35'],['40','40']],sourceContexts=[{'provider':'Scores24','providerMatchId':'s1','teamIds':['2','1']}])
  import copy
  identity=lambda s:str(s or '').lower().strip()
  recover=M['recover_fixture']
  for changes in ({'competition':'Other'},{'start':'2026-11-30T12:01:00Z'},{'sourceContexts':[]},{'gender':'women'}):
   bad=copy.deepcopy(row);bad['gender']='men';bad.update(changes)
   self.assertFalse(recover(bad,source,identity))
  fresh=copy.deepcopy(row)
  fields=recover(fresh,source,identity)
  self.assertIn('score',fields);self.assertEqual(fresh['score'],['80','70']);self.assertEqual(fresh['winner'],1)
  self.assertEqual(fresh['periodScores'],[['40','40'],['35','35']])
  self.assertEqual(fresh['fieldRecovery']['score']['providerMatchId'],'s1')
  self.assertFalse(recover(fresh,source,identity))
  stale=copy.deepcopy(row);stale['checkedAt']='2026-11-30T15:00:00Z'
  self.assertNotIn('score',recover(stale,source,identity))
  conflict=copy.deepcopy(row);conflict.update(status='completed',score=['90','70'],winner=1)
  self.assertNotIn('score',recover(conflict,source,identity))
  self.assertNotIn('periodScores',recover(conflict,source,identity))
  invalid=copy.deepcopy(row);broken=dict(source,periodScores=[['30','30'],['40','40']])
  self.assertNotIn('periodScores',recover(invalid,broken,identity))
  self.assertTrue(M['integer'](12.0));self.assertFalse(M['integer'](12.5));self.assertFalse(M['integer'](True))
 def test_previous_season_source(self):
  P=runpy.run_path(str(ROOT/'scripts/basketball-previous-rank-recovery.py'))
  ctx=dict(provider='ESPN',feed='basketball/nba',seasonYear=2027,tableKey='ESPN|basketball/nba|2027',teamIds=['1','2'])
  row={'sourceContexts':[ctx]}
  day=dt.date(2026,11,30);now=dt.datetime(2026,11,30,15,tzinfo=dt.timezone.utc)
  docs={('basketball',day.isoformat()):(None,{'matches':[row]})}
  key='ESPN|basketball/nba|2026'
  self.assertEqual(P['jobs'](docs,{},day,now),[key])
  self.assertEqual(P['jobs'](docs,{'basketballPreviousChecks':{key:{'status':'failed','attemptedAt':now.isoformat()}}},day,now),[])
  self.assertIsNone(P['context_key'](dict(ctx,tableKey='wrong')))
  parser=lambda *args:[dict(teamId='1',seasonYear=2026,rank=2,scope='East'),dict(teamId='2',seasonYear=2026,rank=4,scope='West'),dict(teamId='2',seasonYear=2026,rank=1,scope='Division')]
  table=P['parse']({'season':{'year':2026,'displayName':'2025-26'}},key,now.isoformat(),'https://example.com/standings',parser)
  ranks=P['ranks'](row,{key:table})
  self.assertEqual(ranks[0]['rank'],2)
  self.assertIsNone(ranks[1])
  self.assertEqual(ranks[0]['season'],'2025-26')
  self.assertEqual(P['ranks']({'sourceContexts':[dict(ctx,seasonYear=2028)]},{key:table}),[None,None])
  with self.assertRaises(ValueError):P['parse']({'season':{'year':2027}},key,now.isoformat(),'https://example.com/standings',parser)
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
