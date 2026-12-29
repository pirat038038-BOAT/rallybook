"""Offline checks for the verified professional snooker archive."""
from pathlib import Path
import runpy
import unittest

sn = runpy.run_path(str(Path(__file__).resolve().parents[1] / 'scripts/history-snooker-prices.py'))
now = sn['UTIL']['instant']('2026-12-29T00:00:00Z')
meta = {'k':dict(league='English Open Qual', gender='Unknown')}
game = dict(id='snooker-org-2769-1-2628-67', date='2026-07-25', provider='Snooker.org',
            a='David Grace', b='Deng Haohui', aId='67', bId='2628', winner='a',
            score='4 - 1', status='completed',
            source='https://www.snooker.org/res/index.asp?event=2769#r1')
quote = ['3793885', '2026-07-25', '2026-07-25T12:00:00Z', 'Snooker', 'Snooker',
         'David Grace', 'Haohui Deng', 4, 1, [1.5, 2.44]]


class Snooker(unittest.TestCase):
    def test_reordered_players(self):
        for offer in (quote, quote[:5]+['Haohui Deng', 'David Grace', 1, 4, [2.44, 1.5]]):
            row = dict(game)
            self.assertEqual(sn['join'](meta, {'k':[row]}, [offer], now), 1)
            self.assertEqual(row['prices'], [1.5, 2.44])
            self.assertEqual(row['phase'], 'archive')
            self.assertNotIn('start', row)
            self.assertNotIn('at', row)
            self.assertEqual(sn['join'](meta, {'k':[row]}, [offer], now), 0)

    def test_wrong_event_name_player_score_or_existing_price(self):
        for change in (dict(aId='11'), dict(b='Another'), dict(score='4 - 2'), dict(winner='b'),
                       dict(prices=[1.22, 5.0]), dict(sourceConflicts=True), dict(status='scheduled')):
            row = dict(game, **change)
            self.assertFalse(sn['join'](meta, {'k':[row]}, [quote], now), change)
            self.assertEqual(row, dict(game, **change))
        for change in (dict(league='Junior'), dict(gender='Women'), dict(gender='Mixed')):
            self.assertFalse(sn['join']({'k':dict(meta['k'], **change)}, {'k':[game]}, [quote], now))

    def test_rematches(self):
        twice = [game, dict(game, date='2026-07-26')]
        self.assertFalse(sn['join'](meta, {'k':twice}, [quote], now))
        other = ['11', '2026-07-24', '2026-07-24T12:00:00Z'] + quote[3:]
        self.assertFalse(sn['join'](meta, {'k':[game]}, [quote, other], now))
        self.assertEqual(len(sn['TV_IDS']), len(sn['PLAYERS']))
        self.assertEqual(len(set(sn['TV_IDS'].values())), len(sn['PLAYERS']))


if __name__ == '__main__':
    unittest.main()
