import copy
import pathlib
import runpy
import unittest
M=runpy.run_path(str(pathlib.Path(__file__).with_name('check-football-v101068-goals-total-preview.py')))
class Projection(M['Goals']):
    def apply(self,qs,prior=None):
        board=dict(sport='football',date=self.day,matches=[self.row])
        archive=dict(sport='football',date=self.day,records=qs)
        old=copy.deepcopy(archive)
        result=M['P']['apply'](board,archive,self.day,self.now,prior)
        self.assertEqual(archive,old)
        return result
    def bridge(self,qs):
        return M['P']['B']['bridge'](dict(sport='football',date=self.day,matches=[self.row]),dict(sport='football',date=self.day,records=qs),'football',self.day,self.now)
    def test_attach(self):
        qs=self.pair(2.25,True,True)
        r=self.bridge(qs)
        self.assertEqual(r['verifiedGoalsTotal']['selected'],1)
        self.assertEqual(r['verifiedGoalsTotal']['evidenceAttached'],1)
        q=self.row['goalsTotalQuote']
        self.assertEqual(q['line'],2.25)
        self.assertTrue(q['identityVerified'])
        self.assertEqual(q['sourceSelectionIds'],{'Over':'1','Under':'2'})
        self.assertEqual(self.bridge(qs)['footballMarketChanges'].get('totals',0),0)
    def test_missing_and_guard(self):
        qs=self.pair()
        self.assertEqual(self.apply(qs)['filled'],1)
        old=copy.deepcopy(self.row['goalsTotalQuote'])
        self.row['goalsTotalQuote']['checkedAt']=self.day+'T11:45:00+07:00'
        self.assertEqual(self.apply(qs)['blockedNewerOrDifferent'],1)
        self.row['goalsTotalQuote']=copy.deepcopy(old)
        self.row['goalsTotalQuote']['prices']['Over']=2.2
        self.assertEqual(self.apply(qs)['blockedNewerOrDifferent'],1)
        self.row.pop('goalsTotalQuote')
        self.assertEqual(self.apply(qs,{'fixture':dict(old,checkedAt=self.day+'T11:45:00+07:00')})['blockedNewerOrDifferent'],1)
    def test_multiple_lines(self):
        qs=self.pair(2)+self.pair(2.5)
        self.assertEqual(self.apply(qs)['ambiguous'],1)
        self.assertNotIn('goalsTotalQuote',self.row)
        self.assertEqual(self.bridge(qs)['verifiedGoalsTotal']['selected'],1)
        self.assertEqual(self.row['goalsTotalQuote']['line'],2)
    def test_legacy(self):
        qs=self.pair()
        for q in qs:
            for k in ('dailyBinding','identityVerified','sourceIdentityBasis','sourceMarketGroupId','sourceReversed','sourceTotalSide','sourceTotalLine'):q.pop(k)
        r=self.bridge(qs)
        self.assertEqual(r['verifiedGoalsTotal']['selected'],0)
        self.assertIn('goalsTotalQuote',self.row)
        self.assertNotIn('identityVerified',self.row['goalsTotalQuote'])
if __name__=='__main__':unittest.main()
