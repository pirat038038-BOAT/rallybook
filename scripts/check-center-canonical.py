"""Run with python3 scripts/check-center-canonical.py. No feeds or archive required."""
from copy import deepcopy
from pathlib import Path
import runpy
import unittest

canonicalize = runpy.run_path(str(Path(__file__).with_name('center-canonical.py')))['canonicalize']


def packet(old, keep, old_year='2026', year='2026'):
    cat = dict(registry=[], leagues={})
    data = dict(registry=[], leagues={}, seasons={})
    for code, season, country, key in [(old, old_year, 'สหรัฐอเมริกา', 'a'), (keep, year, 'United States', 'b')]:
        row = dict(id=code, code=code, sport=code[1:3], gender='Women', kind='League', name='Cup', country=country)
        data['registry'].append(row)
        data['leagues'][code] = dict(row, seasons={season: dict(teams=['East', 'West'])})
        slug = code+'/'+season
        game = dict(id=slug+'/'+key, nativeId=key, code=code, season=season, provider=key,
                    date='2026-11-03', utc='2026-11-03T10:00:00Z', home='East', away='West', ft=[3, 0])
        data['seasons'][slug] = dict(label=season, code=code, rows=[game])
    return cat, data, dict(rows={}), {}


class CanonicalTests(unittest.TestCase):
    def test_merge_keeps_other_fixture_odds_and_old_links(self):
        old, keep = 'XBBFED595496', 'XBB0E98AC085'
        cat, data, prices, stats = packet(old, keep)
        rows = data['seasons'][old+'/2026']['rows']
        rows[0]['periods'] = [[1, 0], [2, 0]]
        rows.append(dict(rows[0], id=old+'/2026/c', nativeId='c', date='2026-11-07',
                         utc='2026-11-07T10:00:00Z', home='West', away='East'))
        prices['rows'] = {k: dict(date='2026-11-03', quotes=[{'book': k}]) for k in ('a', 'b')}
        canonicalize(cat, data, prices, stats)
        self.assertEqual(stats['mergedMatches'], 1)
        self.assertEqual(list(data['leagues']), [keep])
        self.assertEqual(data['leagues'][keep]['country'], 'USA')
        self.assertEqual(data['leagues'][keep]['seasons']['2026']['played'], 2)
        games = data['seasons'][keep+'/2026']['rows']
        self.assertEqual([m['id'] for m in games], [keep+'/2026/b', keep+'/2026/c'])
        self.assertEqual(games[0]['periods'], rows[0]['periods'])
        self.assertEqual([cat['matchAliases'][m['id']] for m in rows], [m['id'] for m in games])
        self.assertEqual(prices['rows']['b']['quotes'], [{'book': 'b'}, {'book': 'a'}])

    def test_same_day_conflict_cancels_entire_fold(self):
        old, keep = 'XBBFED595496', 'XBB0E98AC085'
        for change in [dict(utc='2026-11-03T17:00:00Z'), dict(ft=[2, 1]), dict(home='West', away='East')]:
            with self.subTest(change=change):
                cat, data, prices, stats = packet(old, keep)
                rows = data['seasons'][old+'/2026']['rows']
                rows.append(dict(rows[0], id=old+'/2026/c', nativeId='c', **change))
                before = deepcopy(data['seasons'])
                canonicalize(cat, data, prices, stats)
                self.assertEqual(data['seasons'], before)
                self.assertFalse(cat['matchAliases'])
                self.assertFalse(cat['leagueAliases'])

    def test_only_reviewed_links_and_compatible_gender(self):
        code = 'XFBB0167A80C'
        for gender in ['Women', 'Men']:
            with self.subTest(gender=gender):
                cat, data, prices, stats = packet(code, 'TEST')
                cat['registry'].append(dict(data['registry'][0], id='FB0051', code=None, gender=gender))
                canonicalize(cat, data, prices, stats)
                self.assertEqual(data['registry'][0]['id'], 'FB0051' if gender=='Women' else code)
                self.assertEqual(data['registry'][1]['id'], 'TEST')
                self.assertEqual(len(data['leagues']), 2)

    def test_volleyball_season_and_team_aliases(self):
        old, keep = 'XVB9AEDB9ACB', 'XVB0008'
        cat, data, prices, stats = packet(old, keep, year='2627')
        data['seasons'][old+'/2026']['rows'][0]['home'] = 'UNI Opole (Women)'
        data['seasons'][keep+'/2627']['rows'][0]['home'] = 'UNI Opole (W)'
        data['leagues'][keep]['seasons']['2627']['teams'][0] = 'UNI Opole (W)'
        prices['rows']['a'] = dict(date='2026-11-02', quotes=[{'book': 'stale'}])
        canonicalize(cat, data, prices, stats)
        self.assertEqual(cat['leagueAliases'][old]['seasons'], {'2026': '2627'})
        self.assertEqual(cat['matchAliases'][old+'/2026/a'], keep+'/2627/b')
        self.assertNotIn('b', prices['rows'])

    def test_team_aliases_need_target_season(self):
        cat, data, prices, stats = packet('XFB8B0752E4F', 'XFB0A2EA10EF', year='2025')
        canonicalize(cat, data, prices, stats)
        self.assertFalse(cat['leagueAliases'])
        self.assertEqual(len(data['leagues']), 2)


if __name__ == '__main__':
    unittest.main()
