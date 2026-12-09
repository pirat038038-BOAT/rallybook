import copy
import datetime as dt
import pathlib
import runpy
import unittest

ROOT=pathlib.Path(__file__).resolve().parents[1]
M=runpy.run_path(str(ROOT/'scripts/football-v109-hourly-metadata.py'))

class HourlyMetadata(unittest.TestCase):
    def setUp(self):
        self.day='2026-12-09'
        self.now=dt.datetime.fromisoformat(self.day+'T04:00:00+00:00')
        self.row=dict(id='beta-football-42',date=self.day,provider='Betapilive',
            competition='England. Premier League',country='England',countryBasis='league',
            a='Club A',b='Club B',aId=11,bId=22,
            start=self.day+'T10:00:00+00:00',checkedAt=self.day+'T02:00:00+00:00',
            source='https://example.com/fixture')
    def apply(self,rows):
        return M['apply'](rows,self.day,self.now)
    def test_apply_and_repeat(self):
        rows=[copy.deepcopy(self.row)]
        r=self.apply(rows)
        self.assertEqual(r['appliedCells'],2)
        self.assertEqual(rows[0]['gender'],'men')
        self.assertEqual(rows[0]['discipline'],'teams')
        self.assertEqual(set(rows[0]['fieldEvidence']),{'gender','discipline'})
        before=copy.deepcopy(rows)
        self.assertEqual(self.apply(rows)['appliedCells'],0)
        self.assertEqual(rows,before)
        self.assertEqual(r['apiRequests'],0)
    def test_preserve(self):
        row=dict(self.row,gender='women',discipline='teams')
        original=copy.deepcopy(row)
        self.assertEqual(self.apply([row])['appliedCells'],0)
        self.assertEqual(row,original)
    def test_reject(self):
        for rows in ([self.row,copy.deepcopy(self.row)],
                     [dict(self.row,sourceConflicts=True)],
                     [dict(self.row,supplemental=True)],
                     [dict(self.row,fieldEvidence=None)],
                     [dict(self.row,date='2026-12-08')],
                     [dict(self.row,checkedAt=self.day+'T05:00:00+00:00')]):
            before=copy.deepcopy(rows)
            self.assertEqual(self.apply(rows)['appliedCells'],0)
            self.assertEqual(rows,before)

if __name__=='__main__':unittest.main()
