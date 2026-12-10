import copy
import pathlib
import runpy
import unittest
M=runpy.run_path(str(pathlib.Path(__file__).with_name('check-football-v101069-odd-even-preview.py')))
class Projection(M['Parity']):
    def apply(self,qs):
        board=dict(sport='football',date=self.day,matches=[self.row])
        archive=dict(sport='football',date=self.day,records=qs)
        old=copy.deepcopy(archive)
        result=M['P']['apply'](board,archive,self.day,self.now)
        self.assertEqual(archive,old)
        return result
    def bridge(self,qs):
        return M['P']['B']['bridge'](dict(sport='football',date=self.day,matches=[self.row]),dict(sport='football',date=self.day,records=qs),'football',self.day,self.now)
    def test_fill_and_idempotence(self):
        qs=self.pair(True)
        result=self.bridge(qs)
        self.assertEqual(result['verifiedGoalsParity']['filled'],1)
        self.assertEqual(result['footballMarketChanges']['oddEven'],1)
        self.assertEqual(result['footballMarketCoverage']['oddEven']['complete'],1)
        q=self.row['goalsParityQuote']
        self.assertTrue(q['identityVerified'])
        self.assertEqual(q['prices'],{'Odd':1.9,'Even':1.9})
        self.assertEqual(q['sourceSelectionIds'],{'Odd':'1','Even':'2'})
        self.assertNotIn('oddEven',self.bridge(qs)['footballMarketChanges'])
        self.assertEqual(self.row['goalsParityQuote'],q)
    def test_preserve(self):
        qs=self.pair()
        self.apply(qs)
        old=copy.deepcopy(self.row['goalsParityQuote'])
        self.assertEqual(self.bridge([])['verifiedGoalsParity']['selected'],0)
        self.assertEqual(self.row['goalsParityQuote'],old)
        M['P']['B']['football_market_quotes']([self.row],[],self.now)
        self.assertEqual(self.row['goalsParityQuote'],old)
        self.row['goalsParityQuote']['checkedAt']=self.day+'T11:45:00+07:00'
        self.assertEqual(self.apply(qs)['blockedNewerOrDifferent'],1)
        self.row['goalsParityQuote']=copy.deepcopy(old)
        self.row['goalsParityQuote']['prices']['Odd']=2.2
        self.assertEqual(self.apply(qs)['blockedNewerOrDifferent'],1)
    def test_ambiguous_and_legacy(self):
        qs=self.pair()
        self.assertEqual(self.apply(qs+[dict(q,bookmaker='Other') for q in qs])['ambiguous'],1)
        self.assertNotIn('goalsParityQuote',self.row)
        for q in qs:q.pop('identityVerified')
        self.assertEqual(self.bridge(qs)['verifiedGoalsParity']['selected'],0)
        self.assertNotIn('goalsParityQuote',self.row)
    def test_refresh(self):
        qs=self.pair()
        self.apply(qs)
        self.row['goalsParityQuote']['checkedAt']=self.day+'T10:45:00+07:00'
        self.assertEqual(self.apply(qs)['refreshed'],1)
if __name__=='__main__':unittest.main()
