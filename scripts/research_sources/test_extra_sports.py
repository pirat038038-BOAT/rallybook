"""Offline tests. Public downloads are never required to inspect the delivered files."""
import datetime as dt
import gzip
import json
import unittest
from collections import Counter

if __package__:
    from . import extra_sports as extra
else:
    import extra_sports as extra


class ExtraSports(unittest.TestCase):
    def test_set_winner_order_and_deuce(self):
        valid=extra.valid_periods
        self.assertTrue(valid('beachvolleyball',[1,2],[[21,9],[20,22],[15,17]]))
        self.assertFalse(valid('beachvolleyball',[2,1],[[21,0],[21,15],[12,15]]))
        self.assertFalse(valid('beachvolleyball',[2,0],[[21,20],[21,18]]))
        self.assertTrue(valid('tabletennis',[3,0],[[11,9],[12,10],[11,8]]))
        self.assertFalse(valid('tabletennis',[3,0],[[11,9],[11,10],[11,8]]))

    def test_period_score_totals(self):
        self.assertEqual(extra.increments([[1,0],[3,1],[6,2]]),[[1,0],[2,1],[3,1]])
        self.assertEqual(extra.increments([[1,0],[0,1]]),[])
        self.assertFalse(extra.valid_periods('americanfootball',[6,3],[[0,0],[3,0],[3,0],[0,3],[0,0]]))
        self.assertTrue(extra.valid_periods('hockey',[2,1],[[1,0],[0,1],[0,0],[1,0]]))
        self.assertIsNone(extra.pair([True,2]))

    def test_prices_are_decimal_and_home_aligned(self):
        row=dict(home_moneyline='-200',away_moneyline='150',spread_line='3.5',
                 home_spread_odds='-110',away_spread_odds='-115',total_line='42.5',
                 over_odds='-125',under_odds='110')
        stamp='2025-09-06T22:45:07Z'
        ml,ah,ou=extra.nfl_quotes(row,stamp)
        self.assertEqual(ml['prices'],[1.5,2.5])
        self.assertEqual(ah['line'],-3.5)
        self.assertEqual(ou['prices'],[1.8,2.1])
        self.assertEqual(extra.nfl_quotes({'home_moneyline':'101'},stamp),[])
        self.assertIsNone(extra.decimal_odds('0'))

    def test_delivered_files(self):
        for sport in extra.SPORTS:
            with self.subTest(sport=sport):
                path=extra.DIST/'research-data'/f'deep-{sport}.json.gz'
                self.assertLess(path.stat().st_size,3_700_000)
                doc=json.loads(gzip.decompress(path.read_bytes()))
                self.assertEqual((doc['schema'],doc['sport']),(1,sport))
                self.assertIsNotNone(dt.datetime.fromisoformat(doc['generatedAt']).tzinfo)
                self.assertTrue(doc['sources'])
                for source in doc['sources']:
                    self.assertTrue(source['url'].startswith('https://') and source['name'] and source['note'])
                rows=doc['rows']
                self.assertGreater(len(rows),100)
                self.assertTrue(any(r['periods'] for r in rows))
                self.assertEqual(len({r['id'] for r in rows}),len(rows))
                for r in rows:
                    self.assertEqual(dt.date.fromisoformat(r['date']).isoformat(),r['date'])
                    self.assertIn(r['home'],('a','b','neutral','unknown'))
                    self.assertIn(r['kind'],('league','cup','tournament','unknown'))
                    self.assertTrue(r['league'] and r['provider'] and r['a'] and r['b'])
                    self.assertNotEqual(r['ak'],r['bk'])
                    self.assertTrue(all(r[k].startswith(r['provider']+'|'+sport+'|') for k in ('ak','bk')))
                    self.assertEqual(extra.pair(r['score']),r['score'])
                    if r['periods']:
                        self.assertTrue(extra.valid_periods(sport,r['score'],r['periods']))
                    if r['provider']=='Scores24':
                        self.assertEqual((r['quotes'],r['home']),([], 'unknown'))
                    if r.get('finish')=='Penalty' or 'x' in ''.join(r.get('inningLines',[])):
                        self.assertEqual(r['periods'],[])
                    for q in r['quotes']:
                        self.assertEqual((q['phase'],q['period']),('snapshot','ft'))
                        self.assertLess(dt.datetime.fromisoformat(q['at']),dt.datetime.fromisoformat(r['start']))
                        self.assertTrue(all(price>1 for price in q['prices']))
                if sport=='americanfootball':
                    markets=Counter(q['market'] for r in rows for q in r['quotes'])
                    self.assertEqual(set(markets),{'ml','ah','ou'})
                if sport=='baseball':
                    self.assertTrue(any(extra.RETRO_NOTICE in s['note'] for s in doc['sources']))


if __name__=='__main__':
    unittest.main()
