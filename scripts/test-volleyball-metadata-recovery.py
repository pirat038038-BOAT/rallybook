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
    def test_duplicate_ids_across_distinct_fixtures(self):
        other = row(a='Gamma', b='Delta')
        self.assertEqual(M['recover']([row(), other], [match()], CHECKED), 0)
        extra = match(team_a={'id':'tm_c','name':'Gamma'}, team_b={'id':'tm_d','name':'Delta'})
        self.assertEqual(M['recover']([row()], [match(), extra], CHECKED), 0)

    def test_bad_evidence_and_markup_isolated(self):
        bad = row(id='bad', fieldEvidence=True)
        good = row(id='good', start='2026-12-01T03:00:00Z')
        extra = match(id='mt_b', start_utc=good['start'], round='<invalid>')
        self.assertEqual(M['recover']([bad, good], [match(), extra], CHECKED), 1)
        self.assertNotIn('round', bad)
        self.assertNotIn('round', good)
        self.assertEqual(good['pool'], 'Pool A')

    def test_placeholder_metadata_recovery(self):
        r = row(gender='unknown', discipline='ยังไม่ยืนยัน', round='TBD', pool='—')
        self.assertEqual(M['recover']([r], [match()], CHECKED), 0)
        self.assertEqual(M['recover']([r], [match()], CHECKED, True), 4)
        self.assertEqual((r['gender'], r['discipline'], r['round'], r['pool']), ('women', 'teams', 'Semifinals', 'Pool A'))
        self.assertEqual(r['fieldEvidence']['round']['provider'], 'VolleyballAPI')

    def test_provider_placeholders_are_not_recovered(self):
        r = row(round='TBD', pool=None)
        self.assertTrue(M['needs_metadata'](r))
        self.assertEqual(M['recover']([r], [match(round='unknown', pool='ไม่มีข้อมูล')], CHECKED), 0)
        self.assertNotIn('fieldEvidence', r)


    def test_identity_whitespace_normalization(self):
        r=row(a='Alpha\u00a0 Club',competition='Example   League')
        m=match(team_a={'id':'tm_a','name':'Alpha Club'})
        self.assertEqual(M['recover']([r],[m],CHECKED),2)
        self.assertEqual(r['a'],'Alpha\u00a0 Club')

    def test_identity_normalization_does_not_guess(self):
        m=match(team_a={'id':'tm_a','name':'Alpha Club'})
        for r in (row(a='AlphaClub'),row(a='Alpha Club U21'),row(a={'name':'Alpha Club'})):
            self.assertEqual(M['recover']([r],[m],CHECKED),0)
        self.assertEqual(M['recover']([row(a='Alpha Club'),row(id='other',a='Alpha  Club')],[m],CHECKED),0)

if __name__ == '__main__':
    unittest.main()
