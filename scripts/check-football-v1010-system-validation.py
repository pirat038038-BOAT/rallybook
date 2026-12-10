import copy
import datetime as dt
import pathlib
import runpy
import unittest

V=runpy.run_path(str(pathlib.Path(__file__).with_name('football-v1010-system-validation.py')))
class Validation(unittest.TestCase):
    def setUp(self):
        self.day='2026-12-09'
        self.now=dt.datetime.fromisoformat(self.day+'T22:00:00+07:00')
        self.row=dict(id='betapilive-football-42',provider='Betapilive',date=self.day,
            start=self.day+'T23:00:00+07:00',time='23:00',a='Team A',b='Team B',
            aId='11',bId='22',competition='England. Premier League',gender='men',
            status='scheduled',checkedAt=self.day+'T21:30:00+07:00')
        self.board=dict(sport='football',date=self.day,matches=[self.row])
        self.history=dict(sport='football',matches=[copy.deepcopy(self.row)],lookup={self.row['id']:self.row['id']})
        self.form={}
        self.odds=dict(sport='football',date=self.day,records=[])
    def report(self):
        before=copy.deepcopy((self.board,self.form,self.history,self.odds))
        r=V['validate'](self.board,self.form,self.history,self.odds,self.day,self.now)
        self.assertEqual((self.board,self.form,self.history,self.odds),before)
        return r
    def test_gaps_not_structural(self):
        r=self.report()
        self.assertTrue(r['structuralPass'])
        self.assertEqual(r['resolvedDetailTargets'],1)
        self.assertEqual(r['unboundFormRows'],1)
        self.assertEqual(r['recovery']['columns']['rankA']['missing'],1)
        self.assertEqual(r['market']['overall']['activeEligible'],1)
        self.assertEqual(r['market']['overall']['markets']['1x2']['unionFresh'],0)
    def test_invalid_routes(self):
        for rows in ([],[self.row,self.row],[dict(self.row,date='2026-12-08')]):
            self.history['matches']=rows
            self.assertFalse(self.report()['structuralPass'])
    def test_duplicates(self):
        self.board['matches'].append(copy.deepcopy(self.row))
        r=self.report()
        self.assertFalse(r['structuralPass'])
        self.assertEqual(r['structuralIssues']['excludedCanonicalRows'],2)
    def test_missing_odds(self):
        self.odds=None
        self.assertEqual(self.report()['marketStatus'],'archive_missing')
    def test_identity(self):
        self.odds['date']='2026-12-08'
        with self.assertRaises(ValueError):self.report()
    def test_rejected_overlay(self):
        self.form={'rankRecovery':{self.row['id']:{'ranks':[1,2]}}}
        r=self.report()
        self.assertEqual(r['structuralIssues']['rejectedRecoveryOverlays'],1)
        self.assertEqual(r['recovery']['columns']['rankA']['verifiedOverlay'],0)
if __name__=='__main__':unittest.main()
