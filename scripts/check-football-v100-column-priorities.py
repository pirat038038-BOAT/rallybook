import datetime as dt
import pathlib
import runpy
import unittest

M = runpy.run_path(str(pathlib.Path(__file__).with_name('football-v100-column-priorities.py')))

class Priorities(unittest.TestCase):
    def setUp(self):
        self.day = '2026-12-09'
        self.now = dt.datetime.fromisoformat('2026-12-09T03:00:00+00:00')
        self.row = dict(id='one', date=self.day, country='England',
            competition='Test League', gender='men', discipline='teams',
            a='A', b='B', status='scheduled', time='17:00',
            start='2026-12-09T10:00:00+00:00')

    def report(self, rows):
        return M['report'](rows, {}, self.day, self.now)

    def test_scope_and_counts(self):
        r = self.report([self.row, {**self.row, 'id':'two', 'gender':'women'},
                         {**self.row, 'id':'three', 'round':'Round 1'}])
        self.assertEqual(r['evaluatedRows'], 3)
        self.assertEqual(r['scopes'], 2)
        gaps = {g['gender']:g for g in r['gaps'] if g['column']=='round'}
        self.assertEqual(gaps['men']['missing'], 1)
        self.assertEqual(gaps['men']['coveragePct'], 50)
        self.assertEqual(gaps['women']['coveragePct'], 0)
        self.assertEqual(r['apiRequests'], 0)
        self.assertTrue(r['advisoryOnly'])

    def test_duplicates_and_exclusions(self):
        r = self.report([self.row, {**self.row, 'gender':'women'},
                         {**self.row, 'id':'two', 'supplemental':True},
                         {**self.row, 'id':'three', 'date':'2026-12-08'}, None])
        self.assertEqual(r['evaluatedRows'], 0)
        self.assertEqual(r['gaps'], [])

    def test_input_unchanged(self):
        import copy
        rows = [self.row]
        before = copy.deepcopy(rows)
        self.report(rows)
        self.assertEqual(rows, before)

if __name__ == '__main__':
    unittest.main()
