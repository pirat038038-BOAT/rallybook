"""RC26 offline tests; never request a provider or persist a recovered source row."""
import copy,gzip,json,pathlib,runpy,unittest
ROOT=pathlib.Path(__file__).resolve().parents[1]
V=runpy.run_path(str(ROOT/'scripts/volleyball-retained-scope.py'))
def row():
 src='https://scores24.live/en/volleyball/m-alpha-beta';league='Example League'
 return dict(provider='Scores24',id='scores24-volleyball-123',aId='a',bId='b',source=src,date='2026-12-01',start='2026-12-01T10:00:00+07:00',checkedAt='2026-12-01T12:00:00+07:00',gender='',discipline='teams',competition=league,status='completed',score=['3','1'],winner=1,
 sourceContexts=[dict(provider='Scores24',providerMatchId='123',teamIds=['a','b'],sourceTeamIds=['a','b'],leagueSlug='example',tableKey='Scores24|volleyball|example',source=src,leagueName=league)],
 standings=[dict(provider='Scores24',teamId=i,gender='women',source='https://scores24.live/en/volleyball/l-example/standings',basis='latest_verified_table',season='2026/27',league=league,checkedAt='2026-12-01T11:00:00+07:00') for i in ('a','b')])
class Tests(unittest.TestCase):
 def test_exact_proof(self):
  r=row();before=copy.deepcopy(r);p,s=V['plan']([r])
  self.assertEqual(p[0]['gender'],'women');self.assertEqual(p[0]['score'],r['score']);self.assertEqual(p[0]['winner'],r['winner']);self.assertEqual(p[0]['fieldEvidence']['gender']['teamIds'],['a','b']);self.assertEqual(s['recoveredRows'],1);self.assertEqual(r,before)
 def test_exact_retained_donor(self):
  donor=row();target=row();target.pop('standings')
  p,s=V['plan']([target,donor]);self.assertEqual(set(p),{0,1});self.assertEqual(s['recoveredRows'],2)
 def test_invalid_standings(self):
  for patch in [{'provider':'ESPN'},{'teamId':'b'},{'gender':'men'},{'gender':None},{'source':'https://scores24.live/en/volleyball/l-other/standings'},{'checkedAt':'2026-11-30T11:00:00+07:00'},{'checkedAt':'2026-12-01T13:00:00+07:00'},{'season':'2025'},{'league':'Other'},{'basis':'unknown'}]:
   r=row();r['standings'][0].update(patch);self.assertEqual(V['plan']([r])[0],{},patch)
 def test_no_guess_or_conflicts(self):
  for patch in [{'gender':'unknown'},{'discipline':'beach'},{'sourceConflicts':True},{'periodScoreConflict':True},{'fieldEvidence':{'gender':{}}},{'standings':[]},{'sourceContexts':[]}]:
   r=row();r.update(patch);self.assertEqual(V['plan']([r])[0],{},patch)
  r=row();r['sourceContexts'][0]['gender']='men';self.assertEqual(V['plan']([r])[0],{})
  r=row();d=row();d['gender']='men';self.assertEqual(V['plan']([r,d])[0],{})
 def test_mismatched_duplicate(self):
  r=row();d=row();d['start']='2026-12-01T10:01:00+07:00';self.assertEqual(V['plan']([r,d])[0],{})
  r=row();r['sourceContexts'][0]['teamIds']=['b','a'];self.assertEqual(V['plan']([r])[0],{})
 def test_explicit_opposite_label(self):
  r=row();r['competition']='Example Men';r['sourceContexts'][0]['leagueName']=r['competition']
  for x in r['standings']:x['league']=r['competition']
  self.assertEqual(V['plan']([r])[0],{})
 def test_real_replay(self):
  rows=[]
  for p in sorted((ROOT/'dist/sports-daily/volleyball').glob('*.json.gz')):
   rows.extend(json.loads(gzip.decompress(p.read_bytes()))['matches'])
  daily=len(rows);p=ROOT/'data/sports-history.json.gz'
  if p.exists():rows.extend(json.loads(gzip.decompress(p.read_bytes())).get('matches',{}).get('volleyball',{}).values())
  changes,stats=V['plan'](rows)
  for i,r in changes.items():
   self.assertIn(r['gender'],V['GENDERS']);self.assertEqual(r['id'],rows[i]['id']);self.assertEqual(r['score'],rows[i]['score']);self.assertEqual(r['winner'],rows[i]['winner'])
  print('RC26 retained volleyball scope replay',json.dumps({'dailyRows':daily,'retainedRows':len(rows)-daily,'dailyRecovered':sum(i<daily for i in changes),'retainedRecovered':sum(i>=daily for i in changes),'stats':stats}))
if __name__=='__main__':unittest.main(verbosity=2)
