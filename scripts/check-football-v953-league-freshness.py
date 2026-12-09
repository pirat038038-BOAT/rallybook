import datetime as dt,pathlib,runpy,unittest
M=runpy.run_path(str(pathlib.Path(__file__).with_name('football-v953-league-freshness.py')))
class Freshness(unittest.TestCase):
    def setUp(self):
        self.day='2026-12-09';self.now=dt.datetime.fromisoformat('2026-12-09T03:00:00+00:00')
        self.r=dict(id='espn-football-42',date=self.day,provider='ESPN',country='England',competition='Test League',gender='men',a='A',b='B',status='scheduled',start='2026-12-09T10:00:00+00:00',checkedAt='2026-12-09T02:30:00+00:00')
        self.q=dict(matchId=self.r['id'],a='A',b='B',provider='MoviOdds',bookmaker='Test Book',market='1x2',selection='1',price=2.1,period='match',unit='winner',phase='source_display',stage='prematch',observationBasis='market_polled_at',checkedAt='2026-12-09T02:40:00+00:00')
    def report(self,rows,quotes):
        return M['monitor'](rows,quotes,self.day,self.now)
    def test_complete(self):
        q=[{**self.q,'selection':s} for s in ('1','X','2')]
        r=self.report([self.r],q)
        self.assertEqual(r['sourceFresh'],1)
        self.assertEqual(r['leagues'][0]['markets']['1x2'],dict(activeEligible=1,recorded=1,fresh=1))
        self.assertEqual(self.report([self.r],q[:2])['leagues'][0]['markets']['1x2']['fresh'],0)
    def test_isolation(self):
        q=[{**self.q,'selection':s,'checkedAt':'2026-12-09T01:00:00+00:00'} for s in ('1','X','2')]
        r=self.report([self.r,{**self.r,'id':'espn-football-43','gender':'women','checkedAt':'2026-12-09T01:00:00+00:00'}],q)
        self.assertEqual(r['leagueScopes'],2);self.assertEqual(r['sourceStale'],1)
        self.assertEqual(r['leagues'][0]['markets']['1x2']['recorded'],0 if r['leagues'][0]['gender']=='women' else 1)
        self.assertTrue(all(x['markets']['1x2']['fresh']==0 for x in r['leagues']))
        self.assertEqual(self.report([self.r,self.r],q)['excludedRows'],2)
    def test_active_and_phase(self):
        for patch in ({'status':'completed'},{'start':'2026-12-09T02:00:00+00:00'},{'kickoffConfirmed':False}):
            self.assertEqual(self.report([{**self.r,**patch}],[])['activeEligible'],0)
        for patch in ({'stage':'inplay'},{'a':'Other'},{'observationBasis':'last_price_change'},{'checkedAt':'2026-12-09T04:00:00+00:00'}):
            q=[{**self.q,**patch,'selection':s} for s in ('1','X','2')]
            self.assertEqual(self.report([self.r],q)['leagues'][0]['markets']['1x2']['recorded'],0)
if __name__=='__main__':unittest.main()
