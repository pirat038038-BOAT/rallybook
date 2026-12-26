"""Offline prior-season acquisition and compatibility with the daily form reader."""
from copy import deepcopy
import datetime as dt
import gzip
import json
from pathlib import Path
import runpy
import unittest

HERE = Path(__file__).resolve().parent
P = runpy.run_path(str(HERE / 'basketball-previous-season.py'))
read_ranks = runpy.run_path(str(HERE / 'team-match-form.py'))['previous_ranks']
now = dt.datetime.fromisoformat('2025-12-26T00:30:00+07:00')
update, valid = P['update'], P['valid_table']


def fixture(slug='nbl', day=0):
    at = now + dt.timedelta(days=day, hours=2)
    feed = 'basketball/' + slug
    game = slug.replace('nba-development', 'nba-g-league')
    source = f'https://www.espn.com/{game}/game/_/gameId/42/beta-alpha'
    ctx = dict(provider='ESPN', feed=feed, leagueSlug=slug, source=source, teamIds=['1', '2'],
               seasonYear=2026, tableKey=f'ESPN|{feed}|2026', leagueName=slug)
    return dict(id='espn-basketball-42', provider='ESPN', source=source, sourceContexts=[ctx],
                date=str(at.date()), start=at.astimezone(dt.timezone.utc).isoformat(),
                checkedAt=now.isoformat(), aId='1', bId='2', a='Alpha', b='Beta',
                gender='men', competition=slug, status='scheduled')


def response(league='55'):
    prefix = 's:40~l:' + league
    entries = [dict(team=dict(id=i, uid=prefix+'~t:'+i, displayName=name),
                    stats=[dict(type='playoffseed', value=rank)])
               for i, name, rank in [('2', 'Beta', 1.0), ('1', 'Alpha', 2.0)]]
    doc = dict(uid=prefix+'~g:1', name='NBL',
               season=dict(year=2025, displayName='2024-25', endDate='2025-06-01T06:59Z'))
    group = dict(season=2025, seasonType=2, entries=entries)
    if league == '69':
        doc.update(name='NBA G League', children=[dict(uid=prefix+'~g:2', name='West', standings=group)])
    else:
        doc['standings'] = group
    return doc


class PreviousSeason(unittest.TestCase):
    def test_both_shapes_thai_window_and_cache(self):
        rows = [fixture(), fixture(day=1), fixture('nba-development', 7)]
        prior = {'other': {'source': 'saved'}}
        before = deepcopy((prior, rows))
        calls = []

        def fetch(url):
            calls.append(url)
            return response('55' if '/nbl/' in url else '69')

        tables = update(prior, rows, now, fetch)
        self.assertEqual((prior, rows), before)
        self.assertEqual(len(calls), 2)
        for row, scope in zip(rows, ('NBL', 'NBL', 'West')):
            key = row['sourceContexts'][0]['tableKey']
            self.assertTrue(valid(key, tables[key], now))
            url = tables[key]['source']
            self.assertIn(url, calls)
            self.assertTrue(url.endswith('/standings?season=2025&groups=50&limit=1000'))
            self.assertEqual(read_ranks(row, tables),
                             [dict(rank=i, scope=scope, source=url, season='2024-25') for i in (2, 1)])
        self.assertEqual(update({**prior, **tables}, rows, now, self.fail), {})

    def test_unbound_games_do_not_request(self):
        row = fixture()
        ctx = row['sourceContexts'][0]
        rows = [fixture(day=-1), fixture(day=8), dict(row, provider='Other'), dict(row, sourceConflicts=True),
                dict(row, id='espn-football-42'), dict(row, sourceContexts=[ctx, ctx]),
                dict(row, checkedAt=(now+dt.timedelta(minutes=1)).isoformat())]
        for changes in [dict(teamIds=['2', '1']), dict(tableEligible=False), dict(feed='basketball/nba'),
                        dict(seasonYear=2025), dict(tableKey='ESPN|basketball/nba|2026')]:
            rows.append(dict(row, sourceContexts=[dict(ctx, **changes)]))
        self.assertEqual(update({}, rows, now, self.fail), {})

    def test_bad_responses(self):
        for doc in [None, {}, response('69'), dict(response(), children=[response('69')])]:
            self.assertEqual(update({}, [fixture()], now, lambda _: doc), {})
        for change in [dict(year=2026), dict(displayName='2025-26'), dict(endDate='2025-12-30T12:00Z')]:
            doc = response()
            doc['season'].update(change)
            self.assertEqual(update({}, [fixture()], now, lambda _: doc), {})
        for change in [dict(season=2024), dict(seasonType=3), dict(entries=[])]:
            doc = response()
            doc['standings'].update(change)
            self.assertEqual(update({}, [fixture()], now, lambda _: doc), {})
        for rank in (True, -1, 1.5, None):
            doc = response()
            doc['standings']['entries'][0]['stats'][0]['value'] = rank
            self.assertEqual(update({}, [fixture()], now, lambda _: doc), {})
        doc = response()
        doc['standings']['entries'][0]['team']['uid'] = 's:40~l:55~t:1'
        self.assertEqual(update({}, [fixture()], now, lambda _: doc), {})

    def test_cache_validation(self):
        key, table = next(iter(update({}, [fixture()], now, lambda _: response()).items()))
        for changes in [dict(source='https://example.org'), dict(checkedAt='2025-12-30T12:00Z'),
                        dict(end='2025-06-01'), dict(currentSeason=True), dict(teams={}),
                        dict(teams={'1': [[1, 'A'], [2, 'A']], '2': [[2, 'A']]})]:
            self.assertFalse(valid(key, dict(table, **changes), now))
        wnba = dict(table, source=table['source'].replace('/nbl/', '/wnba/'), season='2025')
        self.assertTrue(valid('ESPN|basketball/wnba|2026', wnba, now))
        self.assertFalse(valid(key, wnba, now))

    def test_hourly_batch_and_pending_time(self):
        h = runpy.run_path(str(HERE/'hourly-sport-recovery.py'))
        row = fixture(day=1)
        day, mid = row['date'], row['id']
        doc = dict(date=day, sport='basketball', attemptedAt=now.isoformat(), matches=[row])
        def read(path):
            if path != f'sports-daily/basketball/{day}.json.gz':
                raise FileNotFoundError
            return gzip.compress(json.dumps(doc).encode())
        ctx = {'fetch':lambda url, ttl: (json.dumps(response()).encode(), now.isoformat())}
        tables, current, international, divisions, finals = h['basketball_tables_for_window'](read, {}, now, ctx)
        self.assertEqual(finals, [])
        self.assertEqual(list(tables), ['ESPN|basketball/nbl|2026'])
        self.assertEqual((current, international, divisions), ({}, {}, {}))
        instant = now + dt.timedelta(minutes=1)
        row.update(time=None, kickoffConfirmed=False, score=[None,None])
        def recover(target, history_row, saved=None):
            archive = dict(sport='basketball', lookup={mid:mid},
                           matches=[h['direct_detail']('basketball', history_row)])
            return h['recover_form']('basketball', dict(doc, matches=[target]),
                                     saved or {'matches':{}}, archive, tables, instant)
        form, counts = recover(row, row)
        saved = form['matches'][mid]
        self.assertEqual(counts, {'archiveSides':0, 'previousRankSides':2})
        self.assertEqual([r['rank'] for r in saved['previous']], [2,1])
        self.assertEqual(saved['records'], [None,None])
        self.assertEqual(recover(row, row, form)[1]['previousRankSides'], 0)
        for bad in [dict(row, sourceConflicts=True), dict(row, aId='7'), dict(row, a='Wrong')]:
            self.assertEqual(recover(bad, row)[0]['matches'], {})
        confirmed = dict(row, time='04:00', start=day+'T04:00:00+07:00', kickoffConfirmed=True)
        rebound = recover(confirmed, confirmed, form)[0]['matches'][mid]
        self.assertEqual(rebound['start'], confirmed['start'])
        self.assertEqual(rebound['previous'], saved['previous'])

    def test_bounded_isolated_failures(self):
        calls = []

        def fetch(url):
            calls.append(url)
            if '/nbl/' in url:
                return response()
            raise TimeoutError

        rows = [fixture('nba-development'), fixture()]
        self.assertEqual(list(update({}, rows, now, fetch)), ['ESPN|basketball/nbl|2026'])
        self.assertEqual(len(calls), 2)
        rows.append(fixture('nba'))
        calls.clear()
        for h in range(2):
            update({}, rows, now + dt.timedelta(hours=h), fetch)
        self.assertEqual(len(calls), 2 * P['MAX_REQUESTS'])
        self.assertEqual(len(set(calls)), 3)


if __name__ == '__main__':
    unittest.main()
