import datetime as dt,pathlib,runpy,unittest
M=runpy.run_path(str(pathlib.Path(__file__).with_name('football-v955-provider-coverage.py')))
class Coverage(unittest.TestCase):
    def setUp(self):
        self.day='2026-12-09';self.now=dt.datetime.fromisoformat('2026-12-09T04:00:00+00:00')
        self.r=dict(id='espn-football-42',date=self.day,start='2026-12-09T10:00:00+00:00',a='A',b='B',provider='ESPN',status='scheduled')
        self.r2={**self.r,'id':'espn-football-43','a':'C','b':'D'}
    def quotes(self,r,provider,**patch):
        return [dict(matchId=r['id'],a=r['a'],b=r['b'],provider=provider,bookmaker='Example',market='1x2',selection=s,price=2.0,period='match',unit='winner',phase='source_display',stage='prematch',observationBasis='market_polled_at',source='https://example.test/',sourceMatchId='42',checkedAt='2026-12-09T03:30:00+00:00',**{})|patch for s in ('1','X','2')]
    def audit(self,q,rows=None):
        return M['compare'](rows if rows is not None else [self.r,self.r2],q,self.day,self.now)['markets']['1x2']
    def test_union_and_exclusivity(self):
        r=self.audit(self.quotes(self.r,'A')+self.quotes(self.r,'B')+self.quotes(self.r2,'A'))
        self.assertEqual((r['unionRecorded'],r['unionFresh']), (2,2))
        self.assertEqual(r['providers']['A'],dict(recorded=2,fresh=2,exclusiveRecorded=1,exclusiveFresh=1))
        self.assertEqual(r['providers']['B']['exclusiveFresh'],0)
    def test_partial_conflict_wrong_stage(self):
        q=self.quotes(self.r,'A')
        self.assertEqual(self.audit(q[:2])['unionFresh'],0)
        self.assertEqual(self.audit(q+[dict(q[0],price=3)])['unionFresh'],0)
        self.assertEqual(self.audit(self.quotes(self.r,'A',stage='inplay'))['unionFresh'],0)
        self.assertEqual(self.audit(self.quotes(self.r,'A',a='Wrong'))['unionFresh'],0)
        self.assertEqual(self.audit(q,[self.r,self.r])['activeEligible'],0)
    def test_stale(self):
        r=self.audit(self.quotes(self.r,'A',checkedAt='2026-12-09T02:00:00+00:00'))
        self.assertEqual((r['unionRecorded'],r['unionFresh']), (1,0))
if __name__=='__main__':unittest.main()
