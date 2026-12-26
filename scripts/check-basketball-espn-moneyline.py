"""Offline coverage for native ESPN basketball pregame moneylines."""
import datetime as dt
import json
import runpy
import unittest
from copy import deepcopy
from pathlib import Path
from urllib.error import HTTPError

HERE = Path(__file__).resolve().parent
M = runpy.run_path(str(HERE / 'basketball-espn-moneyline.py'))
C = runpy.run_path(str(HERE / 'sports-context.py'))
WINDOW = runpy.run_path(str(HERE / 'basketball-daily-window.py'))
NOW = dt.datetime.fromisoformat('2024-12-26T07:20:00+00:00')
CHECKED = (NOW - dt.timedelta(minutes=3)).isoformat()
START = '2024-12-26T18:00Z'
LEAGUE = M['BASE'] + 'nba'


def fixture(sid='401910187'):
    mid = 'espn-basketball-' + sid
    src = 'https://www.espn.com/nba/game/_/gameId/' + sid + '/trail-blazers-wizards'
    url = LEAGUE + f'/events/{sid}/competitions/{sid}/odds'
    ctx = dict(provider='ESPN', teamIds=['27', '22'], leagueName='National Basketball Association',
               leagueSlug='nba', seasonYear=2025, feed='basketball/nba', tableKey='ESPN|basketball/nba|2025', source=src)
    row = dict(id=mid, date='2024-12-27', time='01:00', start=START, checkedAt=CHECKED, gender='men',
               a='Washington Wizards', b='Portland Trail Blazers', aId='27', bId='22', discipline='teams',
               competition=ctx['leagueName'], provider='ESPN', status='scheduled', source=src, sourceContexts=[ctx],
               score=[None, None], winner=None, kickoffConfirmed=True, prices=[None, None], priceQuotes=[],
               standings=[dict(rank=1), None], round='Regular Season')
    provider = dict(id='100', name='Draft Kings')
    board = dict(provider=provider, homeTeamOdds=dict(team=dict(id='27')), awayTeamOdds=dict(team=dict(id='22')),
                 moneyline=dict(home=dict(close=dict(odds='+180')), away=dict(close=dict(odds='-210'))))
    status = dict(type=dict(name='STATUS_SCHEDULED', state='pre', completed=False))
    teams = [dict(id=row[k+'Id'], homeAway=role, team=dict(id=row[k+'Id'], displayName=row[k]))
             for k, role in (('b', 'away'), ('a', 'home'))]
    comp = dict(id=sid, date=START, status=status, competitors=teams, timeValid=True, odds=[board])
    event = dict(id=sid, links=[dict(href=src)], season=dict(year=2025), competitions=[comp],
                 date=START, status=deepcopy(status))

    def ref(source):
        return {'$ref': source.replace('https://', 'http://') + '?lang=en&region=us'}

    def side(team, price, american):
        line = dict(american=american, value=price, decimal=price)
        return dict(team=ref(LEAGUE + '/seasons/2025/teams/' + team), moneyLine=int(american),
                    current=dict(moneyLine=line), open=dict(moneyLine=dict(decimal=1.81)))
    item = dict(provider={**provider, **ref(LEAGUE+'/providers/100')}, **ref(url+'/100'),
                homeTeamOdds=side('27', 2.86, '+186'), awayTeamOdds=side('22', 1.44, '-224'))
    return row, event, dict(count=1, pageCount=1, pageIndex=1, items=[item]), url


def attempt(row, event, doc, checked=CHECKED):
    def fetch(url, ttl):
        return json.dumps(doc).encode(), checked
    return M['refresh']([row], {row['id']: event}, NOW, dict(C=C, fetch=fetch))


class Moneyline(unittest.TestCase):
    def test_real_selection_and_hourly_merge(self):
        row, event, doc, url = fixture()
        original = deepcopy(row)
        calls = []

        def fetch(uri, ttl):
            calls.append((uri, ttl))
            return json.dumps(doc).encode(), CHECKED
        count = M['refresh']([row], {row['id']: event}, NOW, dict(C=C, fetch=fetch))
        self.assertEqual((count, calls), (1, [(url, 900)]))
        self.assertEqual(row['prices'], [2.86, 1.44])
        q = row['priceInfo']
        self.assertEqual((q['source'], q['checkedAt'], q['phase'], q['stage']), (url, CHECKED, 'current', 'prematch'))
        self.assertEqual(q['sides'][1]['bookmaker'], 'Draft Kings')
        self.assertEqual(q['teamIds'], ['27', '22'])
        self.assertTrue(C['basketball_verified_active_offer'](row, q, NOW))
        self.assertEqual({k for k in row if row[k] != original.get(k)}, {'prices', 'priceInfo', 'priceQuotes'})
        self.assertEqual(attempt(row, event, doc), 0)
        self.assertEqual(row['priceQuotes'], [q])
        WINDOW['update_prices'](original, row, NOW, C)
        self.assertEqual(original, row)
        self.assertEqual(attempt(row, event, doc, (NOW - dt.timedelta(minutes=7)).isoformat()), 0)
        self.assertEqual(original, row)

    def test_fail_closed_before_fetch(self):
        def forbidden(*args):
            self.fail('unexpected request')

        for patch in (dict(aId='22'), dict(provider='Other'), dict(supplemental=True), dict(status='live'),
                      dict(kickoffConfirmed=False), dict(start='2024-12-26T07:00Z'), dict(date='2024-12-26'),
                      dict(sourceConflicts=[1]), dict(score=['1', '0']), dict(checkedAt='2024-12-25T07:00Z')):
            row, event, *_ = fixture()
            row.update(patch)
            self.assertFalse(M['refresh']([row], {row['id']: event}, NOW, dict(C=C, fetch=forbidden)))
        for path, value in [('id', '9'), ('season.year', 2030), ('links', []), ('status.type.state', 'post'),
                            ('competitions.0.id', '9'), ('competitions.0.timeValid', False),
                            ('competitions.0.date', '2024-12-26T17:59Z'), ('competitions.0.odds', []),
                            ('competitions.0.competitors.1.team.id', '22'),
                            ('competitions.0.odds.0.awayTeamOdds.team.id', '27')]:
            row, event, *_ = fixture()
            replace(event, path, value)
            self.assertFalse(M['refresh']([row], {row['id']: event}, NOW, dict(C=C, fetch=forbidden)))
        row, event, *_ = fixture()
        self.assertFalse(M['refresh']([row, row], {row['id']: event}, NOW, dict(C=C, fetch=forbidden)))
        self.assertFalse(M['refresh']([row], {row['id']: event}, NOW, dict(C=C, fetch=forbidden), deadline=0))

    def test_reject_partial_historical_unbound_and_invalid(self):
        for path, value in [('$ref', LEAGUE+'/events/8/competitions/8/odds/100'),
                            ('provider.name', 'UNKNOWN'), ('provider.id', '101'), ('inPlay', True),
                            ('awayTeamOdds.team.$ref', LEAGUE+'/seasons/2025/teams/27'),
                            ('homeTeamOdds.current', {}), ('homeTeamOdds.moneyLine', 185),
                            ('awayTeamOdds.current.moneyLine.stage', 'close'),
                            ('awayTeamOdds.current.moneyLine.inPlay', True),
                            ('awayTeamOdds.current.moneyLine.decimal', True),
                            ('homeTeamOdds.current.moneyLine.american', '-200'),
                            ('homeTeamOdds.current.moneyLine.decimal', 1.0)]:
            row, event, doc, _ = fixture()
            replace(doc['items'][0], path, value)
            original = deepcopy(row)
            self.assertEqual(attempt(row, event, doc), 0, path)
            self.assertEqual(row, original)
        row, event, doc, _ = fixture()
        for seconds in (-1200, 60):
            self.assertFalse(attempt(row, event, doc, (NOW + dt.timedelta(seconds=seconds)).isoformat()))
        doc['items'] *= 2
        self.assertFalse(attempt(row, event, doc))
        self.assertNotIn('priceInfo', row)

    def test_budget_backoff_and_bad_payload(self):
        fixtures = [fixture(str(401910187 + i)) for i in range(M['MAX_REQUESTS'] + 4)]
        rows = [r for r, *_ in fixtures]
        events = {r['id']: event for r, event, *_ in fixtures}
        before = deepcopy(rows)
        for error, limit in [(None, M['MAX_REQUESTS']), (TimeoutError(), 1),
                             (HTTPError('', 429, 'Busy', {}, None), 1), (HTTPError('', 403, 'Forbidden', {}, None), 1)]:
            calls = []

            def fetch(url, ttl):
                calls.append(url)
                if error:
                    raise error
                return b'{bad json', CHECKED
            self.assertFalse(M['refresh'](rows, events, NOW, dict(C=C, fetch=fetch)))
            self.assertEqual(len(calls), limit)
            self.assertEqual(rows, before)


def replace(obj, path, value):
    *parents, key = path.split('.')
    for name in parents:
        obj = obj[int(name) if name.isdigit() else name]
    obj[key] = value


if __name__ == '__main__':
    unittest.main()
