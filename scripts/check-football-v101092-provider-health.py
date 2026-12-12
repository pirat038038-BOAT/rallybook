"""Offline tests for publication gates, classification and receipt replay."""
import datetime as dt
import json
from pathlib import Path
import runpy
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
M = runpy.run_path(str(ROOT / 'scripts/football-v101092-provider-health.py'))
NOW = dt.datetime.fromisoformat('2026-12-12T12:00:00+07:00')
DAY = '2026-12-12'


class ProviderHealthTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)

    def write(self, filename, obj):
        path = self.root / filename
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(obj))

    def report(self, boards=None, env=None):
        return M['report'](self.root, boards or {}, NOW, env)

    def test_unknown_missing_data_and_private_probe(self):
        self.write(M['RECEIPTS']['API-Football'], dict(
            status='ok', mode='private_probe', remaining=99, attemptedAt=NOW.isoformat(),
            apiKey='test-secret-marker'))
        report = self.report(env={'API_SPORTS_FREE_KEY': 'test-secret-marker'})
        self.assertNotIn('test-secret-marker', json.dumps(report))
        providers = report['providers']
        self.assertEqual(providers['API-Football']['publicationApproval'], 'not_approved')
        self.assertTrue(providers['API-Football']['enabled'])
        self.assertEqual(providers['API-Football']['remainingCreditsAtReceipt']['remaining'], 99)
        self.assertEqual(providers['AiScore']['responseStatus'], 'unknown')
        self.assertIsNone(providers['AiScore']['httpStatus'])
        self.assertFalse(providers['MoviOdds']['enabled'])

    def test_transport_state_is_separate_from_retained_data(self):
        old = '2026-12-10T08:00:00+07:00'
        row = dict(id='espn-football-1', date=DAY, provider='ESPN', checkedAt=old,
                   status='completed', score=[2, 1])
        boards = {DAY: dict(sport='football', date=DAY, attemptedAt=NOW.isoformat(), matches=[row],
                            errors=[dict(provider='ESPN', status='failed', error='HTTP Error 429: private URL')])}
        report = self.report(boards)
        espn = report['providers']['ESPN']
        self.assertEqual(espn['responseStatus'], 'rate_limited')
        self.assertTrue(espn['retainedDataAvailable'])
        self.assertEqual(espn['storedResults'], 1)
        self.assertEqual(espn['observationAge'], 'outdated')
        self.assertNotIn('private URL', json.dumps(report))

    def test_receipt_replay_does_not_increment_failure_counts(self):
        self.write(M['RECEIPTS']['SportAPI.ai'], {'status': 'partial', 'checkedAt': NOW.isoformat(),
            'dates': {DAY: {'status': 'http_error', 'httpStatus': 401}}})
        outcome = self.report()
        first = outcome['providers']['SportAPI.ai']
        self.assertEqual(first['responseStatus'], 'authentication_failed')
        self.assertEqual(first['observedErrorCount'], 1)
        self.write('dist/sports-detail/football/provider-health.json', outcome)
        second = self.report()['providers']['SportAPI.ai']
        self.assertEqual(second, first)

    def test_no_data_is_not_unavailable_and_shared_odds_receipt_is_not_football(self):
        self.write(M['RECEIPTS']['MoviOdds'], {'status': 'ok', 'attemptedAt': NOW.isoformat(),
                                              'sports': {'tennis': {'status': 'ok'}}})
        self.write(M['RECEIPTS']['Football-Data.org'], {'matchFeed': {'status': 'ok', 'matches': 0,
                                                                       'attemptedAt': NOW.isoformat()}})
        providers = self.report()['providers']
        self.assertEqual(providers['MoviOdds']['responseStatus'], 'unknown')
        self.assertEqual(providers['Football-Data.org']['responseStatus'], 'no_data_published')
        self.assertEqual(providers['Football-Data.org']['observationAge'], 'unknown')

    def test_successful_board_receipt_is_read_from_the_existing_index(self):
        self.write('dist/sports-daily/index.json', {'sports': {'football': {
            'lastAttemptAt': NOW.isoformat(),
            'sources': [{'provider': 'ESPN', 'status': 'ok', 'events': 16}]}}})
        espn = self.report()['providers']['ESPN']
        self.assertEqual(espn['lastSuccessAt'], NOW.astimezone(dt.timezone.utc).isoformat())
        self.assertEqual(espn['storedFixtures'], 0)
        self.assertEqual(espn['observationAge'], 'unknown')

    def test_http_and_scheduling_are_distinct(self):
        for receipt, expected in (
            ({'httpStatus': 503}, 'provider_unavailable'),
            ({'httpStatus': 403}, 'access_denied'),
            ({'status': 'stopped', 'remaining': 0}, 'quota_exhausted'),
            ({'reason': 'unsupported_competition'}, 'unsupported_competition'),
            ({'status': 'failed', 'error': 'budget reached; deferred to next hour'}, 'deferred'),
        ):
            self.assertEqual(M['status'](receipt)[0], expected)


if __name__ == '__main__':
    unittest.main()
