"""Offline day change, receipt validation and atomic football publication checks."""
import datetime as dt
from pathlib import Path
import runpy
from tempfile import TemporaryDirectory
import unittest

M = runpy.run_path(str(Path(__file__).with_name('football-autofetch.py')))
H, STATE = M['H'], M['STATE']
START = dt.datetime.fromisoformat('2027-01-01T00:05:00+07:00')
DAY = '2027-01-01'
PRE = '2026-12-31T23:58:00+07:00'
BOARD = f'dist/sports-daily/football/{DAY}.json.gz'
FORM = f'dist/sports-detail/football/form/{DAY}.json.gz'
INDEX = 'dist/' + M['INDEX']
HISTORY = 'dist/' + M['HISTORY']
NEXT = {'matches': 17, 'checkedAt': PRE}


def game(at):
    return dict(id='espn-football-123', date=DAY, checkedAt=at,
                start=DAY+'T12:00:00+07:00', provider='ESPN', aId='1', bId='2', a='A', b='B',
                competition='League', status='scheduled', source='https://www.espn.com/soccer/match/_/gameId/123')


def collect(now, clock, backoff):
    item = game(now.isoformat())
    report = dict(date=DAY, provider='ESPN', feed='soccer/all', status='ok', accepted=1,
                  source='https://site.api.espn.com/apis/site/v2/sports/soccer/all/scoreboard?dates=20270101&limit=1000',
                  eventStarts={item['id']: item['start']}, checkedAt=now.isoformat())
    return [item], [report]


def unexpected(*args, **kwargs):
    raise AssertionError('provider called during cooldown or invalid input')


class DailyTests(unittest.TestCase):
    def write(self, path, doc):
        dest = self.root / path
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes(M['compress'](doc) if path.endswith('.gz') else H['encoded'](doc))

    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.index = dict(checkedAt=PRE, sports=dict(basketball={'untouched': True}, football=dict(
            dates={'2027-01-02': NEXT}, sources=[{'date': '2027-01-02'}], lastAttemptAt=PRE)))
        self.write(INDEX, self.index)
        self.write(STATE, dict(checkedAt=PRE))
        # The real league projection requires a retained native league binding.
        saved = dict(game('2025-01-01T16:00:00Z'), id='espn-football-99',
                     date='2025-01-01', start='2025-01-01T10:00:00Z',
                     source='https://www.espn.com/soccer/match/_/gameId/99',
                     aKey='ESPN|football|||1', bKey='ESPN|football|||2',
                     tableKeys=['ESPN|soccer/eng.1|2025'])
        self.write(HISTORY, dict(sport='football', matches=[saved], lookup={saved['id']: saved['id']}))
        self.write('dist/sports-detail/football/tables.json.gz', dict(sport='football', tables=[]))

    def run_cycle(self, fetch=collect, minutes=0):
        return M['cycle'](self.root, lambda: START + dt.timedelta(minutes=minutes), fetch)

    def test_new_year_and_no_duplicate_collection(self):
        assets, report = self.run_cycle()
        self.assertEqual((report['state'], report['before'], report['added']), ('recovered', 0, 1))
        self.assertEqual(set(assets), {STATE, INDEX, BOARD, HISTORY, 'dist/' + H['FOOTBALL_MASTER']})
        index = H['load'](assets[INDEX])
        self.assertEqual(index['checkedAt'], PRE)
        self.assertEqual(index['sports']['basketball'], {'untouched': True})
        meta = index['sports']['football']
        self.assertEqual(meta['dates']['2027-01-02'], NEXT)
        self.assertIn({'date': '2027-01-02'}, meta['sources'])
        self.assertEqual(meta['dates'][DAY]['checkedAt'], START.isoformat())
        history = H['load'](assets[HISTORY], True)
        self.assertEqual(history['lookup'], {r['id']: r['id'] for r in history['matches']})
        for path, raw in assets.items():
            (self.root / path).parent.mkdir(parents=True, exist_ok=True)
            (self.root / path).write_bytes(raw)
        self.assertEqual(self.run_cycle(unexpected, 49)[1]['state'], 'already_verified')
        self.assertEqual(self.run_cycle(collect, 50)[1]['updated'], 1)
        meta['sources'] = []
        self.write(INDEX, index)
        self.assertEqual(self.run_cycle(collect, 20)[1]['updated'], 1)

    def test_partial_preserves_old_games_results_and_statistics(self):
        base = dict(game(PRE), standings=[{'rank': 1}, {'rank': 2}], prices=[1.2, 2.3])
        other = dict(game(PRE), id='espn-football-456', a='C', b='D', aId='3', bId='4',
                     status='completed', score=['1','1'], winner='draw')
        prior = dict(sport='football', date=DAY, matches=[base, other], attemptedAt=PRE)
        self.write(BOARD, prior)
        self.write(HISTORY, dict(sport='football', matches=prior['matches'], lookup={r['id']:r['id'] for r in prior['matches']}))
        self.write(FORM, dict(matches={}, footballTeamSeasons={'kept': True}))
        assets, report = self.run_cycle()
        self.assertEqual((report['updated'], report['retained'], report['added']), (1, 1, 0))
        rows = H['load'](assets[BOARD], True)['matches']
        self.assertEqual(rows, [dict(base, checkedAt=START.isoformat()), other])
        self.assertNotIn(FORM, assets)
        self.assertNotIn(HISTORY, assets)

    def test_no_rows_preserves_board_and_enforces_pauses(self):
        self.write(BOARD, dict(sport='football', date=DAY, matches=[game(PRE)], attemptedAt=PRE))
        host = H['HOSTS']['ESPN']
        retry = START.timestamp()+3600
        def empty(now, clock, backoff):
            backoff[host] = dict(retryAfter=retry)
            return [], [dict(provider='ESPN', date=DAY, status='deferred', error='private')]
        assets, report = self.run_cycle(empty)
        self.assertEqual(report['state'], 'retained')
        self.assertEqual(set(assets), {STATE, H['BACKOFF']})
        self.assertNotIn(b'private', assets[STATE])
        self.assertEqual(H['load'](assets[H['BACKOFF']])[host]['retryAfter'], retry)
        self.write(STATE, report)
        self.assertEqual(self.run_cycle(unexpected, 14)[1]['state'], 'retry_cooldown')
        self.assertEqual(self.run_cycle(empty, 15)[1]['state'], 'retained')

    def test_failed_evidence_and_midnight_discard(self):
        for change in ('time', 'host', 'id'):
            def invalid(*args, **kwargs):
                rows, receipts = collect(*args, **kwargs)
                if change == 'time':
                    rows[0]['checkedAt'] = PRE
                elif change == 'host':
                    receipts[0]['source'] = 'https://example.org'
                else:
                    rows[0]['id'] = 'espn-football-321'
                return rows, receipts
            assets, report = self.run_cycle(invalid)
            self.assertEqual(set(assets), {STATE})
            self.assertEqual(report['state'], 'retained')
        times = iter([START.replace(hour=23, minute=59, second=59), START + dt.timedelta(days=1)])
        assets, report = M['cycle'](self.root, lambda: next(times), collect)
        self.assertEqual(report['reason'], 'clock_changed')
        self.assertEqual(set(assets), {STATE})

    def test_only_after_midnight_crossing_is_available(self):
        def crossing(*args, **kwargs):
            rows, receipts = collect(*args, **kwargs)
            rows[0]['start'] = '2026-12-31T17:30:00Z'
            receipts[0].update(date='2026-12-31', source=receipts[0]['source'].replace('20270101','20261231'),
                               eventStarts={rows[0]['id']: rows[0]['start']})
            return rows, receipts
        assets, report = self.run_cycle(crossing)
        self.assertEqual(report['added'], 1)
        meta = H['load'](assets[INDEX])['sports']['football']
        self.assertEqual(meta['sources'][-1]['sourceBoardDate'], '2026-12-31')
        self.assertEqual(meta['sources'][-1]['date'], DAY)

    def test_verified_zero_only_suppresses_the_short_retry_window(self):
        stamp = START.isoformat()
        _, reports = collect(START, None, {})
        reports[0].update(accepted=0, eventStarts={})
        meta = self.index['sports']['football']
        meta.update(sources=reports, lastAttemptAt=stamp)
        meta['dates'][DAY] = dict(matches=0, checkedAt=stamp, connectionStatus='partial')
        self.write(INDEX, self.index)
        self.write(BOARD, dict(sport='football', date=DAY, attemptedAt=stamp, matches=[], connectionStatus='partial',
                               hourlyRecovery=dict(state='verified_empty', observedAt=stamp, added=0,
                                                   updated=0, retained=0, matches=0)))
        self.assertEqual(self.run_cycle(unexpected, 14)[1]['state'], 'already_verified')
        self.assertEqual(self.run_cycle(collect, 15)[1]['added'], 1)

    def test_bad_archive_fails_closed(self):
        self.write(BOARD, dict(sport='football', date='2026-12-31', matches=[]))
        with self.assertRaisesRegex(ValueError, 'incorrect_board_identity'):
            self.run_cycle(unexpected)
        self.write(BOARD, dict(sport='football', date=DAY, matches=[]))
        self.index['sports']['football']['dates'][DAY] = NEXT
        self.write(INDEX, self.index)
        with self.assertRaisesRegex(ValueError, 'index_board_count_mismatch'):
            self.run_cycle(unexpected)


if __name__ == '__main__':
    unittest.main()
