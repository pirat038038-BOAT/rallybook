import runpy
import unittest
from pathlib import Path
M = runpy.run_path(str(Path(__file__).with_name('volleyball-metadata-recovery.py')))
CHECKED = '2026-12-01T02:00:00Z'
def row(**kw):
    return dict(dict(id='local', a='Alpha', b='Beta', competition='Example League', start='2026-12-01T01:00:00Z', gender='women', discipline='teams'), **kw)
def match(**kw):
    return dict(dict(id='mt_a', discipline='indoor', gender='women', competition={'id':'cp_a','name':'Example League'}, start_utc='2026-12-01T01:00:00Z', team_a={'id':'tm_a','name':'Alpha'}, team_b={'id':'tm_b','name':'Beta'}, round='Semifinals', pool='Pool A'), **kw)
class Tests(unittest.TestCase):
    def test_round_pool(self):
        r = row()
        self.assertEqual(M['recover']([r], [match()], CHECKED), 2)
        self.assertEqual(r['round'], 'Semifinals')
        self.assertEqual(r['fieldEvidence']['pool']['checkedAt'], CHECKED)
    def test_unknown_gender_requires_complete_page(self):
        r = row(gender='', discipline='')
        self.assertEqual(M['recover']([r], [match()], CHECKED), 0)
        self.assertEqual(M['recover']([r], [match()], CHECKED, True), 4)
        self.assertEqual(r['gender'], 'women')
    def test_no_overwrite(self):
        r = row(round='Final', pool='B')
        self.assertEqual(M['recover']([r], [match()], CHECKED), 0)
        self.assertEqual(r['round'], 'Final')
    def test_wrong_scope(self):
        for r in (row(gender='men'), row(competition='Other'), row(start='2026-12-01T01:01:00Z'), row(discipline='beach'), row(sourceConflicts=['disputed'])):
            self.assertEqual(M['recover']([r], [match()], CHECKED, True), 0)
    def test_ambiguous(self):
        self.assertEqual(M['recover']([row(), row(id='another')], [match()], CHECKED), 0)
        self.assertEqual(M['recover']([row()], [match(), match(id='mt_b')], CHECKED), 0)
    def test_reverse_order(self):
        r = row(a='Beta', b='Alpha')
        self.assertEqual(M['recover']([r], [match()], CHECKED), 2)
        self.assertEqual(r['a'], 'Beta')
if __name__ == '__main__':
    unittest.main()
