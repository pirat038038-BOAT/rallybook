"""Offline contract tests for the team box-score and odds bridge."""
import tempfile
from pathlib import Path
import unittest
from unittest import mock

if __package__:
    from . import free_america as fa
else:
    import free_america as fa


def offer(**opts):
    return dict(dict(market='moneyline', price_type='open', bookmaker='Example', line='',
                     home_american='150', home_odds='2.5', away_american='-200', away_odds='1.5'), **opts)


class TeamFeedTests(unittest.TestCase):
    def test_only_published_opens_and_closes_pair(self):
        a = fa.valid_odds(offer(), 'mlb')
        b = fa.valid_odds(offer(price_type='close'), 'mlb')
        self.assertEqual([a['phase'], b['phase']], ['archiveOpen', 'archiveClose'])
        self.assertEqual(a['prices'], [2.5, 1.5])
        self.assertIsNone(a['at'])
        self.assertTrue(fa.paired([a, b]))
        self.assertFalse(fa.paired([a, dict(b, book='Other')]))
        self.assertFalse(fa.paired([a, dict(b, line=2)]))
        self.assertFalse(fa.paired([a, dict(b, market='ah')]))
        self.assertIsNone(fa.valid_odds(offer(price_type='last_listed'), 'mlb'))
        self.assertIsNone(fa.valid_odds(offer(home_odds='1.5'), 'nfl'))

    def test_replaying_a_partial_market_never_adds_duplicate_quotes(self):
        row = {'quotes': []}
        opening = fa.valid_odds(offer(), 'nfl')
        closing = fa.valid_odds(offer(price_type='close'), 'nfl')
        fa.add_prices(row, [opening])
        fa.add_prices(row, [dict(opening, prices=[2.4, 1.6]), closing])
        fa.add_prices(row, [opening, closing])
        self.assertEqual(row['quotes'], [opening, closing])

    def test_odds_decimal_is_not_a_handicap(self):
        for invalid in ('', '1.17', 'NaN', '-200', '1e999'):
            self.assertIsNone(fa.valid_odds(offer(market='spread', line=invalid), 'mlb'))
        self.assertEqual(fa.valid_odds(offer(market='spread', line='-1.5'), 'mlb')['line'], -1.5)
        total = offer(market='total', line='9.5', over_american='-125', under_american='100',
                      over_odds='1.8', under_odds='2')
        self.assertEqual(fa.valid_odds(total, 'mlb')['prices'], [1.8, 2])
        self.assertIsNone(fa.valid_odds(dict(total, line='-9'), 'mlb'))

    def test_match_requires_sides_date_and_both_scores(self):
        r = dict(a='Chicago Bulls', b='LA Clippers', date='2025-03-01', start='2025-03-02T01:00Z', score=[102, 99])
        k = fa.identity('nba', r)
        self.assertEqual(k, ('2025-03-02', 'Chicago Bulls', 'Los Angeles Clippers', (102, 99)))
        self.assertNotEqual(k, fa.identity('nba', dict(r, score=[99, 102])))
        self.assertNotEqual(k, fa.identity('nba', dict(r, a=r['b'], b=r['a'])))
        self.assertIsNone(fa.index([r, r], lambda x: fa.identity('nba', x))[k])

    def test_zero_observed_is_not_missing(self):
        pair = [{'a': '0', 'b': '19', 'c': '-2'}, {'a': '3', 'b': '', 'c': '3'}]
        self.assertEqual(fa.stat_pairs(pair, {'hits': 'a', 'outs': 'b', 'rushingYards': 'c'}),
                         {'hits': [0, 3], 'rushingYards': [-2, 3]})

    def test_unavailable_provider_is_flagged_instead_of_an_unchanged_success(self):
        with tempfile.TemporaryDirectory() as folder:
            with mock.patch.object(fa, 'download', side_effect=OSError):
                self.assertIs(fa.refresh(Path(folder), 'mlb', []), False)

    def test_refresh_does_not_replace_archived_values(self):
        with tempfile.TemporaryDirectory() as folder:
            base = [{'id': 'mlb-A', 'quotes': ['keep']}]
            incoming = [dict(id='mlb-A', date='2019-01-01', quotes=[]),
                        dict(id='mlb-B', date='2019-01-01'), dict(id='mlb-B', date='2019-01-01'),
                        dict(id='mlb-C', date='2999-01-01'), dict(id='mlb-D', date='2019-01-01')]
            with mock.patch.object(fa, 'download'), mock.patch.object(fa, 'season_rows', return_value=incoming):
                fa.refresh(Path(folder), 'mlb', base)
                fa.refresh(Path(folder), 'mlb', base)
            self.assertEqual([v['id'] for v in base], ['mlb-A', 'mlb-D'])
            self.assertEqual(base[0]['quotes'], ['keep'])


if __name__ == '__main__':
    unittest.main()
