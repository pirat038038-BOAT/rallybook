"""Offline handball attribution, identity and duplicate guards."""
from pathlib import Path
import runpy
import unittest

hb = runpy.run_path(str(Path(__file__).resolve().parents[1]/'scripts/history-handball.py'))
season = 'German 1 Bundesliga Handball Women'
start = '2026-08-29T15:00:00Z'
day = '2026-08-29'
now = hb['UTIL']['instant']('2026-08-30T05:00:00Z')
event = ['3821575', day, start, 'Germany', season, 'Blomberg-Lippe', 'Frisch Auf Göppingen',
         37, 34, [1.06, 17.89, 11.0]]
game = dict(id='aiscore-handball-jek3wap4441a97o', date=day, start=start, status='completed',
            score='37 - 34', winner='a', a='HSG Blomberg-Lippe', b='FRISCH AUF Goppingen',
            aId='jek3wav686fd7o2', bId='63kvxaxmgzsp7ez', provider='AiScore',
            source=hb['AISCORE']+'r8lk23ae6eb0q36')


class Handball(unittest.TestCase):
    def test_exact_join(self):
        row = dict(game)
        self.assertEqual(hb['join']({'g':[row]}, [event], now), 1)
        self.assertEqual(row['priceMatchId'], event[0])
        self.assertEqual(row['prices'], event[-1])
        self.assertEqual(row['matchSource'], game['source'])
        self.assertEqual(row['provider'], hb['PROVIDER'])
        self.assertEqual(row['phase'], 'archive')
        self.assertNotIn('at', row)
        self.assertEqual(hb['join']({'g':[row]}, [event], now), 0)

    def test_incomplete_or_conflicting(self):
        for change in (dict(aId=None), dict(bId='other'), dict(a='Blomberg-Lippe'), dict(b='Other'),
                       dict(score='37 - 33'), dict(winner='b'), dict(source=hb['AISCORE']+'else'),
                       dict(status='pending'), dict(prices=[1.42, 7, 3]), dict(sourceConflicts=True),
                       dict(start='2026-08-29T15:01:00Z'), dict(et=True)):
            row = dict(game, **change)
            self.assertEqual(hb['join']({'g':[row]}, [event], now), 0, change)
            self.assertEqual(row, dict(game, **change))

    def test_ambiguity_and_market(self):
        self.assertEqual(hb['join']({'g':[game, dict(game)]}, [event], now), 0)
        for offers in ([event, event], [event, ['321']+event[1:]], [event[:-1]+[[1.46, 2.3]]]):
            self.assertEqual(hb['join']({'g':[game]}, offers, now), 0)
        self.assertEqual(hb['apply']('TN', {}, {'g':[game]}, now), 0)

    def test_distinct_clubs_per_competition(self):
        for _, aliases in hb['ALIASES'].values():
            self.assertEqual(len(set(id_ for _,id_ in aliases.values())), len(aliases))


if __name__ == '__main__':
    unittest.main()
