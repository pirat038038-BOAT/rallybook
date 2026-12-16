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
    def test_retained_signed_pair_and_fresh_deficit(self):
        qs=self.pair(-.75,True)
        old=[dict(q,checkedAt=self.day+'T08:00:00+07:00') for q in qs]
        self.assertEqual(self.preview(old)['verifiedFixtures'],0)
        result=self.bridge(old)['verifiedAsianHandicap']
        self.assertEqual(result['retainedPrematchSelected'],1)
        self.assertEqual(result['verifiedRetainedOnlyLines'],1)
        self.assertEqual(result['verifiedFreshLines'],0)
        self.assertEqual(result['demand']['verifiedRetained'],1)
        self.assertEqual(result['demand']['freshPairsTo90'],1)
        self.assertEqual(result['demand']['storedPairsTo90'],0)
        quote=self.row['asianHandicapQuote']
        self.assertEqual(quote['line'],.75)
        self.assertTrue(quote['retainedPrematch'])
        self.assertEqual(M['P']['R']['instant'](quote['checkedAt']),M['P']['R']['instant'](old[0]['checkedAt']))
        self.assertEqual(self.bridge(old)['footballMarketChanges'].get('handicap',0),0)
        fresh=self.bridge(qs)['verifiedAsianHandicap']
        self.assertEqual(fresh['freshSelected'],1)
        self.assertEqual(fresh['demand']['freshPairsTo90'],0)
        self.assertNotIn('retainedPrematch',self.row['asianHandicapQuote'])
    def test_retained_different_and_expired(self):
        qs=self.pair(-.75)
        old=[dict(q,checkedAt=self.day+'T08:00:00+07:00') for q in qs]
        self.apply(qs)
        self.assertEqual(self.apply(old)['blockedNewerOrDifferent'],1)
        self.row.pop('asianHandicapQuote')
        self.assertEqual(self.apply(old[:1])['selected'],0)
        expired=[dict(q,checkedAt='2026-12-09T11:59:59+07:00') for q in qs]
        self.assertEqual(self.apply(expired)['selected'],0)
        self.row.update(status='live',start=self.day+'T07:00:00+07:00')
        self.assertEqual(self.apply(old)['selected'],0)
    def test_line_inventory_and_conflicting_sign(self):
        fresh=self.pair(-.5)
        old=[dict(q,checkedAt=self.day+'T08:00:00+07:00') for q in self.pair(-.75)]
        result=self.apply(fresh+old)
        self.assertEqual(result['verifiedLines'],2)
        self.assertEqual(result['verifiedFreshLines'],1)
        self.assertEqual(result['verifiedRetainedOnlyLines'],1)
        self.assertEqual(self.row['asianHandicapQuote']['line'],-.5)
        self.row.pop('asianHandicapQuote')
        conflict=dict(fresh[0],sourceHandicapLine=.5)
        self.assertEqual(self.apply(fresh+[conflict])['selected'],0)
    def test_invalid_demand(self):
        board=dict(sport='football',date=self.day,matches=[self.row,self.row])
        self.assertEqual(M['P']['demand'](board,self.day,self.now)['eligible'],0)
        board['matches']=[dict(self.row,aId='0')]
        self.assertEqual(M['P']['demand'](board,self.day,self.now)['eligible'],0)
if __name__=='__main__':unittest.main()
