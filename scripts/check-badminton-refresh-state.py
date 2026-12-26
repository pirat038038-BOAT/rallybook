"""Offline regression checks for BWF delivery receipts and shared Scores24 pauses."""
import concurrent.futures
import contextlib
import datetime as dt
import email.utils
import io
from pathlib import Path
import runpy
import tempfile
import time
import unittest
from unittest.mock import Mock, patch
from urllib.error import HTTPError

DAILY = runpy.run_path(str(Path(__file__).with_name('refresh-sports-daily.py')))
REFRESH = DAILY['refresh']
FETCH = DAILY['badminton_scores24_fetch']
EXPANDED = DAILY['EXPANDED']
HOST = 'scores24.live'


class RefreshState(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.ledger = self.root / 'backoff.json'
        ledger_globals = EXPANDED['source_state'].__globals__
        self.enterContext(patch.dict(ledger_globals, SOURCE_STATE=self.ledger))
        self.board = Mock()
        self.enterContext(patch.dict(DAILY['SCORES'], fetch=self.board))
        self.enterContext(patch('urllib.request.urlopen', side_effect=AssertionError('network disabled')))

    def fetch(self, day='2026-12-26'):
        return FETCH(day, '2026-12-26T11:00:00+07:00', time.monotonic()+20)

    def test_queued_dates_obey_first_429(self):
        self.board.side_effect = HTTPError('', 429, 'rate limited', {'Retry-After': '90'}, None)
        start = time.time()
        with concurrent.futures.ThreadPoolExecutor(max_workers=5) as pool:
            futures = [pool.submit(self.fetch, f'2026-12-{day}') for day in range(24, 29)]
            for future in futures:
                error = future.exception()
                self.assertIsInstance(error, TimeoutError)
                self.assertEqual(DAILY['badminton_public_failure_status'](error), 'deferred')
        self.board.assert_called_once()
        until = EXPANDED['source_state']()[HOST]['retryAfter']
        self.assertTrue(start+90 <= until <= time.time()+90)

    def test_pause_dates_and_concurrent_writes(self):
        now = int(time.time())
        for raw, delay in [(None, 3600), ('not-a-time', 3600),
                           (email.utils.formatdate(now+7200, usegmt=True), 7200)]:
            with self.subTest(raw=raw), patch('time.time', return_value=now):
                EXPANDED['save_source_state']({HOST: {'retryAfter': now-1}})
                self.board.side_effect = HTTPError('', 429, '', {'Retry-After': raw}, None)
                with self.assertRaises(TimeoutError):
                    self.fetch()
                self.assertEqual(EXPANDED['source_state']()[HOST]['retryAfter'], now+delay)

        def busy(*args):
            EXPANDED['save_source_state']({HOST: {'retryAfter': now+9000}, 'other': {'requests': 1}})
            raise HTTPError('', 429, '', {'Retry-After': '10'}, None)

        EXPANDED['save_source_state']({})
        self.board.side_effect = busy
        with self.assertRaises(TimeoutError):
            self.fetch()
        self.assertEqual(EXPANDED['source_state'](), {HOST: {'retryAfter': now+9000}, 'other': {'requests': 1}})

    def test_expired_pause_and_non_limit_errors(self):
        EXPANDED['save_source_state']({HOST: {'retryAfter': time.time()-1}})
        self.board.return_value = ([], {'status': 'ok', 'matches': 0})
        self.assertEqual(self.fetch(), self.board.return_value)
        self.board.side_effect = HTTPError('', 502, '', {}, None)
        with self.assertRaises(HTTPError):
            self.fetch()
        self.assertLess(EXPANDED['source_state']()[HOST]['retryAfter'], time.time())

    def test_delivery_receipt_cannot_replace_the_index(self):
        # Run the normal writer in a temporary directory, without any provider calls.
        out = self.root / 'sports-daily'
        before = {'matches': 7, 'connectionStatus': 'partial'}
        DAILY['save'](out/'index.json', {'sports': {'badminton': {'dates': {'2026-11-10': before}}}})
        EXPANDED['save_source_state']({HOST: {'retryAfter': time.time()+7200}})
        delivery = {'checkedAt': (dt.datetime.now(DAILY['TZ'])-dt.timedelta(seconds=5)).isoformat()}
        read = DAILY['read']

        def local(path):
            if path.name == 'badminton-order-feed-status.json':
                return delivery
            if path.is_relative_to(out):
                return read(path)
            raise FileNotFoundError(path)

        def wave(jobs, today, fetch, pool, **kwargs):
            for job in jobs:
                if job[:2] == ('scores24', 'badminton'):
                    yield fetch(job)

        def none(*args, **kwargs):
            return [], []

        importer = dict(DAILY['BWF_IMPORT'], load=lambda path, now: ([], {
            'provider': 'BWF import', 'date': None, 'status': 'not_configured', 'matches': 0}))
        self.enterContext(patch.dict(REFRESH.__globals__, OUT=out, read=local, current_beta_wave=wave,
                                     CONTEXT=dict(DAILY['CONTEXT'], read_state=lambda: {}),
                                     BWF_IMPORT=importer, SPORTSAPI=dict(DAILY['SPORTSAPI'], collect=none),
                                     BADMINTONAPI=dict(DAILY['BADMINTONAPI'], collect_free=none)))
        for status, expected in [('staged', None), ('http_error_retained', 'failed'),
                                 ('source_returned_zero_retained', 'empty')]:
            with self.subTest(status=status), contextlib.redirect_stdout(io.StringIO()):
                delivery['status'] = status
                REFRESH('2026-12-26', back=1, ahead=1)
                meta = read(out/'index.json')['sports']['badminton']
                self.assertEqual(meta['dates']['2026-11-10'], before)
                for day in ('2026-12-25', '2026-12-26', '2026-12-27'):
                    doc = read(out/'badminton'/(day+'.json.gz'))
                    self.assertEqual(doc['orderOfPlayImport'].get('delivery', {}).get('status'), expected)
                    attempt = next(r for r in doc['sourcePipeline'] if r['provider'] == 'Scores24')
                    self.assertEqual(attempt['status'], 'deferred')
        self.board.assert_not_called()


if __name__ == '__main__':
    unittest.main()
