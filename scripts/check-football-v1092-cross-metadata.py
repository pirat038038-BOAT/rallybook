import copy
import datetime as dt
import pathlib
import runpy
import unittest

M=runpy.run_path(str(pathlib.Path(__file__).with_name('football-v1092-cross-metadata.py')))
class CrossMetadata(unittest.TestCase):
    def setUp(self):
        self.day='2026-12-09'
        self.now=dt.datetime.fromisoformat(self.day+'T04:00:00+00:00')
        self.a=dict(id='beta-football-1',provider='Betapilive',date=self.day,
            competition='Test League',a='Club A',b='Club B',aId='11',bId='22',
            gender='men',start=self.day+'T10:00:00+00:00',
            checkedAt=self.day+'T03:00:00+00:00',source='https://example.test/a')
        self.b=dict(self.a,id='score-football-2',provider='Scores24',
            aId='101',bId='202',country='England',countryBasis='league',
            round='Round 1',source='https://example.test/b')
    def apply(self,rows):
        return M['apply'](rows,self.day,self.now)
    def test_fill_and_repeat(self):
        rows=copy.deepcopy([self.a,self.b])
        result=self.apply(rows)
        self.assertEqual(result['appliedCells'],2)
        self.assertEqual(rows[0]['country'],'England')
        self.assertEqual(rows[0]['countryBasis'],'league')
        self.assertEqual(rows[0]['round'],'Round 1')
        self.assertEqual(rows[0]['fieldEvidence']['country']['sourceMatchId'],self.b['id'])
        self.assertEqual(rows[1],self.b)
        before=copy.deepcopy(rows)
        self.assertEqual(self.apply(rows)['appliedCells'],0)
        self.assertEqual(rows,before)
    def test_conflicts(self):
        rows=[dict(self.a,round='Round 2',country='France',countryBasis='league'),self.b]
        before=copy.deepcopy(rows)
        result=self.apply(rows)
        self.assertEqual(result['appliedCells'],0)
        self.assertEqual(len(result['roundConflictIds']),2)
        self.assertEqual(rows,before)
        rows=[dict(self.a,countryBasis='venue'),self.b]
        self.assertEqual(self.apply(rows)['appliedByField'],{'round':1})
        self.assertNotIn('country',rows[0])
    def test_reject(self):
        for rows in ([self.a,copy.deepcopy(self.a),self.b],
                     [self.a,dict(self.b,aId='0')],
                     [self.a,dict(self.b,sourceConflicts=True)],
                     [self.a,dict(self.b,gender='women')],
                     [self.a,dict(self.b,checkedAt=self.day+'T05:00:00+00:00')],
                     [self.a,dict(self.b,supplemental=True)]):
            before=copy.deepcopy(rows)
            self.assertEqual(self.apply(rows)['appliedCells'],0)
            self.assertEqual(rows,before)
if __name__=='__main__':unittest.main()
