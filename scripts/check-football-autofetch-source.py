"""Offline checks for the football-only collector and its merge_day receipts."""
import datetime as dt
import json
from pathlib import Path
import runpy
import time
import unittest
from unittest.mock import Mock, patch
from urllib.error import HTTPError

A = runpy.run_path(str(Path(__file__).with_name('football-autofetch-source.py')))
NOW = dt.datetime.fromisoformat('2026-12-27T10:00:00+07:00')
DAY = '2026-12-27'
BASE = 'https://site.api.espn.com/apis/site/v2/sports/soccer/all/scoreboard?dates='
CURRENT, PREVIOUS = [BASE + date + '&limit=1000' for date in ('20261227', '20261226')]
SCORES = 'https://scores24.live/en/soccer/' + DAY
ESPN_HOST = 'site.api.espn.com'


def event(eid='1', start='2026-12-27T09:00Z'):
    teams = [dict(homeAway=side, id=tid, team=dict(id=tid, displayName=name))
             for side, tid, name in [('away', '22', 'Away'), ('home', '11', 'Home')]]
    return dict(id=eid, date=start, competitions=[dict(id=eid, date=start, competitors=teams,
                status=dict(type=dict(state='pre', completed=False)), timeValid=True)],
                links=[dict(href='https://www.espn.com/soccer/match/_/gameId/' + eid)])


def espn(*events):
    return json.dumps(dict(events=events)).encode()


def match(**kwargs):
    data = dict(id='ts_3', slug='alpha-beta', sportSlug='soccer', matchDate='2026-12-27T12:00Z',
                teams=[dict(id='ts_a', name='Alpha'), dict(id=3, name='Beta')],
                status=dict(name='not started'))
    data.update(kwargs)
    return data


def scores(*games, date=DAY, sport='soccer'):
    key = {'_id': 'sportLeagues', 'path': {'sportSlug': sport},
           'query': {'date_between[]': [date + ' 00:00:00', date + ' 23:59:59']}}
    group = dict(league=dict(name='Cup', slug='cup'), matches=games)
    query = dict(queryKey=[key], state=dict(data=dict(data=[group])))
    payload = json.dumps(json.dumps(dict(queries=[query])))
    return ('window.__REACT_QUERY_STATE__=JSON.parse(' + payload + ')').encode()


class CollectorTests(unittest.TestCase):
    def setUp(self):
        self.pages = {CURRENT: espn(event()), PREVIOUS: espn(), SCORES: scores(match())}
        self.calls = []
        self.ledger = {}

    def get(self, url, timeout):
        self.calls.append((url, timeout))
        data = self.pages[url]
        if isinstance(data, Exception):
            raise data
        return data

    def collect(self, clock=lambda: NOW, **kwargs):
        return A['collect'](NOW, clock, backoff=self.ledger, get=self.get, **kwargs)

    def test_bangkok_cutoff_and_recovery(self):
        self.pages[CURRENT] = espn(event(), event('4', '2026-12-27T17:00Z'))
        midnight = event('2', '2026-12-26T17:00Z')
        midnight['competitions'][0]['competitors'][0] = dict(
            id='23', homeAway='away', team=dict(id='23', displayName='Visitors'))
        self.pages[PREVIOUS] = espn(midnight, event('5', '2026-12-26T16:59Z'))
        self.pages[SCORES] = scores(match(), match(id=4, matchDate='2026-12-27T17:00Z'))
        rows, reports = self.collect()
        self.assertEqual(self.calls, [(CURRENT, 9), (PREVIOUS, 9), (SCORES, 9)])
        self.assertEqual([r['id'] for r in rows], ['espn-football-2', 'espn-football-1', 'scores24-football-ts_3'])
        self.assertEqual([r['time'] for r in rows], ['00:00', '16:00', '19:00'])
        self.assertEqual([r['accepted'] for r in reports[:2]], [2, 2])
        self.assertEqual(reports[2]['matches'], 1)
        stamp = NOW.isoformat()
        prior = dict(sport='football', date=DAY, matches=[])
        candidate = dict(prior, attemptedAt=stamp, matches=rows, connectionStatus='partial')
        meta = dict(sources=reports, dates={DAY: dict(checkedAt=stamp, matches=len(rows))}, lastAttemptAt=stamp)
        _, _, _, proofs, result = A['H']['merge_day']('football', DAY, NOW, prior, candidate, meta,
                                                       dict(sport='football', lookup={}, matches=[]))
        self.assertEqual(result['added'], 3)
        crossing = next(r for r in proofs if r.get('sourceBoardDate'))
        self.assertEqual(crossing['sourceBoardDate'], '2026-12-26')
        self.assertEqual(crossing['eventStarts'], {'espn-football-2': '2026-12-26T17:00Z'})

    def test_overlaps_conflicts_and_foreign_dates(self):
        crossing = event('2', '2026-12-26T19:00Z')
        self.pages[CURRENT] = espn(crossing, event('3'), event('4'))
        swapped = event('4')
        swapped['competitions'][0]['competitors'][0]['id'] = '99'
        swapped['competitions'][0]['competitors'][0]['team']['id'] = '99'
        self.pages[PREVIOUS] = espn(crossing, event('3', '2026-12-26T16:59Z'), swapped)
        rows, reports = self.collect()
        self.assertEqual([r['id'] for r in rows], ['espn-football-2', 'scores24-football-ts_3'])
        for receipt in reports[:2]:
            self.assertEqual(receipt['status'], 'partial')
            self.assertEqual(receipt['eventStarts'], {'espn-football-2': crossing['date']})

    def test_per_event_validation_and_duplicate_ids(self):
        bad = event('6')
        bad['competitions'][0]['competitors'][0]['team']['id'] = '55'
        self.pages[CURRENT] = espn(event(), event('2'), event('2'), event('3', '2026-12-27T12:00'),
                                   event('0'), bad, dict(event('7'), links=event('8')['links']), None)
        self.pages[SCORES] = scores(match(), match(id='8'), match(id=8), match(id=9, slug='../../fake'),
            match(id=11, matchDate='2026-12-27T15:00'), match(id=12, sportSlug='tennis'),
            match(id=13, teams=[dict(id=1, name='A'), dict(id='1', name='B')]), match(id=14, teams=[]))
        rows, reports = self.collect()
        self.assertEqual([r['id'] for r in rows], ['espn-football-1', 'scores24-football-ts_3'])
        self.assertEqual([r['status'] for r in reports], ['partial', 'ok', 'partial'])
        self.assertEqual([r['rejected'] for r in reports], [7, 0, 7])

    def test_cross_provider_deduplication(self):
        self.pages[SCORES] = scores(match(matchDate='2026-12-27T09:00Z',
            teams=[dict(id=9, name='Home'), dict(id=8, name='Away')]))
        rows, _ = self.collect()
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]['alsoReportedBy'][0]['provider'], 'Scores24')

    def test_football_draw_and_invalid_final(self):
        draw = event('1', '2026-12-26T17:10Z')
        game = draw['competitions'][0]
        game['status']['type'].update(state='post', completed=True)
        for participant in game['competitors']:
            participant.update(score='1', winner=False)
        self.pages[PREVIOUS] = espn(draw)
        self.pages[CURRENT] = espn()
        self.pages[SCORES] = scores(match(isFinished=True, status=dict(name='ft'),
                                           winner=1, resultScore='2:0'))
        rows, _ = self.collect()
        self.assertEqual([(r['id'], r['winner']) for r in rows], [('espn-football-1', 'draw')])
        game['competitors'][0]['winner'] = True
        self.pages[PREVIOUS] = espn(draw)
        self.assertFalse(self.collect()[0])

    def test_isolated_failures(self):
        self.pages[CURRENT] = TimeoutError('do not publish remote details')
        self.pages[PREVIOUS] = b'invalid JSON'
        rows, reports = self.collect()
        self.assertEqual([r['provider'] for r in rows], ['Scores24'])
        self.assertEqual([r['status'] for r in reports], ['failed', 'failed', 'ok'])
        self.assertNotIn('remote details', str(reports))
        self.pages[CURRENT] = espn(event())
        for bad in (scores(match(), sport='tennis'), scores(match(), date='2026-12-26'),
                    b'X' * (A['MAX_BYTES'] + 1)):
            self.pages[SCORES] = bad
            rows, reports = self.collect()
            self.assertEqual([r['provider'] for r in rows], ['ESPN'])
            self.assertEqual(reports[2]['status'], 'failed')

    def test_host_pauses_and_deadline(self):
        self.pages[CURRENT] = HTTPError(CURRENT, 429, 'private', {'Retry-After': '900'}, None)
        rows, reports = self.collect()
        self.assertEqual([r['status'] for r in reports], ['deferred', 'deferred', 'ok'])
        self.assertEqual(self.calls, [(CURRENT, 9), (SCORES, 9)])
        self.assertEqual(self.ledger, {ESPN_HOST: {'retryAfter': NOW.timestamp() + 900}})
        self.calls.clear()
        self.pages[SCORES] = HTTPError(SCORES, 429, 'private', {}, None)
        self.assertFalse(self.collect()[0])
        self.assertEqual(self.calls, [(SCORES, 9)])
        self.assertEqual(self.ledger['scores24.live']['retryAfter'], NOW.timestamp() + 3600)
        self.ledger.clear()
        self.calls.clear()
        self.pages[CURRENT] = HTTPError(CURRENT, 403, 'private', {}, None)
        self.assertFalse(self.collect()[0])
        self.assertEqual(self.calls, [(CURRENT, 9), (SCORES, 9)])
        self.ledger.clear()
        self.calls.clear()
        self.assertFalse(self.collect(seconds=0)[0])
        self.assertFalse(self.collect(clock=lambda: NOW + dt.timedelta(days=1))[0])
        self.assertFalse(self.calls)

    def test_pause_ledger_shared_with_hourly_football(self):
        fetch = A['R']['football_board_fetch']
        deadline = time.monotonic() + 30
        self.pages[CURRENT] = HTTPError(CURRENT, 429, '', {'Retry-After': '900'}, None)
        self.collect()
        self.calls.clear()
        request = Mock(side_effect=HTTPError(SCORES, 429, '', {'Retry-After': '1800'}, None))
        with patch.dict(A['R']['EXPANDED'], source_state=lambda: self.ledger, save_source_state=Mock()) as ledger, \
                patch('time.time', return_value=NOW.timestamp()):
            with self.assertRaisesRegex(TimeoutError, 'Source frequency limit'):
                fetch(ESPN_HOST, deadline, request, CURRENT)
            request.assert_not_called()
            with self.assertRaisesRegex(TimeoutError, 'HTTP 429'):
                fetch('scores24.live', deadline, request, SCORES)
            ledger['save_source_state'].assert_called_once_with(self.ledger)
            self.assertEqual(self.ledger['scores24.live']['retryAfter'], NOW.timestamp() + 1800)
            self.assertFalse(self.collect()[0])
            self.assertFalse(self.calls)
            request.side_effect = None
            request.return_value = 'resumed'
            with patch('time.time', return_value=NOW.timestamp() + 900):
                self.assertEqual(fetch(ESPN_HOST, deadline, request, CURRENT), 'resumed')


if __name__ == '__main__':
    unittest.main()
