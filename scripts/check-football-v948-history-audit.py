import datetime as dt,pathlib,runpy,unittest
M=runpy.run_path(str(pathlib.Path(__file__).with_name('football-v948-history-audit.py')))
class History(unittest.TestCase):
    def setUp(self):
        self.day='2026-12-09'
        self.now=dt.datetime.fromisoformat('2026-12-09T12:00:00+00:00')
        self.f=dict(id='espn-football-42',date=self.day,start='2026-12-09T10:00:00+00:00',a='Team A',b='Team B')
        self.r=dict(matchId=self.f['id'],a=self.f['a'],b=self.f['b'],provider='MoviOdds',bookmaker='Book A',market='1x2',selection='1',price=2.1,phase='source_display',stage='prematch',period='match',checkedAt='2026-12-09T09:00:00+00:00')
    def audit(self,records,fixtures=None):
        return M['audit'](fixtures if fixtures is not None else [self.f],records,self.day,self.now)
    def test_explicit_phases(self):
        r=self.audit([self.r,self.r,{**self.r,'phase':'opening'},{**self.r,'phase':'close'},{**self.r,'phase':'live','stage':'inplay','period':'match-inplay','checkedAt':'2026-12-09T10:30:00+00:00'}])
        self.assertEqual(set(r['phases']),{'prematch_observed','source_opening','source_closing','inplay_observed'})
        self.assertEqual(r['phases']['prematch_observed']['uniqueObservations'],1)
    def test_conflicts_and_binding(self):
        r=self.audit([self.r,{**self.r,'price':2.2},{**self.r,'a':'Different Team'},{**self.r,'checkedAt':'2026-12-09T11:00:00+00:00'}])
        self.assertEqual(r['phases'],{})
        self.assertEqual(r['excluded'],{'unbound_fixture':1,'phase_or_clock_unconfirmed':1,'conflicting_observation_groups':1})
        self.assertEqual(self.audit([self.r],[self.f,self.f])['canonicalFixtures'],0)
    def test_clock_and_bookmaker(self):
        for patch in ({'checkedAt':'2026-12-10T00:00:00+00:00'},{'bookmaker':'ไม่ระบุ Bookmaker'},{'price':float('nan')},{'stage':'inplay'}):
            self.assertEqual(self.audit([{**self.r,**patch}])['phases'],{})
if __name__=='__main__':unittest.main()
