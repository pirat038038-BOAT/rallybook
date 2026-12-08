"""Regression: football metadata retention must use exact ordered identity."""
import datetime as dt,pathlib,runpy,unittest
M=runpy.run_path(str(pathlib.Path(__file__).with_name('football-daily-field-recovery.py')))
class RecoveryEvidence(unittest.TestCase):
    def setUp(self):
        self.now=dt.datetime.fromisoformat('2026-12-08T23:00:00+07:00')
        self.row=dict(id='betapilive-football-42',provider='Betapilive',date='2026-12-08',time='21:00',start='2026-12-08T21:00:00+07:00',a='Team A',b='Team B',aId='11',bId='22',competition='Italy. Serie A',source='https://example.org/',checkedAt='2026-12-08T22:00:00+07:00')
        self.prior={**self.row,'round':'Matchweek 15','gender':'men','country':'Italy','countryBasis':'league','discipline':'teams'}
    def test_exact_prior(self):
        r=dict(self.row)
        M['fill_prior'](r,self.prior,self.now)
        self.assertEqual(r['round'],'Matchweek 15')
        self.assertEqual(r['fieldEvidence']['round']['checkedAt'],self.prior['checkedAt'])
        self.assertEqual(r['countryBasis'],'league')
    def test_rejected_prior(self):
        for patch in ({'aId':'99'},{'a':'Team B','b':'Team A'},{'checkedAt':'2026-12-09T01:00:00+07:00'},{'sourceConflicts':True},{'supplemental':True},{'kickoffConfirmed':False}):
            r=dict(self.row)
            M['fill_prior'](r,{**self.prior,**patch},self.now)
            self.assertNotIn('round',r,patch)
    def test_cross_provider(self):
        donor={**self.prior,'id':'espn-football-42','provider':'ESPN'}
        r=dict(self.row)
        M['recover']([r,donor],self.now)
        self.assertEqual(r['round'],'Matchweek 15')
        for patch in ({'a':'Team B','b':'Team A'},{'checkedAt':'2026-12-09T01:00:00+07:00'},{'kickoffConfirmed':False}):
            r=dict(self.row)
            M['recover']([r,{**donor,**patch}],self.now)
            self.assertNotIn('round',r,patch)
    def test_disputed_round_survives_hourly_refresh(self):
        r={**self.row,'round':'Matchweek 16'}
        M['fill_prior'](r,self.prior,self.now)
        self.assertTrue(r['roundConflict'])
        self.assertNotIn('round',r)
        next_row={**self.row,'round':'Matchweek 15'}
        M['fill_prior'](next_row,r,self.now)
        self.assertTrue(next_row['roundConflict'])
        self.assertNotIn('round',next_row)
        distinct={**self.row,'aId':'99','round':'Matchweek 15'}
        M['fill_prior'](distinct,r,self.now)
        self.assertNotIn('roundConflict',distinct)
        self.assertEqual(distinct['round'],'Matchweek 15')
    def test_cross_source_round_conflict(self):
        r={**self.row,'round':'Matchweek 16'}
        donor={**self.prior,'id':'espn-football-42','provider':'ESPN'}
        M['recover']([r,donor],self.now)
        for v in (r,donor):
            self.assertTrue(v['roundConflict'])
            self.assertNotIn('round',v)
        fresh={**self.row,'round':'Matchweek 16'}
        future={**self.prior,'checkedAt':'2026-12-09T01:00:00+07:00'}
        M['fill_prior'](fresh,future,self.now)
        self.assertNotIn('roundConflict',fresh)
if __name__=='__main__':unittest.main()
