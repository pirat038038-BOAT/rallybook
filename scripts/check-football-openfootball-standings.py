import datetime as dt,json,pathlib,runpy,unittest
ROOT=pathlib.Path(__file__).resolve().parents[1]
M=runpy.run_path(str(ROOT/'scripts/football-openfootball-standings.py'))
def row(i,day,a,b,score):
    return dict(id=str(i),sourceDate=day,a=a,b=b,score=score,status='completed' if score is not None else 'unconfirmed')
class Tests(unittest.TestCase):
    def test_pre_day(self):
        rows=[row(1,'2026-08-01','A','B',[2,0]),row(2,'2026-08-01','C','D',[1,0]),row(3,'2026-08-02','A','C',[0,1]),row(4,'2026-08-02','B','D',[3,0]),row(5,'2026-08-03','D','A',None)]
        r=M['scope'](rows,'2026-08-03')
        self.assertEqual(r['completed'],4)
        self.assertEqual(r['teams'],4)
        self.assertTrue(r['sourceResultsComplete'])
        by={x['sourceMatchId']:x for x in r['rankSnapshots']}
        self.assertIsNone(by['1']['rankA'])
        self.assertEqual((by['3']['rankA'],by['3']['rankB']),(1,2))
        self.assertEqual((by['4']['rankA'],by['4']['rankB']),(4,3))
        self.assertEqual(by['3']['rankDifference'],1)
        self.assertFalse(by['3']['officialRank'])
        self.assertEqual(r['overall'][0]['team'],'C')
        self.assertEqual(r['overall'][0]['points'],6)
        self.assertEqual(sum(x['played'] for x in r['home']),4)
        self.assertEqual(sum(x['played'] for x in r['away']),4)
    def test_missing_and_ambiguous(self):
        rows=[row(1,'2026-08-01','A','B',[2,0]),row(2,'2026-08-01','C','D',None),row(3,'2026-08-02','B','A',[1,0])]
        r=M['scope'](rows,'2026-08-03')
        self.assertEqual(r['missingPriorResults'],1)
        self.assertIsNone(r['rankSnapshots'][-1]['rankA'])
        self.assertFalse(r['sourceResultsComplete'])
        r=M['scope']([rows[0],row(4,'2026-08-02','A','B',[1,0])],'2026-08-03')
        self.assertEqual(r['ambiguousRows'],2)
        self.assertEqual(r['completed'],0)
    def test_tie_and_invalid(self):
        s={t:M['empty']() for t in ('A','B','C')}
        self.assertEqual([x['rank'] for x in M['table'](s)],[1,1,1])
        r=M['scope']([row(1,'2026-08-01','A','B',[1,1]),row(2,'2026-08-02','B','A',[1,1])],'2026-08-03',invalid=1)
        self.assertIsNone(r['rankSnapshots'][-1]['rankA'])
    def test_real(self):
        master=json.loads((ROOT/'dist/football-league-master.json').read_text())['competitions']
        a,r=M['build']({s:json.loads((ROOT/f'data/football-openfootball-{s}.json').read_text()) for s in M['SEASONS']},master,dt.date(2026,12,15))
        self.assertEqual(r['leagueSeasons'],18)
        self.assertGreater(r['completed'],4000)
        self.assertGreater(r['knownRankPairs'],0)
        self.assertEqual(r['canonicalWrites'],0)
        self.assertTrue(all(not x['official'] for x in a['tables']))
        self.assertTrue(all(not x['officialRank'] for x in a['rankSnapshots']))
if __name__=='__main__':unittest.main()
