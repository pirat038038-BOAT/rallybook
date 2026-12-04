"""Offline tests for exact retained badminton category recovery."""
import copy,gzip,json,pathlib,runpy,unittest
ROOT=pathlib.Path(__file__).resolve().parents[1]
V=runpy.run_path(str(ROOT/'scripts/badminton-retained-scope.py'))
def row(g='',d='',label='Irish Open, Singles'):
 src='https://scores24.live/en/badminton/m-alpha-beta'
 return dict(provider='Scores24',id='scores24-badminton-123',aId='a',bId='b',source=src,date='2026-12-01',start='2026-12-01T10:00:00+07:00',checkedAt='2026-12-01T11:00:00+07:00',gender=g,discipline=d,competition=label,status='completed',score=['2','0'],winner=1,sourceContexts=[dict(provider='Scores24',providerMatchId='123',teamIds=['a','b'],sourceTeamIds=['a','b'],leagueSlug='irish-open',tableKey='Scores24|badminton|irish-open',source=src,leagueName=label)])
class Test(unittest.TestCase):
 def test_explicit_categories(self):
  for name,expected in [('Irish Open, MS',('men','singles')),("Irish Open, Women's Doubles",('women','doubles')),('Irish Open (XD)',('mixed','doubles')),('Irish Open, Singles',None),('Irish Open, Mixed Singles',None),('Irish Open MD qualifier',None)]:
   self.assertEqual(V['explicit_category'](name),expected)
 def test_exact_binding(self):
  rows=[row('', 'singles'),row('men','singles','Irish Open, MS')]
  before=copy.deepcopy(rows);p,s=V['plan'](rows)
  self.assertEqual(set(p),{0});self.assertEqual(p[0]['gender'],'men');self.assertEqual(p[0]['discipline'],'singles');self.assertEqual(p[0]['score'],rows[0]['score'])
  self.assertEqual(set(p[0]['fieldEvidence']),{'gender'});self.assertEqual(rows,before);self.assertEqual(s['recoveredRows'],1)
 def test_no_evidence_or_conflict(self):
  for rows in [[row()], [row(),row('men','singles')],[row(),row('men','singles','Irish Open, MS'),row('women','singles','Irish Open, WS')],[row('women',''),row('men','singles','Irish Open, MS')],[row('','teams'),row('men','singles','Irish Open, MS')]]:
   self.assertEqual(V['plan'](rows)[0],{})
 def test_bad_bindings(self):
  for patch in [{'bId':'c'},{'start':'2026-12-01T10:01:00+07:00'},{'source':'https://scores24.live.evil.test/en/badminton/m-alpha-beta'},{'sourceConflicts':True},{'periodScoreConflict':True},{'fieldEvidence':{'gender':{}}}]:
   target=row();target.update(patch);self.assertEqual(V['plan']([target,row('men','singles','Irish Open, MS')])[0],{},patch)
  target=row();target['sourceContexts'][0]['sourceTeamIds']=['b','a'];self.assertEqual(V['plan']([target,row('men','singles','Irish Open, MS')])[0],{})
 def test_donor_not_independent(self):
  donor=row('men','singles','Irish Open, MS');donor['fieldEvidence']={'gender':{'basis':'recovered'}}
  self.assertEqual(V['plan']([row(),donor])[0],{})
 def test_real_replay(self):
  rows=[]
  for p in sorted((ROOT/'dist/sports-daily/badminton').glob('*.json.gz')):
   rows.extend(json.loads(gzip.decompress(p.read_bytes()))['matches'])
  daily=len(rows);p=ROOT/'data/sports-history.json.gz'
  if p.exists():rows.extend(json.loads(gzip.decompress(p.read_bytes())).get('matches',{}).get('badminton',{}).values())
  changes,stats=V['plan'](rows)
  for i,r in changes.items():
   self.assertIn((r['gender'],r['discipline']),V['VALID']);self.assertEqual(r['id'],rows[i]['id']);self.assertEqual(r['winner'],rows[i]['winner']);self.assertEqual(r['score'],rows[i]['score'])
  print('RC25 retained badminton scope replay',json.dumps({'dailyRows':daily,'retainedRows':len(rows)-daily,'dailyRecovered':sum(i<daily for i in changes),'retainedRecovered':sum(i>=daily for i in changes),'stats':stats}))
if __name__=='__main__':unittest.main(verbosity=2)
