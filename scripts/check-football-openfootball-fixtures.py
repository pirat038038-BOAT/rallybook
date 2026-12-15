import datetime as dt,json,pathlib,runpy,unittest
ROOT=pathlib.Path(__file__).resolve().parents[1]
M=runpy.run_path(str(ROOT/'scripts/football-openfootball-fixtures.py'))
P=M['M'];master=json.loads((ROOT/'dist/football-league-master.json').read_text())['competitions']
anchor=dt.date(2026,12,14)
def snapshot(rows):
    sources=[]
    for lid,(code,title,country) in M['SCOPE'].items():
        raw=json.dumps(dict(name=title.replace('2025/26','2026/27'),matches=rows),ensure_ascii=False)
        sources.append(dict(leagueId=lid,path='2026-27/'+code+'.json',blobSha=P['blob_sha'](raw),raw=raw))
    return dict(schema=1,repository=P['REPO'],season='2026-27',commit='a'*40,sources=sources)
ROW=dict(date='2026-12-19',time='20:00',team1='A',team2='B',round='Matchday 16')
class Tests(unittest.TestCase):
    def test_windows(self):
        a,r=M['inventory'](snapshot([ROW,{**ROW,'date':'2026-12-28','team1':'C'},{**ROW,'date':'2027-01-13','team1':'D'}]),master,anchor)
        self.assertEqual(r['windows'],{'7':6,'14':6,'30':12})
        self.assertEqual(r['totalRows'],12)
        self.assertEqual(r['confirmedBangkokFixtures'],0)
        self.assertTrue(all(x['date'] is None and x['time'] is None and x['start'] is None and x['canonicalBinding'] is None for x in a['matches']))
    def test_missing_time(self):
        _,r=M['inventory'](snapshot([{**ROW,'time':'TBD'}]),master,anchor)
        self.assertEqual(r['withoutLocalTime'],6)
        self.assertEqual(r['withLocalTime'],0)
    def test_duplicates(self):
        _,r=M['inventory'](snapshot([ROW,{**ROW,'date':'2026-12-20'}]),master,anchor)
        self.assertEqual(r['totalRows'],0)
        self.assertEqual(sum(l['duplicate'] for l in r['leagues']),12)
    def test_scored(self):
        _,r=M['inventory'](snapshot([{**ROW,'score':{'ft':[1,0]}}]),master,anchor)
        self.assertEqual(r['totalRows'],0)
        self.assertEqual(sum(l['scoredInWindow'] for l in r['leagues']),6)
    def test_hash_and_scope(self):
        s=snapshot([ROW]);s['sources'][0]['raw']+=' '
        with self.assertRaisesRegex(ValueError,'Blob mismatch'):M['inventory'](s,master,anchor)
        with self.assertRaisesRegex(ValueError,'Invalid window'):M['inventory'](snapshot([ROW]),master,anchor,31)
    def test_pinned_real_snapshot(self):
        a,r=M['inventory'](json.loads((ROOT/'data/football-openfootball-2026-27.json').read_text()),master,anchor)
        self.assertEqual(sum(l['sourceRows'] for l in r['leagues']),2058)
        self.assertEqual(r['totalRows'],165)
        self.assertEqual(len({m['id'] for m in a['matches']}),165)
        self.assertEqual(r['canonicalWrites'],0)
if __name__=='__main__':unittest.main()
