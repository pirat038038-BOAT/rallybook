"""Offline ESPN division checks for the independent basketball window."""
from copy import deepcopy
import datetime as dt
from pathlib import Path
import runpy
import unittest
from unittest.mock import patch

P = runpy.run_path(str(Path(__file__).with_name('basketball-espn-division.py')))
refresh, apply = P['refresh'], P['apply']
now = dt.datetime.fromisoformat('2025-12-26T02:00:00+07:00')
feed = 'basketball/womens-college-basketball'
key = 'ESPN|' + feed + '|2026'
field = 'basketballDivisionEvidence'


def fixture(day=0):
    at = now + dt.timedelta(days=day, hours=1)
    slug = feed.split('/')[1]
    source = f'https://www.espn.com/{slug}/game/_/gameId/42'
    ctx = dict(provider='ESPN', feed=feed, leagueSlug=slug, seasonYear=2026, tableKey=key,
               teamIds=['1', '2001'], source=source)
    check = dict(status='team_not_in_table', source=P['WINDOW']['standings_url'](feed, 2026),
                 checkedAt=now.isoformat())
    return dict(provider='ESPN', id='espn-basketball-42', status='scheduled', gender='women',
                start=at.astimezone(dt.timezone.utc).isoformat(), date=str(at.date()), checkedAt=now.isoformat(),
                a='Alpha', b='Beta', aId='1', bId='2001', source=source, sourceContexts=[ctx],
                standings=[dict(rank=7, wins=5, losses=3), None], rankChecks=[check, check])


def prior():
    return {key: dict(source=P['WINDOW']['standings_url'](feed, 2025), season='2024-25',
                      checkedAt=now.isoformat(), end='2025-04-02T07:00Z',
                      teams={'1': [[1, 'East']], '4': [[2, 'East']]})}


def response(url):
    year = int(url.split('/seasons/')[1][:4])
    season = f'http://sports.core.api.espn.com/v2/sports/basketball/leagues/womens-college-basketball/seasons/{year}'
    group = season + '/types/2/groups/51'

    def ref(path):
        return {'$ref': path + '?lang=en&region=us'}

    if url == group.replace('http:', 'https:'):
        return dict(ref(group), uid='s:40~l:54~g:51', id='51', name='Non-NCAA Division I',
                    isConference=False, season=ref(season), teams=ref(group+'/teams'))
    page = int(url.split('&page=')[1])
    teams = range(1, 1001) if page == 1 else [2001]
    return dict(pageIndex=page, pageSize=1000, count=1001, pageCount=2,
                items=[ref(season+'/teams/'+str(t)) for t in teams])


class Division(unittest.TestCase):
    def test_cross_year_window_shared_pages_and_dual_listing(self):
        rows, previous, calls = [fixture(), fixture(7)], prior(), []
        original = deepcopy((rows, previous))

        def fetch(url):
            calls.append(url)
            return response(url)

        data = refresh(rows, now, fetch, previous)
        self.assertEqual((rows, previous), original)
        self.assertEqual(len(set(calls)), 6)
        self.assertEqual(len(calls), 6)
        self.assertEqual(apply(rows, data, now), 2)
        self.assertEqual(apply(rows, data, now), 0)
        for row, old in zip(rows, original[0]):
            a, b = row[field]
            self.assertIsNone(a)
            self.assertEqual({k: v for k, v in row.items() if k != field}, old)
            for name, year in [('current', 2026), ('previous', 2025)]:
                proof = b[name]
                self.assertEqual((proof['seasonYear'], proof['feed'], proof['teamId']), (year, feed, '2001'))
                self.assertEqual(proof['groupName'], 'Non-NCAA Division I')
                self.assertIn(proof['groupSource'], calls)
                self.assertIn(proof['source'], calls)
                self.assertTrue(proof['source'].endswith('limit=1000&page=2'))
                self.assertFalse({'wins', 'losses', 'rank'}.intersection(proof))

    def test_ineligible_or_no_table_proof(self):
        row = fixture()
        check = row['rankChecks'][1]
        rows = [fixture(-1), fixture(8), dict(row, sourceConflicts=True), dict(row, gender='men'),
                dict(row, aId='2001'), dict(row, sourceContexts=[]), dict(row, provider='Scores24'),
                dict(row, id='espn-football-42'), dict(row, standings=[{}, {}]),
                dict(row, rankChecks=[None, dict(check, status='failed')]),
                dict(row, rankChecks=[None, dict(check, source='https://example.org')])]
        previous = prior()
        previous[key]['season'] = '2025-26'
        self.assertEqual(refresh(rows, now, self.fail, previous), {})

    def test_reject_malformed_or_wrong_group_pages(self):
        for changes in [dict(id='50'), dict(uid='s:40~l:41~g:51'), dict(name='NCAA Division I'),
                        dict(season={'$ref': P['_season'](feed, 2025)}),
                        dict(teams={'$ref': 'https://example.org/teams'})]:
            self.assertEqual(refresh([fixture()], now, lambda url: dict(response(url), **changes)), {})
        for changes in [dict(pageIndex=1), dict(count=1002), dict(items=[]),
                        dict(items=[{'$ref': P['_season'](feed, 2026)+'/teams/1'}]),
                        dict(items=[{'$ref': P['_season'](feed, 2025)+'/teams/2001'}]),
                        dict(items=[{'$ref': 'https://example.org/teams/2001'}])]:
            def fetch(url):
                doc = response(url)
                return dict(doc, **changes) if url.endswith('page=2') else doc
            self.assertEqual(refresh([fixture()], now, fetch), {})

    def test_no_requests_after_deadline(self):
        calls = []
        with patch.dict(refresh.__globals__, MAX_SECONDS=0):
            self.assertEqual(refresh([fixture()], now, calls.append, prior()), {})
        self.assertFalse(calls)

    def test_isolated_failure_revalidation_and_new_ranks(self):
        row = fixture()

        def fetch(url):
            if '/2025/' in url:
                raise TimeoutError
            return response(url)

        data = refresh([row], now, fetch, prior())
        self.assertEqual(apply([row], data, now), 1)
        self.assertEqual(list(row[field][1]), ['current'])
        copy = deepcopy(row)
        self.assertEqual(apply([row], {}, now+dt.timedelta(minutes=10)), 0)
        self.assertEqual(row, copy)
        for patch in [dict(teamId='1'), dict(seasonYear=2025), dict(source='https://example.org'),
                      dict(checkedAt='2025-12-30T00:00Z'), dict(checkedAt='2025-12-24T00:00Z')]:
            bad = deepcopy(data)
            bad[(feed, 2026)]['2001'].update(patch)
            self.assertEqual(apply([fixture()], bad, now), 0)
        data = refresh([row], now, response, prior())
        self.assertEqual(apply([row], data, now), 1)
        row['standings'][1] = dict(rank=7, wins=1, losses=3)
        updated = prior()
        updated[key]['teams']['2001'] = [[5, 'East']]
        self.assertEqual(apply([row], refresh([row], now, self.fail, updated), now), 1)
        self.assertNotIn(field, row)


if __name__ == '__main__':
    unittest.main()
