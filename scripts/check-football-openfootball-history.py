import datetime as dt,json,pathlib,runpy,unittest
ROOT=pathlib.Path(__file__).resolve().parents[1]
M=runpy.run_path(str(ROOT/'scripts/football-openfootball-history.py'))
P=M['P'];master=json.loads((ROOT/'dist/football-league-master.json').read_text())['competitions']
cutoff=dt.date(2026,12,15)
def snapshot(season,rows):
    year=int(season[:4]);sources=[]
    for lid,(code,title,country) in P['SCOPE'].items():
        raw=json.dumps(dict(name=title.replace('2025/26',f'{year}/{(year+1)%100:02d}'),matches=rows),ensure_ascii=False)
        sources.append(dict(leagueId=lid,path=season+'/'+code+'.json',blobSha=P['blob_sha'](raw),raw=raw))
    return dict(schema=1,repository=P['REPO'],season=season,commit='a'*40,sources=sources)
def row(date,a,b,score):return dict(date=date,team1=a,team2=b,score=score)
def build(rows):
    return M['build']({s:snapshot(s,rows if s=='2026-27' else []) for s in M['SEASONS']},master,cutoff)
class Tests(unittest.TestCase):
    def test_cutoff(self):
        a,r=build([row('2026-12-14','A','B',[1,0]),row('2026-12-15','C','D',[1,0]),row('2026-12-16','E','F',None),row('2026-12-13','G','H',{})])
        self.assertEqual(r['totalRows'],6)
        self.assertTrue(all(x['start'] is None and x['canonicalBinding'] is None for x in a['matches']))
    def test_form(self):
        a,_=build([row('2026-12-01','A','B',[2,1]),row('2026-12-04','C','A',[2,0]),row('2026-12-08','B','A',[1,1])])
        f=M['form'](a,'FB0001','2026-27','A',cutoff,'B')
        self.assertEqual((f['overall']['5']['wins'],f['overall']['5']['draws'],f['overall']['5']['losses']),(1,1,1))
        self.assertEqual(f['overall']['5']['goalsFor'],3)
        self.assertEqual(f['overall']['5']['goalsAgainst'],4)
        self.assertEqual(f['home']['5']['played'],1)
        self.assertEqual(f['away']['5']['played'],2)
        self.assertEqual(f['h2h']['25']['played'],2)
        self.assertFalse(f['overall']['5']['fullWindow'])
        self.assertEqual(M['form'](a,'FB0001','2025-26','A',cutoff)['overall']['5']['played'],0)
    def test_duplicate_and_same_day(self):
        a,r=build([row('2026-12-01','A','B',[1,0]),row('2026-12-02','A','B',[2,0]),row('2026-12-03','A','C',[1,0]),row('2026-12-03','D','A',[1,0])])
        self.assertEqual(r['seasons'][2]['quarantined'],12)
        self.assertEqual(M['form'](a,'FB0001','2026-27','A',cutoff)['overall']['5']['played'],0)
    def test_real(self):
        a,r=M['build']({s:json.loads((ROOT/f'data/football-openfootball-{s}.json').read_text()) for s in M['SEASONS']},master,cutoff)
        self.assertEqual(sum(x['sourceRows'] for x in r['seasons']),6174)
        self.assertGreater(r['totalRows'],4000)
        self.assertEqual(r['canonicalWrites'],0)
        self.assertTrue(all(x['sourceDate']<cutoff.isoformat() for x in a['matches']))
if __name__=='__main__':unittest.main()
