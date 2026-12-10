import copy
import pathlib
import runpy
import unittest
M=runpy.run_path(str(pathlib.Path(__file__).with_name('check-football-v101067-asian-handicap-preview.py')))
class Projection(M['Asian']):
    def apply(self,qs,prior=None):
        board=dict(sport='football',date=self.day,matches=[self.row])
        archive=dict(sport='football',date=self.day,records=qs)
        old=copy.deepcopy(archive)
        r=M['P']['apply'](board,archive,self.day,self.now,prior)
        self.assertEqual(archive,old)
        return r
    def bridge(self,qs):
        return M['P']['B']['bridge'](dict(sport='football',date=self.day,matches=[self.row]),dict(sport='football',date=self.day,records=qs),'football',self.day,self.now)
    def test_attach(self):
        qs=self.pair(-.75,True)
        r=self.bridge(qs)
        self.assertEqual(r['verifiedAsianHandicap']['selected'],1)
        self.assertEqual(r['verifiedAsianHandicap']['evidenceAttached'],1)
        q=self.row['asianHandicapQuote']
        self.assertEqual(q['line'],.75)
        self.assertTrue(q['identityVerified'])
        self.assertEqual(q['sourceSelectionIds'],{'A':'2','B':'1'})
        self.assertEqual(self.bridge(qs)['footballMarketChanges'].get('handicap',0),0)
    def test_missing_and_guard(self):
        qs=self.pair()
        self.assertEqual(self.apply(qs)['filled'],1)
        old=copy.deepcopy(self.row['asianHandicapQuote'])
        self.row['asianHandicapQuote']['checkedAt']=self.day+'T11:45:00+07:00'
        self.assertEqual(self.apply(qs)['blockedNewerOrDifferent'],1)
        self.row['asianHandicapQuote']=old
        self.row['asianHandicapQuote']['prices']['A']=2.2
        self.assertEqual(self.apply(qs)['blockedNewerOrDifferent'],1)
        self.row.pop('asianHandicapQuote')
        self.assertEqual(self.apply(qs,{'fixture':dict(old,checkedAt=self.day+'T11:45:00+07:00')})['blockedNewerOrDifferent'],1)
    def test_multiple_lines(self):
        qs=self.pair(-.5)+self.pair(-.75)
        self.assertEqual(self.apply(qs)['ambiguous'],1)
        self.assertNotIn('asianHandicapQuote',self.row)
        self.assertEqual(self.bridge(qs)['verifiedAsianHandicap']['selected'],1)
        self.assertEqual(self.row['asianHandicapQuote']['line'],-.75)
    def test_legacy(self):
        qs=self.pair()
        for q in qs:
            for k in ('dailyBinding','identityVerified','sourceIdentityBasis','sourceMarketGroupId','sourceReversed','sourceHandicapSide','sourceHandicapLine'):q.pop(k)
        r=self.bridge(qs)
        self.assertEqual(r['verifiedAsianHandicap']['selected'],0)
        self.assertIn('asianHandicapQuote',self.row)
        self.assertNotIn('identityVerified',self.row['asianHandicapQuote'])
if __name__=='__main__':unittest.main()
