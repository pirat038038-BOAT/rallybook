import copy
import datetime as dt
import pathlib
import runpy
import unittest

M = runpy.run_path(str(pathlib.Path(__file__).with_name('football-v103-cross-source-preview.py')))

class Preview(unittest.TestCase):
    def setUp(self):
        self.day = '2026-12-09'
        self.now = dt.datetime.fromisoformat('2026-12-09T03:00:00+00:00')
        self.a = dict(id='beta-football-1', provider='Betapilive', date=self.day,
            competition='Test League', a='Club A', b='Club B', gender='men',
            start='2026-12-09T10:00:00+00:00', checkedAt='2026-12-09T02:00:00+00:00',
            source='https://example.com/a')
        self.b = dict(self.a, id='score-football-2', provider='Scores24',
            country='England', countryBasis='league', round='Round 1',
            source='https://example.com/b')
    def report(self, rows):
        return M['preview'](rows, self.day, self.now)
    def test_fill(self):
        rows = [self.a, self.b]
        original = copy.deepcopy(rows)
        r = self.report(rows)
        self.assertEqual(r['proposedCells'], 2)
        self.assertEqual(r['coverage']['country'], dict(before=1, after=2, eligible=2))
        self.assertEqual(rows, original)
        self.assertEqual(r['writes'], 0)
    def test_conflict(self):
        r = self.report([dict(self.a, round='Round 2'), self.b])
        self.assertEqual(len(r['roundConflictIds']), 2)
        self.assertEqual(r['coverage']['round']['after'], 0)
        self.assertFalse(any(c['field']=='round' for c in r['changes']))
    def test_rejections(self):
        for rows in ([self.a, self.a, self.b],
                     [self.a, dict(self.b, gender='women')],
                     [self.a, dict(self.b, checkedAt='2026-12-09T04:00:00+00:00')],
                     [self.a, dict(self.b, sourceConflicts=True)]):
            self.assertEqual(self.report(rows)['proposedCells'], 0)

if __name__ == '__main__':
    unittest.main()
