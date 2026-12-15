import json,pathlib,runpy,unittest
ROOT=pathlib.Path(__file__).resolve().parents[1]
M=runpy.run_path(str(ROOT/'scripts/football-openfootball-expansion.py'))
P=M['P'];master=json.loads((ROOT/'dist/football-league-master.json').read_text())['competitions']
def snapshot(rows):
    sources=[]
    for lid,(code,title,country) in M['SCOPE'].items():
        raw=json.dumps(dict(name=title,matches=rows),ensure_ascii=False)
        sources.append(dict(leagueId=lid,path='2025-26/'+code+'.json',blobSha=P['blob_sha'](raw),raw=raw))
    return dict(schema=1,repository=P['REPO'],season='2025-26',commit='a'*40,sources=sources)
ROW=dict(date='2025-08-15',round='Matchday 1',team1='A',team2='B',score={'ft':[1,0],'ht':[0,0]})
class Tests(unittest.TestCase):
    def test_regular(self):
        a,r=M['expand'](snapshot([ROW,{**ROW,'round':'Playoffs','date':'2026-05-01'},{**ROW,'round':'2. Round','date':'2025-08-22','score':{}}]),master)
        self.assertEqual(r['completed'],6)
        self.assertEqual(r['unscored'],6)
        self.assertEqual(sum(x['otherPhaseOrUnknown'] for x in r['leagues']),6)
        self.assertTrue(all(x['start'] is None and x['canonicalBinding'] is None for x in a['matches']))
    def test_ambiguous_round(self):
        _,r=M['expand'](snapshot([ROW,{**ROW,'team2':'C'}]),master)
        self.assertEqual(r['accepted'],0)
        self.assertEqual(sum(x['quarantined'] for x in r['leagues']),12)
    def test_repeat_pair_different_round(self):
        _,r=M['expand'](snapshot([ROW,{**ROW,'round':'2. Round','date':'2025-08-22'}]),master)
        self.assertEqual(r['accepted'],12)
    def test_hash(self):
        s=snapshot([ROW]);s['sources'][0]['raw']+=' '
        with self.assertRaisesRegex(ValueError,'blob mismatch'):M['expand'](s,master)
    def test_real(self):
        a,r=M['expand'](json.loads((ROOT/'data/football-openfootball-expansion-2025-26.json').read_text()),master)
        self.assertEqual(r['sourceRows'],1364)
        self.assertEqual(r['accepted'],1364)
        self.assertEqual(r['completed'],667)
        self.assertEqual(r['halfTime'],660)
        self.assertEqual(len({x['id'] for x in a['matches']}),1364)
        self.assertEqual(r['canonicalWrites'],0)
        self.assertFalse(r['publicationAuthorized'])
if __name__=='__main__':unittest.main()
