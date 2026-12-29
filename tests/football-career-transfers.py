"""Regression tests for football profile identity, fees and season attribution."""
import json
from pathlib import Path
import runpy
import unittest

ROOT = Path(__file__).resolve().parents[1]
mod = runpy.run_path(str(ROOT / 'scripts/football-career-transfers.py'))


class Archive(unittest.TestCase):
    def test_link_is_one_to_one_and_date_bound(self):
        match = mod['matching_ids']
        espn = ['999', 'João Félix', '1999-11-10', 'Portugal']
        tm = dict(player_id='111', name='Joao Felix', date_of_birth='1999-11-10 00:00:00',
                  country_of_citizenship='Portugal')
        self.assertEqual(match([espn], [tm])['999'][0]['player_id'], '111')
        self.assertFalse(match([espn], [tm | {'date_of_birth': '1999-11-11'}]))
        self.assertFalse(match([espn], [tm, tm | {'player_id': '112'}]))
        self.assertFalse(match([espn, ['998', *espn[1:]]], [tm]))
        self.assertFalse(match([espn, ['999', espn[1], '2000-11-10', 'Portugal']], [tm]))

    def test_transfer_amount_and_date(self):
        profiles = {'1': dict(tmId='100', dob='1994-01-01', transfers=[])}
        tx = dict(player_id='100', from_club_id='31', to_club_id='50', from_club_name='A',
                  to_club_name='B', transfer_fee='', market_value_in_eur='10000000', transfer_date='2016-05-01')
        mod['attach_transfers'](profiles, [tx, tx, tx | {'transfer_date': '2028-06-01'}])
        history = profiles['1']['transfers']
        self.assertEqual(len(history), 1)
        self.assertIsNone(history[0]['feeEur'])
        self.assertEqual(mod['euro']('0.000'), 0)
        self.assertEqual(mod['euro']('18500000.000'), 18500000)
        self.assertIsNone(mod['euro']('NaN'))
        self.assertIsNone(mod['euro']('-1'))

    def test_competition_boundaries(self):
        year = mod['season_year']
        self.assertEqual(year(dict(date='2024-02-25', season='2022', competition_id='CGB')), 2023)
        self.assertEqual(year(dict(date='2020-07-20', season='2019', competition_id='GB1')), 2019)
        self.assertEqual(year(dict(date='2025-12-14', season='2025', competition_id='MLS1')), 2025)
        self.assertIsNone(year(dict(date='2021-09-22', season='2025', competition_id='UKRS')))

    def test_appearance_requires_correct_club_and_participation(self):
        players = {'1': dict(tmId='2', dob='1997-12-08')}
        game = dict(game_id='8', date='2021-02-01', competition_type='domestic_cup',
                    competition_id='FAC', home_club_goals='1', away_club_goals='2', home_club_id='3',
                    away_club_id='4', home_club_name='North', away_club_name='South', season='2020')
        row = dict(player_id='2', date='2021-02-01', game_id='8', competition_id='FAC',
                   player_club_id='3', player_current_club_id='4', goals='1', assists='',
                   minutes_played='68', yellow_cards='1', red_cards='0')
        attach = mod['attach_seasons']
        attach(players, [], [game], [row], {'2': {'3'}})
        self.assertEqual(players['1']['seasons'], [[2020, 'North', 1, 1, None, 68, 1, 0]])
        attach(players, [], [game], [row | {'player_club_id': '4'}, row | {'date': '2022-02-01'}], {'2': {'3'}})
        self.assertEqual(players['1']['seasons'], [])
        attach(players, [], [game | {'competition_type': 'national_team_competition'}], [row], {'2': {'3'}})
        self.assertEqual(players['1']['seasons'], [])

    def test_published_release(self):
        packet = mod['read'](ROOT / 'data/football-profiles/transfers.json.gz')
        players = packet['players']
        self.assertEqual(len(players), len({v['tmId'] for v in players.values()}))
        for p in players.values():
            self.assertTrue(mod['valid_day'](p['dob']))
            self.assertTrue(all(p['dob'] < tx['date'] <= packet['asOf'] for tx in p['transfers']))
            self.assertTrue(p['heightCm'] is None or 130 <= p['heightCm'] <= 230)
        ryan = players['274632']
        self.assertFalse(any(r[1] == 'PSV Eindhoven' or (r[1] == 'Liverpool FC' and r[0] < 2023) for r in ryan['seasons']))
        self.assertTrue(any(r[:3] == [2023, 'Liverpool FC', 38] for r in ryan['seasons']))
        self.assertTrue(any(t['date'] == '2017-07-01' and t['feeEur'] == 42000000 for t in players['173896']['transfers']))


if __name__ == '__main__':
    unittest.main()
