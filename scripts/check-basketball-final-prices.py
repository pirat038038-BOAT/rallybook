"""Offline closing-price tests using the same ESPN Core shape as scheduled games."""
import datetime as dt
import json
import runpy
import unittest
from copy import deepcopy
from pathlib import Path
from urllib.error import HTTPError

HERE = Path(__file__).resolve().parent
M = runpy.run_path(str(HERE / 'basketball-final-prices.py'))
PRE = runpy.run_path(str(HERE / 'check-basketball-espn-moneyline.py'))
NOW = dt.datetime.fromisoformat('2024-12-26T22:00:00Z')
CHECKED = (NOW - dt.timedelta(minutes=15)).isoformat()
STAMP = (NOW - dt.timedelta(minutes=2)).isoformat()


def fixture(sid='401910187'):
    row, _, doc, url = PRE['fixture'](sid)
    row.update(status='completed', statusDetail='Final', checkedAt=CHECKED, score=['95','85'], winner=1,
               periodScores=[['25','20','30','20'], ['20','25','20','20']])
    # A number displayed before tipoff with a "close" field cannot establish a final close.
    row['priceQuotes'] = [dict(provider='ESPN', source=row['source'], phase='close', market='match_winner',
                               checkedAt=PRE['CHECKED'], sides=[dict(price=2.8), dict(price=1.45)])]
    for role in ('homeTeamOdds','awayTeamOdds'):
        team = doc['items'][0][role]
        team['close'] = team.pop('current')
    return row, doc, url


def context(doc, calls, stamp=STAMP):
    def fetch(url, ttl):
        calls.append((url, ttl))
        return json.dumps(doc).encode(), stamp
    return {'fetch': fetch}


class FinalPrices(unittest.TestCase):
    def test_historical_close_preserves_every_other_field(self):
        row, doc, url = fixture()
        original = deepcopy(row)
        calls = []
        active = deepcopy(doc['items'][0])
        active['provider'].update(id='200', name='Draft Kings - Live Odds')
        doc.update(items=[active, doc['items'][0]], count=2)
        self.assertEqual(M['apply']([row], NOW), 0)
        self.assertEqual(row, original)
        self.assertEqual(M['apply']([row], NOW, context(doc, calls)), 1)
        self.assertEqual(row['prices'], [2.86, 1.44])
        q = row['priceInfo']
        self.assertEqual((q['source'], q['checkedAt'], q['phase'], q['stage']), (url, STAMP, 'close', 'historical'))
        self.assertEqual(q['rowBinding'], {k: row[k] for k in ('id', 'provider', 'aId', 'bId', 'start')})
        self.assertEqual(q['teamIds'], ['27', '22'])
        self.assertFalse(PRE['C']['basketball_verified_active_offer'](row, q, NOW))
        self.assertEqual(row['priceQuotes'], original['priceQuotes']+[q])
        self.assertEqual({k for k in row if row[k] != original.get(k)}, {'prices','priceInfo','priceQuotes'})
        self.assertEqual(M['apply']([row], NOW, context(doc, calls)), 0)
        self.assertEqual(calls, [(url, 900)])

    def test_no_lookup_on_incomplete_final_or_prior_selection(self):
        calls = []
        for patch in [dict(status='scheduled'), dict(status='live'), dict(statusDetail='Halftime'),
                      dict(score=['90','85']), dict(winner=2), dict(periodScores=[[],[]]),
                      dict(sourceConflicts=['conflict']), dict(supplemental=True), dict(aId='22'),
                      dict(provider='Other'), dict(kickoffConfirmed=False), dict(date='2024-12-26'),
                      dict(prices=[2.02,1.88]), dict(prices=[2.02,None]), dict(priceInfo=dict(provider='Existing'))]:
            row, doc, _ = fixture()
            row.update(patch)
            prior = deepcopy(row)
            self.assertEqual(M['apply']([row], NOW, context(doc, calls)), 0, patch)
            self.assertEqual(row, prior)
        row, doc, _ = fixture()
        self.assertEqual(M['apply']([row, row], NOW, context(doc, calls)), 0)
        self.assertEqual(M['apply']([row], NOW, context(doc, calls), deadline=0), 0)
        self.assertEqual(calls, [])

    def test_never_infer_close_from_open_current_or_mixed_legs(self):
        for path, value in [('provider.id', '200'), ('provider.name', 'Draft Kings - Live Odds'),
                            ('provider.$ref', 'https://example.org'), ('$ref', 'https://example.org'),
                            ('homeTeamOdds.close', {}), ('awayTeamOdds.team.$ref', 'https://example.org'),
                            ('awayTeamOdds.close.moneyLine.inPlay', True), ('homeTeamOdds.close.phase', 'current'),
                            ('awayTeamOdds.close.moneyLine.decimal', 1.1), ('homeTeamOdds.close.moneyLine.american', 'OFF'),
                            ('awayTeamOdds.close.moneyLine.decimal', True), ('sourceConflicts', [1])]:
            row, doc, _ = fixture()
            home = doc['items'][0]['homeTeamOdds']
            home['current'] = deepcopy(home['close'])
            PRE['replace'](doc['items'][0], path, value)
            prior = deepcopy(row)
            self.assertEqual(M['apply']([row], NOW, context(doc, [])), 0, path)
            self.assertEqual(row, prior)
        row, doc, _ = fixture()
        for stamp in [PRE['CHECKED'], '2024-12-26T21:01:00Z', '2024-12-26T22:00:01Z', 'bad date']:
            self.assertEqual(M['apply']([row], NOW, context(doc, [], stamp)), 0)
        doc['items'] *= 2
        doc['count'] = 2
        self.assertEqual(M['apply']([row], NOW, context(doc, [])), 0)
        self.assertNotIn('priceInfo', row)

    def test_cap_and_pause(self):
        rows = [fixture(str(401910187+i))[0] for i in range(M['MAX_REQUESTS']+3)]
        baseline = deepcopy(rows)
        for error, n in [(None, M['MAX_REQUESTS']), (TimeoutError(), 1),
                         (HTTPError('', 429, 'Retry', {}, None), 1), (HTTPError('', 403, 'Denied', {}, None), 1)]:
            calls = []

            def fetch(url, ttl):
                calls.append(url)
                if error:
                    raise error
                return b'bad data', STAMP
            self.assertEqual(M['apply'](rows, NOW, {'fetch':fetch}), 0)
            self.assertEqual(len(calls), n)
            self.assertEqual(rows, baseline)


if __name__ == '__main__':
    unittest.main()
