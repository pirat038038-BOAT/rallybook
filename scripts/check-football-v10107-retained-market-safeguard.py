import copy
import pathlib
import runpy
import unittest
ROOT=pathlib.Path(__file__).resolve().parents[1]
G=runpy.run_path(str(ROOT/'scripts/check-football-v101068-goals-total-preview.py'))
P=G['P']
B=P['B']
S=runpy.run_path(str(ROOT/'scripts/football-v10107-retained-market-safeguard.py'))
class Retained(G['Goals']):
    def verified(self):
        qs=self.pair()
        board=dict(sport='football',date=self.day,matches=[self.row])
        archive=dict(sport='football',date=self.day,records=qs)
        self.assertEqual(P['apply'](board,archive,self.day,self.now)['filled'],1)
        return qs,copy.deepcopy(self.row['goalsTotalQuote'])
    def bridge(self,qs):
        return B['bridge'](dict(sport='football',date=self.day,matches=[self.row]),dict(sport='football',date=self.day,records=qs),'football',self.day,self.now)
    def test_missing_and_older(self):
        qs,old=self.verified()
        r=self.bridge([])
        self.assertEqual(r['verifiedRetainedMarkets']['totals']['restoredMissing'],1)
        self.assertEqual(self.row['goalsTotalQuote'],old)
        self.assertNotIn('totals',r['footballMarketChanges'])
        older=[dict(q,checkedAt=self.day+'T10:30:00+07:00') for q in qs]
        self.assertEqual(self.bridge(older)['verifiedRetainedMarkets']['totals']['retainedNewer'],1)
        self.assertEqual(self.row['goalsTotalQuote'],old)
        self.assertEqual(self.bridge(qs)['verifiedRetainedMarkets']['totals']['retainedEvidence'],1)
        self.assertEqual(self.row['goalsTotalQuote'],old)
    def test_conflict_and_rebinding(self):
        qs,old=self.verified()
        self.assertEqual(self.bridge([dict(qs[0],price=2.1)])['verifiedRetainedMarkets']['totals']['blockedConflict'],1)
        self.assertNotIn('goalsTotalQuote',self.row)
        self.row['goalsTotalQuote']=old
        self.row['start']=self.day+'T21:00:00+07:00'
        self.assertEqual(self.bridge([])['verifiedRetainedMarkets']['totals']['restoredMissing'],0)
    def test_other_markets_and_expiry(self):
        _,old=self.verified()
        for market,(field,choices) in S['FIELDS'].items():
            quote={**old,'prices':{k:1.9 for k in choices},'sourceSelectionIds':{k:str(i+1) for i,k in enumerate(choices)}}
            if market=='doubleChance':quote.pop('line');quote.pop('sourceMarketName')
            elif market=='handicap':quote.update(line=-0.25,sourceMarketName='asian handicap')
            self.row[field]=quote
        prior={self.row['id']:{f:copy.deepcopy(self.row[f]) for f,_ in S['FIELDS'].values()}}
        for f,_ in S['FIELDS'].values():self.row.pop(f)
        stats=S['protect']([self.row],[],prior,self.now)
        self.assertTrue(all(v['restoredMissing']==1 for v in stats.values()))
        for f,_ in S['FIELDS'].values():self.row.pop(f)
        for q in prior[self.row['id']].values():q['checkedAt']='2026-12-08T11:30:00+07:00'
        stats=S['protect']([self.row],[],prior,self.now)
        self.assertTrue(all(v['restoredMissing']==0 for v in stats.values()))
if __name__=='__main__':unittest.main()
