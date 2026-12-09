import copy
import datetime as dt
import pathlib
import runpy
import unittest

M = runpy.run_path(str(pathlib.Path(__file__).with_name('football-v102-recovery-preview.py')))

class Preview(unittest.TestCase):
    def setUp(self):
        self.day = '2026-12-09'
        self.now = dt.datetime.fromisoformat('2026-12-09T03:00:00+00:00')
        self.row = dict(id='beta-football-1', date=self.day, provider='Betapilive',
            country='England', countryBasis='league', competition='England. Premier League',
            a='Club A', b='Club B', aId=11, bId=12,
            start='2026-12-09T10:00:00+00:00', checkedAt='2026-12-09T02:00:00+00:00',
            source='https://example.com/fixture')

    def report(self, rows):
        return M['preview'](rows, self.day, self.now)

    def test_missing_only(self):
        rows = [self.row]
        before = copy.deepcopy(rows)
        result = self.report(rows)
        self.assertEqual({c['field']:c['value'] for c in result['changes']},
                         {'gender':'men', 'discipline':'teams'})
        self.assertEqual(rows, before)
        self.assertEqual(result['writes'], 0)
        self.assertEqual(result['apiRequests'], 0)

    def test_existing_and_ambiguous(self):
        row = {**self.row, 'gender':'women', 'discipline':'teams'}
        self.assertEqual(self.report([row])['proposedCells'], 0)
        row = {**self.row, 'competition':'Unknown League', 'discipline':'teams'}
        self.assertEqual(self.report([row])['unresolved'], {'gender':1})

    def test_excluded_and_future(self):
        for rows in ([self.row, self.row], [{**self.row, 'sourceConflicts':True}],
                     [{**self.row, 'supplemental':True}],
                     [{**self.row, 'date':'2026-12-08'}],
                     [{**self.row, 'checkedAt':'2026-12-09T04:00:00+00:00'}]):
            self.assertEqual(self.report(rows)['proposedCells'], 0)

if __name__ == '__main__':
    unittest.main()
