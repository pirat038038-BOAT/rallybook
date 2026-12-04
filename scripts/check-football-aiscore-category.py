"""Offline validation of the RFEF league-ID catalog and actual retained inputs."""
import collections,copy,gzip,json,pathlib,runpy,unittest
ROOT=pathlib.Path(__file__).resolve().parents[1]
V=runpy.run_path(str(ROOT/'scripts/football-aiscore-category.py'))
def row(league='2ezk96id84t2kn5'):
 entry=V['CATALOG'][league];source='https://www.aiscore.com/match-alpha-beta/m123'
 return {'provider':'AiScore','id':'aiscore-football-m123','source':source,'aId':'a1','bId':'b1','gender':'','discipline':'teams','country':'Spain','countryBasis':'league','competition':entry['name'],'date':'2026-12-01','start':'2026-12-01T20:00:00+07:00','checkedAt':'2026-12-01T22:00:00+07:00','status':'completed','score':['2','1'],'winner':1,
 'sourceContexts':[{'provider':'AiScore','source':source,'teamIds':['a1','b1'],'leagueId':league,'leagueName':entry['name'],'tableKey':'AiScore|football|'+league,'leagueURL':'https://www.aiscore.com/tournament-example/'+league,'gender':''}]}
class Test(unittest.TestCase):
 def test_two_verified_leagues(self):
  for league in V['CATALOG']:
   r=row(league);before=copy.deepcopy(r);self.assertTrue(V['recover'](r));self.assertFalse(V['recover'](r))
   self.assertEqual(r['gender'],'men');self.assertEqual(r['fieldEvidence']['gender']['leagueId'],league)
   self.assertEqual({k:v for k,v in r.items() if k not in ('gender','fieldEvidence')},{k:v for k,v in before.items() if k!='gender'})
 def test_no_guess_or_overwrite(self):
  for patch in [{'provider':'Scores24'},{'gender':'women'},{'gender':'unknown'},{'country':'France'},{'countryBasis':'venue'},{'discipline':'singles'},{'sourceConflicts':True},{'periodScoreConflict':True},{'sourceContexts':[]},{'competition':'International Club Friendly'},{'aId':'b1'},{'source':'https://www.aiscore.com.evil.test/match-alpha-beta/m123'},{'checkedAt':'bad'},{'fieldEvidence':{'gender':{}}}]:
   r=row();r.update(patch);before=copy.deepcopy(r);self.assertFalse(V['recover'](r),patch);self.assertEqual(r,before)
 def test_context_binding(self):
  for patch in [{'leagueId':'unmapped'},{'leagueURL':'https://www.aiscore.com/tournament-other/unknown'},{'teamIds':['b1','a1']},{'tableKey':'AiScore|football|wrong'},{'tableEligible':False},{'source':'https://www.aiscore.com/match-other/m123'},{'leagueName':'Other'},{'gender':'women'}]:
   r=row();r['sourceContexts'][0].update(patch);self.assertFalse(V['recover'](r),patch)
  r=row();r['sourceContexts'].append({'provider':'Other','gender':'women'});self.assertFalse(V['recover'](r))
  r=row();r['standings']=[{'gender':'women'},None];self.assertFalse(V['recover'](r))
 def test_season_limits(self):
  for d in ['2025-06-30','2027-07-01']:
   r=row();r['date']=d;r['start']=d+'T20:00:00+07:00';self.assertEqual(V['proof'](r)[0],'outside_verified_seasons')
 def test_real_replay(self):
  stats=collections.Counter();categories=collections.Counter()
  def audit(rows,kind):
   for r in rows:
    if r.get('provider')!='AiScore' or r.get('gender') not in ('',None):continue
    stats[kind+':blank']+=1
    why,p=V['proof'](r);stats[kind+':'+why]+=1
    if p:categories[p['leagueId']]+=1;self.assertTrue(V['recover'](r))
  for p in sorted((ROOT/'dist/sports-daily/football').glob('*.json.gz')):
   audit(json.loads(gzip.decompress(p.read_bytes()))['matches'],'daily')
  p=ROOT/'data/sports-history.json.gz'
  if p.exists():audit(json.loads(gzip.decompress(p.read_bytes())).get('matches',{}).get('football',{}).values(),'retained')
  print('RC24 real AiScore RFEF replay',json.dumps({'counts':dict(stats),'leagueCandidates':dict(categories),'retainedAvailable':p.exists()}))
  self.assertLessEqual(sum(categories.values()),stats['daily:blank']+stats['retained:blank'])
if __name__=='__main__':unittest.main(verbosity=2)
