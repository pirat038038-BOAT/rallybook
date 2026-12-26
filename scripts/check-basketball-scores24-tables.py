"""Offline tests for the native Scores24 basketball table refresh."""
import datetime as dt
import json
from copy import deepcopy
from pathlib import Path
import runpy
import unittest

HERE = Path(__file__).resolve().parent
M = runpy.run_path(str(HERE/'basketball-scores24-tables.py'))
C = runpy.run_path(str(HERE/'refresh-sports-context.py'))
NOW = dt.datetime.fromisoformat('2026-12-26T12:00:00+07:00')
STAMP = (NOW - dt.timedelta(minutes=1)).isoformat()


def fixture(slug='slb'):
    ids = ['ts_8yomovt2zexq0j6', '3623']
    source = M['BASE']+'m-27-12-2026-liverpool-caledonia-gladiators'
    ctx = dict(provider='Scores24', providerMatchId='ts_11', leagueName='SLB', leagueSlug=slug,
               sourceTeamIds=ids.copy(), teamIds=ids.copy(), source=source,
               tableKey='Scores24|basketball|'+slug)
    return dict(provider='Scores24', id='scores24-basketball-ts_11', source=source,
                date='2026-12-27', start='2026-12-27T16:00:00Z', competition='SLB',
                status='scheduled', a='Liverpool', b='Caledonia Gladiators', aId=ids[0], bId=ids[1],
                checkedAt='2026-12-26T04:00:00Z', sourceContexts=[ctx], standings=[None, None])


def data():
    row = fixture()
    teams = [dict(team=dict(id=row[s+'Id'], name=row[s], gender='male'),
                  seasonId='S1', seasonYear='26/27', seasonName='SLB 2026-2027',
                  leagueSlug='slb', sportSlug='basketball', positionTotal=i+1,
                  winTotal=4-i, lossTotal=i, matchesTotal=4, drawTotal=0)
             for i, s in enumerate('ab')]
    return dict(leaguesStandings=dict(uniqueTournament='slb', season='26/27',
                                      tables=[dict(leagueTableName='Regular season', items=teams)]),
                leaguesSeasons=[dict(id='S1', current=True, name='SLB 2026-2027', year='26/27')])


def context(doc, calls):
    # Feed the same hydration shape to the production query and standings parsers.
    path = dict(sportSlug='basketball', leagueSlug='slb')
    queries = [dict(queryKey=[dict(_id=k, path=path)], state=dict(data=dict(data=v)))
               for k, v in doc.items()]
    body = f'window.__REACT_QUERY_STATE__=JSON.parse({json.dumps(json.dumps(dict(queries=queries)))})'.encode()

    def fetch(url, ttl):
        calls.append(url)
        return body, STAMP
    return dict(C, fetch=fetch)


class Scores24Tables(unittest.TestCase):
    def test_two_sides_and_shared_fetch(self):
        row, calls = fixture(), []
        tables = M['refresh']([row, deepcopy(row)], NOW, context(data(), calls))
        self.assertEqual(calls, [M['BASE']+'l-slb/standings'])
        self.assertEqual(M['apply']([row], tables, NOW), 2)
        self.assertEqual(M['apply']([row], tables, NOW), 0)
        self.assertEqual(row['checkedAt'], '2026-12-26T04:00:00Z')
        self.assertEqual(row['standings'][0]['losses'], 0)
        for index, side in enumerate(row['standings']):
            self.assertTrue(C['C']['basketball_verified_record'](side))
            self.assertEqual(side['teamId'], row['ab'[index]+'Id'])
            self.assertEqual(side['checkedAt'], STAMP)
            self.assertEqual(side['rank'], index+1)
        row['standings'][0].update(rank=7, checkedAt='2026-12-12T10:00:00Z')
        self.assertEqual(M['apply']([row], tables, NOW), 1)
        self.assertEqual(row['standings'][0]['rank'], 1)

    def test_rejects_ambiguous_or_inconsistent_observations(self):
        for change in ('old_season', 'wrong_league', 'duplicate', 'conflict'):
            doc = data()
            items = doc['leaguesStandings']['tables'][0]['items']
            if change == 'duplicate':
                items.append(deepcopy(items[0]))
            elif change == 'conflict':
                items[0]['matchesTotal'] = 6
            elif change == 'wrong_league':
                doc['leaguesStandings']['uniqueTournament'] = 'other'
            else:
                doc['leaguesSeasons'][0]['current'] = False
            row = fixture()
            tables = M['refresh']([row], NOW, context(doc, []))
            M['apply']([row], tables, NOW)
            self.assertIsNone(row['standings'][0])

    def test_bad_context_and_older_evidence(self):
        tables = M['refresh']([fixture()], NOW, context(data(), []))
        for edit in (lambda r:r.update(sourceConflicts=True), lambda r:r.update(provider='ESPN'),
                     lambda r:r['sourceContexts'][0]['teamIds'].reverse(),
                     lambda r:r.update(date='2026-12-25'), lambda r:r.update(gender='women')):
            row = fixture()
            edit(row)
            self.assertEqual(M['apply']([row], tables, NOW), 0)
        row = fixture()
        self.assertEqual(M['apply']([row], tables, NOW + dt.timedelta(hours=2)), 0)
        self.assertEqual(M['apply']([row], tables, NOW - dt.timedelta(minutes=2)), 0)
        M['apply']([row], tables, NOW)
        row['standings'][0].update(provider='ESPN', checkedAt='2026-12-12T05:00:00Z')
        row['standings'][1].update(checkedAt=NOW.isoformat())
        self.assertEqual(M['apply']([row], tables, NOW), 0)

    def test_request_bound_and_failure_isolation(self):
        calls = []

        def fetch(url, ttl):
            calls.append(url)
            raise TimeoutError('provider cooldown')

        rows = [fixture('league-'+str(i)) for i in range(10)]
        self.assertEqual(M['refresh'](rows, NOW, dict(C, fetch=fetch)), {})
        self.assertEqual(len(calls), M['MAX_TABLES'])
        for hour in (1, 2):
            M['refresh'](rows, NOW+dt.timedelta(hours=hour), dict(C, fetch=fetch))
        self.assertEqual(len(set(calls)), len(rows))


if __name__ == '__main__':
    unittest.main()
