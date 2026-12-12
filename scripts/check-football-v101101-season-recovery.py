"""Regression tests for the archive-first Scores24 season projection."""
from copy import deepcopy
import datetime as dt
import gzip
import json
from pathlib import Path
import runpy
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
M = runpy.run_path(str(ROOT / 'scripts/football-v101101-season-recovery.py'))
DAY = '2026-12-12'
START = '2026-12-11T17:15:00Z'
CHECKED = '2026-12-12T07:00:00Z'
NOW = dt.datetime.fromisoformat('2026-12-12T09:00:00Z')
LEAGUE = 'turkey-super-lig'
SLUG = 'fixture-alpha-beta'
MATCH = 'ts_example'
SEASON = 'Super Lig 2026-2027'
SOURCE = 'https://scores24.live/en/soccer/m-' + SLUG


def fixture():
    result = dict(slug=SLUG, matchDate=START, sportSlug='soccer',
                  teams=[{'slug':'alpha', 'id':None}, {'slug':'beta', 'id':'202'}],
                  resultScore='2:1')
    tables = [dict(provider='Scores24', teamId=tid, slug=slug, season=SEASON, gender='men',
                   scope='Super Lig 26/27', checkedAt=CHECKED, basis='latest_verified_table',
                   source=f'https://scores24.live/en/soccer/l-{LEAGUE}/standings',
                   recentMatches=[deepcopy(result)], rank=rank, played=15)
              for tid, slug, rank in [('101','alpha',10), ('202','beta',12)]]
    return dict(id='scores24-football-'+MATCH, provider='Scores24', date=DAY, time='00:15',
                start=START, checkedAt=CHECKED, aId='101', bId='202', source=SOURCE,
                competition='Super Lig', gender='', score=['2','1'], winner=1, status='completed',
                standings=tables, prices=[1.5,3.4], priceInfo={'checkedAt':CHECKED},
                fieldEvidence={'country':{'source':'previous verified source'}},
                sourceContexts=[dict(provider='Scores24', providerMatchId=MATCH, source=SOURCE,
                                     teamIds=['101','202'], sourceTeamIds=['101','202'], leagueName='Super Lig',
                                     leagueSlug=LEAGUE, tableKey='Scores24|football|'+LEAGUE)])


def board(*rows):
    return {DAY:dict(sport='football', date=DAY, matches=list(rows))}


class SeasonRecovery(unittest.TestCase):
    def test_fill_exact_membership_without_transferring_statistics(self):
        row = fixture()
        before = deepcopy(row)
        patches, audit = M['plan'](board(row), NOW)
        self.assertEqual(row, before)
        _, after = patches[row['id']]
        self.assertEqual(after['season'], SEASON)
        self.assertEqual(after['fieldEvidence']['season']['teamIds'], ['101','202'])
        # Here the table was observed after kickoff. Membership can be
        # established by the indexed fixture, but every stat stays untouched.
        self.assertEqual({k:v for k,v in after.items() if k not in ('season','fieldEvidence')},
                         {k:v for k,v in before.items() if k != 'fieldEvidence'})
        self.assertEqual(after['fieldEvidence']['country'], before['fieldEvidence']['country'])
        self.assertEqual((audit['seasonFieldsBefore'],audit['seasonFieldsAfter'],audit['networkRequests']), (0,1,0))
        self.assertEqual(M['plan'](board(after), NOW)[0], {})

    def test_block_ambiguity_preexisting_season_and_unconfirmed_kickoff(self):
        row = fixture()
        self.assertFalse(M['plan'](board(row,row), NOW)[0])
        for existing in ('Super Lig 2025-2026', SEASON):
            self.assertFalse(M['plan'](board(dict(row, season=existing)), NOW)[0])
        for patch in (dict(kickoffConfirmed=False), dict(time='00:30'), dict(sourceConflicts=True),
                      dict(supplemental=True), dict(fieldEvidence={'season': {'source':'other receipt'}}),
                      dict(checkedAt='2026-12-13T00:00:00Z'), dict(gender='women')):
            self.assertFalse(M['plan'](board({**row,**patch}), NOW)[0], patch)

    def test_reject_wrong_source_match_order_league_and_kickoff(self):
        for field, value in [('providerMatchId','ts_different'), ('sourceTeamIds',['202','101']),
                             ('tableEligible',False), ('tableKey','Scores24|football|other')]:
            row = fixture()
            row['sourceContexts'][0][field] = value
            self.assertIsNone(M['proof'](row, DAY, NOW))
        for field, value in [('matchDate','2026-12-11T17:16:00Z'), ('sportSlug','basketball'),
                             ('teams',[{'slug':'beta'},{'slug':'alpha'}]), ('slug','other')]:
            row = fixture()
            row['standings'][1]['recentMatches'][0][field] = value
            self.assertIsNone(M['proof'](row, DAY, NOW))
        row = fixture()
        row['standings'][0]['recentMatches'].append(deepcopy(row['standings'][0]['recentMatches'][0]))
        self.assertIsNone(M['proof'](row, DAY, NOW))

    def test_receipts_agree_and_contain_an_explicit_edition(self):
        for field, value in [('scope','other'), ('checkedAt','2026-12-12T07:02:00Z'),
                             ('teamId','203'), ('source','https://scores24.live/en/soccer/l-other/standings'),
                             ('gender','women')]:
            row = fixture()
            row['standings'][0][field] = value
            self.assertIsNone(M['proof'](row, DAY, NOW))
        for season in ('2025-2027', '2025-2026 Season 2027', '2026/27', '2026–2028', '2025'):
            row = fixture()
            for s in row['standings']:
                s['season'] = season
            self.assertIsNone(M['proof'](row, DAY, NOW))

    def test_isolated_apply_changes_only_the_football_fixture(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            fp = root / 'dist/sports-daily/football' / (DAY + '.json.gz')
            other = root / 'dist/sports-daily/basketball' / (DAY + '.json.gz')
            fp.parent.mkdir(parents=True)
            other.parent.mkdir()
            other.write_bytes(b'existing basketball snapshot')
            before = board(fixture())
            raw = gzip.compress(json.dumps(before[DAY]).encode())
            fp.write_bytes(raw)
            patches, _ = M['plan'](before, NOW)
            self.assertEqual(fp.read_bytes(), raw)
            M['R']['write_plan'](root, before, patches)
            fixture_after = json.loads(gzip.decompress(fp.read_bytes()))['matches'][0]
            self.assertEqual(fixture_after['season'], SEASON)
            self.assertEqual(other.read_bytes(), b'existing basketball snapshot')


if __name__ == '__main__':
    unittest.main()
