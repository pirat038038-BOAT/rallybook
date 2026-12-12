"""Verify Scores24 title-level recovery and archive evidence guards."""
from copy import deepcopy
from datetime import datetime, timezone
from pathlib import Path
import runpy
import unittest

ROOT = Path(__file__).resolve().parents[1]
T = runpy.run_path(str(ROOT / 'scripts/badminton-title-level.py'))
Q = runpy.run_path(str(ROOT / 'scripts/badminton-data-quality.py'))
NOW = datetime(2026, 12, 12, 10, tzinfo=timezone.utc)


def fixture(title='Slovenia Future Series, MD'):
    source = 'https://scores24.live/en/badminton/m-10-12-2026-first-second'
    slug = 'slovenia-future-series-md'
    return dict(id='scores24-badminton-123', provider='Scores24', source=source,
                competition=title, date='2026-12-10', time='00:30', start='2026-12-09T17:30:00Z',
                checkedAt='2026-12-10T09:00:00Z', aId='111', bId='222', gender='men',
                discipline='doubles', status='completed', score=['2','1'], winner=1,
                periodScores=[[21,18,21],[16,21,17]],
                sourceContexts=[dict(provider='Scores24', providerMatchId='123', teamIds=['111','222'],
                                     sourceTeamIds=['111','222'], source=source, leagueSlug=slug,
                                     leagueName=title, tableKey='Scores24|badminton|'+slug)])


def level_gap(r):
    return next(c for c in Q['column_gaps']([r],NOW.isoformat()) if c['column']=='tournamentLevel')['missing']


class TournamentLevelRecovery(unittest.TestCase):
    def test_positive_is_metadata_only(self):
        row = fixture()
        original = deepcopy(row)
        self.assertEqual(level_gap(row), 1)
        self.assertTrue(T['attach'](row,row,NOW))
        self.assertEqual(T['retained_level'](row,NOW), 'Future Series')
        self.assertEqual(level_gap(row), 0)
        self.assertEqual({k:v for k,v in row.items() if k!='tournamentTitleLevel'}, original)
        self.assertFalse(T['attach'](row,row,NOW))

    def test_explicit_year_and_level_boundaries(self):
        for title in ('Odisha Masters 2024, MS','Malaysia Super 100 2024, MS',
                      'Generic Open, MD', 'Malaysia Super 250, MD', 'Super 100 Qualifying'):
            self.assertIsNone(T['source_proof'](fixture(title), NOW), title)
        for title, expected in [('Malaysia Super 100 2026, MD','Super 100'),
                                ('World Tour Finals 2026 Mixed Doubles','World Tour Finals'),
                                ('Turkiye International Challenge, MS','International Challenge')]:
            self.assertEqual(T['source_proof'](fixture(title),NOW)['level'],expected)

    def test_match_proof_rejects_conflicts(self):
        bad_rows = [dict(sourceConflicts=True), dict(supplemental=True), dict(kickoffConfirmed=False),
                    dict(checkedAt='2026-12-15T00:00:00Z'), dict(time='01:30'),
                    dict(alsoReportedBy=[{'mappingConflict':True}]), dict(bId='111')]
        for patch in bad_rows:
            row = {**fixture(), **patch}
            self.assertFalse(T['attach'](row,row,NOW), patch)
        for key, value in [('providerMatchId','456'),('sourceTeamIds',['222','111']),
                           ('leagueName','Different Open'),('tableKey','Scores24|football|other')]:
            row = fixture()
            row['sourceContexts'][0][key] = value
            self.assertFalse(T['attach'](row,row,NOW), key)

    def test_archive_requires_the_exact_selected_source(self):
        raw = fixture()
        canonical = {k:v for k,v in raw.items() if k!='sourceContexts'}
        self.assertTrue(T['attach'](canonical,raw,NOW))
        self.assertEqual(level_gap(canonical),0)
        self.assertIsNone(T['retained_level']({**canonical,'date':'2026-12-11'},NOW))
        other = {k:v for k,v in raw.items() if k!='sourceContexts'}
        other['id'] = 'scores24-badminton-124'
        self.assertFalse(T['attach'](other,raw,NOW))


if __name__ == '__main__':
    unittest.main()
