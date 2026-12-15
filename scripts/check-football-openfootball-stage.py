import copy,json,pathlib,runpy,unittest
ROOT=pathlib.Path(__file__).resolve().parents[1]
M=runpy.run_path(str(ROOT/'scripts/football-openfootball-stage.py'))
master=json.loads((ROOT/'dist/football-league-master.json').read_text())['competitions']
def snapshot(rows):
    sources=[]
    for lid,(code,title,country) in M['SCOPE'].items():
        raw=json.dumps(dict(name=title,matches=rows),ensure_ascii=False)
        sources.append(dict(leagueId=lid,path='2025-26/'+code+'.json',blobSha=M['blob_sha'](raw),raw=raw))
    return dict(schema=1,repository=M['REPO'],season=M['SEASON'],commit='a'*40,sources=sources)
ROW=dict(date='2025-08-15',time='20:00',team1='A',team2='B',round='Matchday 1',score={'ft':[2,1],'ht':[1,0]})
class Tests(unittest.TestCase):
    def test_parse(self):
        a,r=M['parse'](snapshot([ROW]),master)
        self.assertEqual(r['totalRows'],6)
        self.assertEqual(r['completed'],6)
        self.assertEqual(r['halfTime'],6)
        self.assertEqual(a['matches'][0]['secondHalfScore'],[1,1])
        self.assertIsNone(a['matches'][0]['start'])
        self.assertFalse(a['matches'][0]['kickoffConfirmed'])
        self.assertIsNone(a['matches'][0]['canonicalBinding'])
        self.assertFalse(a['publicationAuthorized'])
    def test_scores(self):
        rows=[{**ROW,'score':[0,0]}, {**ROW,'team1':'C','score':None}, {**ROW,'team1':'D','score':{'ft':[0,0],'ht':[1,0]}}, {**ROW,'team1':'E','score':{'ft':[-1,0]}}]
        a,r=M['parse'](snapshot(rows),master)
        self.assertEqual(r['completed'],12)
        self.assertEqual(r['unscored'],6)
        self.assertEqual(r['halfTime'],0)
        self.assertEqual(a['matches'][0]['winner'],'draw')
        self.assertEqual(sum(l['invalid'] for l in r['leagues']),6)
    def test_duplicates(self):
        _,r=M['parse'](snapshot([ROW,ROW]),master)
        self.assertEqual(r['totalRows'],0)
        self.assertEqual(sum(l['duplicate'] for l in r['leagues']),12)
    def test_blob(self):
        s=snapshot([ROW]);s['sources'][0]['raw']+=' '
        with self.assertRaisesRegex(ValueError,'blob mismatch'):M['parse'](s,master)
    def test_scope(self):
        s=snapshot([ROW]);s['sources'][0]['path']='wrong.json'
        with self.assertRaisesRegex(ValueError,'league scope'):M['parse'](s,master)
    def test_real_snapshot(self):
        a,r=M['parse'](json.loads((ROOT/'data/football-openfootball-2025-26.json').read_text()),master)
        self.assertEqual(sum(l['sourceRows'] for l in r['leagues']),2058)
        self.assertGreater(r['completed'],0)
        self.assertTrue(all(m['start'] is None and m['canonicalBinding'] is None for m in a['matches']))
        self.assertEqual(len({m['id'] for m in a['matches']}),len(a['matches']))
if __name__=='__main__':unittest.main()
