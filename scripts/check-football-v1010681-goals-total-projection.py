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
    def test_retained_full_match_and_fresh_deficit(self):
        qs=self.pair(2.25,True,True)
        old=[dict(q,checkedAt=self.day+'T08:00:00+07:00') for q in qs]
        self.assertEqual(self.preview(old)['verifiedFixtures'],0)
        result=self.bridge(old)['verifiedGoalsTotal']
        self.assertEqual(result['retainedPrematchSelected'],1)
        self.assertEqual(result['verifiedRetainedOnlyLines'],1)
        self.assertEqual(result['verifiedFreshLines'],0)
        self.assertEqual(result['demand']['verifiedRetained'],1)
        self.assertEqual(result['demand']['freshPairsTo90'],1)
        self.assertEqual(result['demand']['storedPairsTo90'],0)
        quote=self.row['goalsTotalQuote']
        self.assertEqual(quote['line'],2.25)
        self.assertTrue(quote['retainedPrematch'])
        self.assertEqual(M['P']['R']['instant'](quote['checkedAt']),M['P']['R']['instant'](old[0]['checkedAt']))
        self.assertEqual(self.bridge(old)['footballMarketChanges'].get('totals',0),0)
        fresh=self.bridge(qs)['verifiedGoalsTotal']
        self.assertEqual(fresh['freshSelected'],1)
        self.assertEqual(fresh['demand']['freshPairsTo90'],0)
        self.assertNotIn('retainedPrematch',self.row['goalsTotalQuote'])
    def test_retained_different_and_expired(self):
        qs=self.pair(2.25)
        old=[dict(q,checkedAt=self.day+'T08:00:00+07:00') for q in qs]
        self.apply(qs)
        self.assertEqual(self.apply(old)['blockedNewerOrDifferent'],1)
        self.row.pop('goalsTotalQuote')
        self.assertEqual(self.apply(old[:1])['selected'],0)
        expired=[dict(q,checkedAt='2026-12-09T11:59:59+07:00') for q in qs]
        self.assertEqual(self.apply(expired)['selected'],0)
        self.row.update(status='live',start=self.day+'T07:00:00+07:00')
        self.assertEqual(self.apply(old)['selected'],0)
    def test_line_inventory_and_conflicting_source(self):
        fresh=self.pair(2.5)
        old=[dict(q,checkedAt=self.day+'T08:00:00+07:00') for q in self.pair(2.25)]
        result=self.apply(fresh+old)
        self.assertEqual(result['verifiedLines'],2)
        self.assertEqual(result['verifiedFreshLines'],1)
        self.assertEqual(result['verifiedRetainedOnlyLines'],1)
        self.assertEqual(self.row['goalsTotalQuote']['line'],2.5)
        self.row.pop('goalsTotalQuote')
        for patch in ({'sourceTotalLine':2.25},{'sourceTotalSide':'Under'}):
            conflict=dict(fresh[0],**patch)
            self.assertEqual(self.apply(fresh+[conflict])['selected'],0,patch)
    def test_league_demand(self):
        self.row.update(country='England',competition='Example League',gender='men')
        self.apply(self.pair())
        other=dict(self.row,id='fixture2',aId='33',bId='44',a='Gamma',b='Delta')
        other.pop('goalsTotalQuote')
        third=dict(other,id='fixture3',country='Spain',competition='Example Cup',gender='women')
        board=dict(sport='football',date=self.day,matches=[self.row,other,third])
        demand=M['P']['demand'](board,self.day,self.now)
        self.assertEqual((demand['eligible'],demand['verifiedFresh'],demand['missing'],demand['freshPairsTo90']),(3,1,2,2))
        self.assertEqual([(x['country'],x['eligible'],x['freshPairsTo90']) for x in demand['byLeague']],[('England',2,1),('Spain',1,1)])
        board['matches']=[self.row,self.row,dict(other,aId='0')]
        self.assertEqual(M['P']['demand'](board,self.day,self.now)['eligible'],0)
if __name__=='__main__':unittest.main()
