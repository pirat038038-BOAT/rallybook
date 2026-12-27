"""Offline tests. Run python3 scripts/test-refresh-racket-calendar.py."""
from datetime import datetime
import json
from pathlib import Path
import runpy
import unittest
from unittest.mock import patch

api = runpy.run_path(str(Path(__file__).with_name('refresh-racket-calendar.py')))
refresh = api['refresh']


class Clock(datetime):
    hour_utc = 1

    @classmethod
    def now(cls, tz):
        return cls(2026, 12, 28, cls.hour_utc, 17, tzinfo=tz)


def wta_page(n, entries, size):
    return json.dumps(dict(pageInfo=dict(page=n, numEntries=size, numPages=0),
                           content=entries)).encode()


class TestCalendar(unittest.TestCase):
    def test_weekly(self):
        with patch.dict(refresh.__globals__, datetime=Clock):
            with patch.object(Clock, 'hour_utc', 2):
                self.assertEqual(refresh(lambda _: self.fail('read outside slot')), {})
            prev = {'TN': [], 'BD': [{'league': 'unchanged'}]}
            def lane(code, old, today, policy):
                if code == 'TN':
                    return [{'league': 'new'}]
                return old
            with patch.dict(refresh.__globals__, lane=lane):
                payload = refresh(lambda _: json.dumps(prev).encode())
                self.assertEqual(list(payload), [api['PATH']])
                fresh = payload[api['PATH']]
                self.assertIsInstance(fresh, bytes)
                self.assertEqual(json.loads(fresh)['BD'], prev['BD'])
                self.assertEqual(refresh(lambda _: fresh), {})

    def test_bwf_country_and_dates(self):
        def row(uid, country):
            return f'<tr data-target="#{uid}"><div class="country_code"> {country} </div></tr>'
        def detail(uid, title):
            return (f'<tr class="tr-tournament-detail" id="{uid}"><h2 class="fw700">{title}</h2>'
                    '<p class="text-description">30 DECEMBER - 2 JANUARY</p></tr>')
        body = ('<title>Calendar | 2027 TOURNAMENTS</title>'+row(12, 'THA')+row(21, 'CHN')+
                detail(21, 'Cancelled Open')+detail(12, 'Cup &amp; Open')).encode()
        rows = api['bwf'](2027, lambda _: body)
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]['country'], 'THA')
        self.assertEqual(rows[0]['end'], '2028-01-02')
        self.assertTrue(rows[0]['source'].endswith('#12'))
        with self.assertRaises(ValueError):
            api['bwf'](2026, lambda _: body)

    def test_pagination_and_incomplete_data(self):
        page = wta_page(0, [{}]*100, 101)
        last = wta_page(1, [dict(title='Open', country='THA', startDate='2027-01-02',
                                 endDate='2027-01-09')], 101)
        records = api['wta'](2027, lambda url: last if '&page=1' in url else page)
        self.assertEqual([r['league'] for r in records], ['Open'])
        with self.assertRaises(ValueError):
            api['wta'](2027, lambda _: page)
        old = records + [dict(records[0], league='Second Open')]
        def fetch(url):
            if 'from=2026' in url:
                return wta_page(0, [], 0)
            return last if '&page=1' in url else page
        self.assertEqual(api['updated']('TN', old, Clock.now(None).date(), fetch), old)

    def test_backoff(self):
        policy = {'api.wtatennis.com': {'retryAfter': 9999999999}}
        with patch.dict(refresh.__globals__, get=lambda _: self.fail('cooldown')):
            self.assertEqual(api['lane']('TN', [], Clock.now(None).date(), policy), [])


if __name__ == '__main__':
    unittest.main()
