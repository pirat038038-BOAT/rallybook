"""Offline archive conversion checks using only synthetic source records."""
import gzip
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

if __package__:
    from . import multisport_archive as archive
else:
    import multisport_archive as archive


def record(**fields):
    row = dict(match_id='133', home_team='Jane Doe', away_team='Anna Jones',
               league='WTA Cup', country='Test', kickoff_utc='2026-01-20T20:30:00Z',
               final_score='2:1', home_score='2', away_score='1', outcome='H',
               score_breakdown='(7:6<sup>4</sup>, 1:6, 6:3)', match_url='',
               odds_home='1.65', odds_away='2.25', odds_draw='')
    return {**row, **fields}


class MultisportArchiveTests(unittest.TestCase):
    def test_racket_source_metadata_and_bangkok_day(self):
        row = archive.game(record(), 'tennis')
        self.assertEqual((row['date'], row['time']), ('2026-01-21', '03:30'))
        self.assertEqual(row['periods'], [[7, 6], [1, 6], [6, 3]])
        self.assertEqual((row['home'], row['discipline'], row['gender'], row['country']),
                         ('unknown', 'singles', 'women', ''))
        self.assertEqual(row['source'], archive.SITE)
        self.assertEqual(row['ak'], archive.game(record(country='Elsewhere'), 'tennis')['ak'])
        doubles = archive.game(record(home_team='Jane Doe / Amy West',
                                      away_team='Anna Jones / Meg John'), 'tennis')
        self.assertEqual(doubles['discipline'], 'doubles')
        self.assertNotEqual(row['ak'], doubles['ak'])

    def test_quarantine_mismatched_sides_dates_and_results(self):
        for changes in (
            dict(match_id=''), dict(away_team=' JANE  DOE '), dict(league='<a>'),
            dict(kickoff_utc='2026-01-20T20:30:00'), dict(kickoff_utc='2027-01-20T20:30:00Z'),
            dict(final_score='scheduled'), dict(home_score='3'), dict(outcome='A'),
            dict(score_breakdown=''), dict(score_breakdown='(6:4, 6:4, 5:7)'),
            dict(score_breakdown='(6:3, 1:1, 6:4)'),
        ):
            with self.subTest(changes=changes):
                self.assertIsNone(archive.game(record(**changes), 'tennis'))

    def test_combat_needs_unique_winner_no_invented_score(self):
        event = archive.game(record(final_score='Jones A. - 2nd Round TKO'), 'mma')
        self.assertEqual((event['outcome'], event['round'], event['method']), ('l', '2', 'TKO'))
        self.assertIsNone(event['score'])
        self.assertEqual(event['periods'], [])
        self.assertIsNone(archive.winner('Doe J. win', 'Jane Doe', 'John Doe'))
        for title in ('No Contest', 'Doe J. - Decision overturned', 'Doe F. win',
                      'Jones A. - Decision draw', 'Doe J. - Unknown'):
            with self.subTest(title=title):
                self.assertIsNone(archive.game(record(final_score=title), 'boxing'))

    def test_hockey_draw_market_uses_only_regulation(self):
        row = record(final_score='3:2 OT', score_breakdown='(2:2) (1:0, 1:0, 0:2, 1:0)',
                     odds_home='2.25', odds_draw='3.5', odds_away='3.2',
                     home_score='3', away_score='2', league='Hockey')
        regulation = archive.game(row, 'hockey')
        final = archive.game({**row, 'odds_draw':'', 'odds_home':'1.4'}, 'hockey')
        self.assertNotEqual(regulation['provider'], final['provider'])
        self.assertEqual(regulation['score'], [2, 2])
        self.assertEqual(regulation['periods'], [[1, 0], [1, 0], [0, 2]])
        self.assertEqual(final['score'], [3, 2])
        self.assertEqual(len(final['periods']), 4)
        three, = regulation['quotes']
        two, = final['quotes']
        self.assertEqual((three['market'], three['prices']), ('1x2', [2.25, 3.5, 3.2]))
        self.assertEqual((two['market'], two['prices']), ('ml', [1.4, 3.2]))
        for q in [three, two]:
            self.assertEqual(q['phase'], 'archiveClose')
            self.assertIsNone(q['at'])
        for breakdown in ('', '(1:0, 2:1, 0:1)', '(1:0, 1:1, 1:0, 0:1)'):
            self.assertIsNone(archive.game({**row, 'score_breakdown':breakdown}, 'hockey'))

    def test_drop_unreliable_quotes_without_losing_result(self):
        for fields in (dict(odds_draw='3.2'), dict(odds_home='1'), dict(odds_away=''),
                       dict(odds_home='nan'), dict(odds_away='100'), dict(odds_home='1.01')):
            with self.subTest(fields=fields):
                self.assertEqual(archive.game(record(**fields), 'tennis')['quotes'], [])

    def test_team_period_counts_and_totals(self):
        for sport, split, score in [
            ('basketball', '(20:25, 25:20, 17:18)', [62, 63]),
            ('baseball', '(0:0, 1:0, 0:2, 0:0)', [1, 2]),
            ('americanfootball', '(3:0, 0:7, 7:0, 0:7)', [10, 13]),
        ]:
            self.assertEqual(archive.periods(sport, split, score), [])
        split = '(3:0, 0:7, 7:0, 0:7)'
        self.assertEqual(archive.periods('americanfootball', split, [10, 14]),
                         [[3, 0], [0, 7], [7, 0], [0, 7]])

    def test_save_excludes_replayed_ids_or_swapped_sides_in_same_slot(self):
        first = archive.game(record(), 'tennis')
        repeated = {**first, 'time':'03:40'}
        reverse = {**first, 'id':'rev', 'ak':first['bk'], 'bk':first['ak']}
        valid = {**first, 'id':'valid', 'time':'04:30'}
        with tempfile.TemporaryDirectory() as tmp, patch.object(archive, 'DIST', Path(tmp)):
            folder = Path(tmp) / 'research-data'
            folder.mkdir()
            archive.save('trial', 'tennis', [first, repeated, reverse, valid], [])
            doc = json.loads(gzip.decompress((folder / 'trial-tennis.json.gz').read_bytes()))
            self.assertEqual(doc['rows'], [valid])
            with self.assertRaises(ValueError):
                archive.save('trial', 'tennis', [first, reverse], [])


if __name__ == '__main__':
    unittest.main()
