import datetime as dt,pathlib,runpy,unittest
M=runpy.run_path(str(pathlib.Path(__file__).with_name('football-daily-field-recovery.py')))
class Reconcile(unittest.TestCase):
    def setUp(self):
        self.a=dict(id='espn-football-42',provider='ESPN',date='2026-12-09',time='18:00',start='2026-12-09T11:00:00Z',a='Team A',b='Team B',competition='Test League',gender='men')
        self.b={**self.a,'id':'betapilive-football-42','provider':'Betapilive','start':'2026-12-09T18:00:00+07:00'}
    def candidate(self,b=None,choices=None,originals=None):
        b=self.b if b is None else b
        return M['reconciliation_candidate'](b,[self.a] if choices is None else choices,[self.a,b] if originals is None else originals)
    def test_exact_and_reverse(self):
        self.assertEqual(self.candidate(),self.a)
        self.assertEqual(self.candidate({**self.b,'a':'Team B','b':'Team A'}),self.a)
    def test_different_scope_or_clock(self):
        for patch in ({'competition':'Other League'},{'start':'2026-12-09T18:00:01+07:00'},{'gender':'women'},{'kickoffConfirmed':False},{'supplemental':True},{'sourceConflicts':True}):
            self.assertIsNone(self.candidate({**self.b,**patch}),patch)
    def test_ambiguous_originals(self):
        for duplicate in ({**self.a,'id':'espn-football-43'},{**self.b,'id':'betapilive-football-43'},{**self.a,'id':'espn-football-44','sourceConflicts':True}):
            self.assertIsNone(self.candidate(originals=[self.a,self.b,duplicate]))
        c={**self.a,'id':'scores24-football-42','provider':'Scores24'}
        self.assertIsNone(self.candidate(choices=[self.a,c],originals=[self.a,self.b,c]))
        self.assertIsNone(self.candidate(choices=[{**self.a,'alsoReportedBy':[{'provider':'Betapilive'}]}]))
if __name__=='__main__':unittest.main()
