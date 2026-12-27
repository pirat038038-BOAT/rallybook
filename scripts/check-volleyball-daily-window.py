"""Offline volleyball schedule, receipt and Bangkok rollover checks."""
import datetime as dt
import json
from pathlib import Path
import runpy
import unittest

W = runpy.run_path(str(Path(__file__).with_name('volleyball-calendar.py')))
TODAY = dt.date(2027, 1, 1)
DAY, PRIOR = str(TODAY), '2026-12-31'
OBSERVED = '2027-01-01T00:01:00+07:00'
FEED = 'volleyball/womens-college-volleyball'


def fixture(provider='Scores24'):
    mid, url = {
        'Scores24': ('12', 'https://scores24.live/en/volleyball/m-abc'),
        'ESPN': ('13', 'https://www.espn.com/'),
        'Betapilive': ('a'*24, 'https://stats.betapilive.com/volleyball/match/a-b-' + 'a'*24)
    }[provider]
    return dict(provider=provider, date=DAY, start=PRIOR+'T17:15:00Z', time='00:15', gender='women',
                id=provider.lower()+'-volleyball-'+mid, source=url, checkedAt=OBSERVED, aId='1', bId='2',
                status='scheduled', score=[None, None], winner=None)


def board(provider, date, *rows, **extra):
    feed = FEED if provider == 'ESPN' else None
    report = dict(provider=provider, date=date, status='ok', source=W['_url'](provider, feed, date))
    if provider == 'ESPN':
        report.update(feed=feed, accepted=len(rows))
    else:
        report.update(matches=len(rows))
    if provider == 'Betapilive':
        report.update(pageProofs=[dict(page=1, checkedAt=OBSERVED, retainedObservation=False)],
                      pagesExpected=1, checkedAt=OBSERVED)
    report.update(extra)
    W['capture'](rows, report, OBSERVED)
    return report


def local(*reports):
    return json.loads(json.dumps(W['local_reports'](reports, [TODAY], OBSERVED)))


class VolleyballWindow(unittest.TestCase):
    def test_jobs_preserve_other_sports(self):
        jobs = [('beta', 'volleyball', None, None, TODAY), ('scores24', 'basketball', None, None, TODAY)]
        prior = jobs.copy()
        days = [TODAY + dt.timedelta(days=i) for i in range(-2, 3)]
        claimed = W['window'](jobs, list(W['FEEDS'].items()), days, TODAY, {}, dt.datetime.fromisoformat(OBSERVED))
        self.assertEqual(claimed, [TODAY + dt.timedelta(days=i) for i in range(-2, 8)])
        self.assertEqual(jobs[:2], prior)
        self.assertEqual(len(jobs[2:]), 15)
        self.assertTrue(all(j[0] in ('espn','scores24') and j[1] == 'volleyball'
                            and 3 <= (j[4]-TODAY).days <= 7 for j in jobs[2:]))

    def test_midnight_and_omitted_current_board(self):
        for provider in W['PROVIDERS']:
            row = fixture(provider)
            before = board(provider, PRIOR, row)
            reports = local(before, board(provider, DAY, status='failed'))
            self.assertTrue(W['proven'](row, reports, OBSERVED), provider)
            self.assertEqual(reports[0]['status'], 'partial')
            self.assertEqual(reports[0]['vbEvents'][row['id']][0], PRIOR)
            self.assertFalse(W['proven'](row, W['local_reports']([before], [dt.date.fromisoformat(PRIOR)], OBSERVED), OBSERVED))
            self.assertFalse(W['proven'](row, reports, '2027-01-01T01:01:00+07:00'))
            self.assertFalse(W['source_zero'](reports[0], OBSERVED))

    def test_mismatch_and_source_date(self):
        row = fixture()
        reports = local(board('Scores24', PRIOR, row), board('Scores24', DAY))
        self.assertTrue(W['proven'](row, reports, OBSERVED))
        for patch in (dict(aId='3'), dict(bId='1'), dict(time='07:15'), dict(date=PRIOR),
                      dict(start=PRIOR+'T17:15:01Z'), dict(checkedAt=PRIOR+'T17:02Z'),
                      dict(sourceConflicts=True), dict(kickoffConfirmed=False), dict(source=row['source']+'x'),
                      dict(status='live'), dict(id='scores24-volleyball-123')):
            self.assertFalse(W['proven'](dict(row, **patch), reports, OBSERVED), patch)
        row['score'][0] = 3
        self.assertFalse(W['proven'](row, reports, OBSERVED))
        reports[0]['boardSources'][PRIOR] = 'https://scores24.live/en/volleyball/' + DAY
        self.assertFalse(W['proven'](fixture(), reports, OBSERVED))

    def test_no_duplicate_fixtures(self):
        row = fixture()
        before, after = board('Scores24', PRIOR, row), board('Scores24', DAY, row)
        receipts = local(before, after)
        self.assertEqual(receipts[0]['accepted'], 1)
        self.assertTrue(W['proven'](row, receipts, OBSERVED))
        for other in (dict(row, aId='999'), dict(row, start='2027-01-01T08:00Z', time='15:00'),
                      dict(row, status='postponed')):
            receipts = local(before, board('Scores24', DAY, other))
            self.assertFalse(W['proven'](row, receipts, OBSERVED))
            self.assertFalse(W['proven'](other, receipts, OBSERVED))
        self.assertFalse(W['proven'](row, local(before, before), OBSERVED))
        self.assertFalse(W['proven'](row, local(board('Scores24', PRIOR, row, row)), OBSERVED))

    def test_page_clocks_and_retention(self):
        row = fixture('Betapilive')
        fresh = dict(row, checkedAt='2027-01-01T00:01:06+07:00')
        p = dict(page=1, checkedAt=fresh['checkedAt'], retainedObservation=False)
        self.assertFalse(W['proven'](fresh, local(board('Betapilive', DAY, fresh)), OBSERVED))
        good = local(board('Betapilive', DAY, fresh, pageProofs=[p]))
        self.assertEqual(good[0]['pageProofs'], [p])
        self.assertTrue(W['proven'](fresh, good, OBSERVED))
        self.assertFalse(W['proven'](fresh, local(board('Betapilive', DAY, fresh,
                         pageProofs=[dict(p, retainedObservation=True)])), OBSERVED))
        self.assertFalse(W['proven'](row, local(board('Betapilive', DAY, row, matches=9)), OBSERVED))

    def test_zero_claims(self):
        for provider in W['PROVIDERS']:
            before, current = board(provider, PRIOR), board(provider, DAY)
            self.assertEqual(W['source_zero'](local(before, current)[0], OBSERVED), provider != 'ESPN')
            self.assertFalse(W['source_zero'](local(before, dict(current, status='failed'))[0], OBSERVED))
            self.assertFalse(W['source_zero'](local(before, current)[0], PRIOR+'T12:00:00Z'))
            self.assertFalse(W['source_zero'](dict(local(current)[0], retainedObservation=True), OBSERVED))
        receipts = local(board('ESPN', PRIOR), board('ESPN', DAY),
                         board('Scores24', DAY, status='failed'), board('Betapilive', DAY, status='failed'))
        self.assertFalse(any(W['source_zero'](r, OBSERVED) for r in receipts))


if __name__ == '__main__':
    unittest.main()
