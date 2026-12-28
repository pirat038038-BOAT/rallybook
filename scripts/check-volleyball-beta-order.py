"""Offline checks for the existing volleyball Betapilive board slots."""
import datetime as dt
from pathlib import Path
import runpy
import unittest

CALENDAR = runpy.run_path(str(Path(__file__).with_name('volleyball-calendar.py')))
order = CALENDAR['prioritize_beta']
TODAY = dt.date(2027, 1, 1)
NOW = dt.datetime.fromisoformat('2027-01-01T11:00:00+07:00')


def day(offset):
    return TODAY + dt.timedelta(days=offset)


def fixture(offset=0, time='00:15', serial=1, **patch):
    local = dt.datetime.fromisoformat(f'{day(offset)}T{time}:00+07:00')
    mid = f'{serial:024x}'
    row = dict(provider='Betapilive', date=str(day(offset)), time=time, start=local.isoformat(),
               id='betapilive-volleyball-' + mid, aId='A', bId='B', status='scheduled',
               checkedAt=(local - dt.timedelta(hours=2)).isoformat(),
               source='https://stats.betapilive.com/volleyball/match/a-b-' + mid)
    row.update(patch)
    return row


def history(*rows):
    def load(date):
        return dict(sport='volleyball', date=str(date),
                    matches=[row for row in rows if row['date'] == str(date)])
    return load


def jobs():
    return [(provider, sport, None, None, day(offset))
            for offset in (0, 1, -1, -2, 2, -3)
            for sport in ('football', 'basketball', 'volleyball', 'badminton')
            for provider in ('beta', 'scores24')]


def offsets(queue):
    return [(job[4] - TODAY).days for job in queue if job[:2] == ('beta', 'volleyball')]


class BetaOrder(unittest.TestCase):
    def test_utc_spillover_and_other_sports(self):
        original = jobs()
        queue = order(original, TODAY, NOW, history(
            fixture(start='2026-12-31T17:15:00Z'),
            fixture(-1, '06:59', 2, status='live', checkedAt='2026-12-31T07:10:00+07:00'),
            fixture(-2, '00:01', 3, status='unconfirmed')))
        self.assertEqual(offsets(queue), [0, -1, 1, -2, -3, 2])
        self.assertEqual(original, jobs())
        self.assertCountEqual(original, queue)
        for i, job in enumerate(original):
            if job[:2] != ('beta', 'volleyball') or job[4] == TODAY:
                self.assertEqual(queue[i], job)

    def test_fair_rotation_for_hourly_and_throttled_runs(self):
        read = history(fixture(), fixture(-1, serial=2), fixture(-2, serial=3))
        original = jobs()
        for step in (1, 2):
            leading = []
            for h in range(0, 5 * step, step):
                now = NOW + dt.timedelta(hours=h)
                queue = order(original, TODAY, now, read)
                dates = offsets(queue)
                leading.append(dates[1])
                self.assertEqual(dates[0], 0)
                self.assertIn(1, dates[1:3])
                self.assertCountEqual(queue, original)
                for i, job in enumerate(original):
                    if job[:2] != ('beta', 'volleyball') or job[4] == TODAY:
                        self.assertEqual(queue[i], job)
                self.assertEqual(order(original, TODAY, now + dt.timedelta(minutes=59), read), queue)
            self.assertCountEqual(leading, [-1, 1, -2, 2, -3])
            if step == 1:
                self.assertEqual(leading, [-1, 1, -2, 2, -3])

    def test_only_requested_and_pending_dates_can_move_to_front(self):
        for past in ((-1,), (-2,), (-3,), (-1, -2), (-2, -3)):
            read = history(*(fixture(offset + 1, serial=5+offset) for offset in past))
            leading = {offsets(order(jobs(), TODAY, NOW + dt.timedelta(hours=h), read))[1]
                       for h in range(5)}
            self.assertEqual(leading, {1, 2, *past})

    def test_exact_utc_boundary(self):
        # 07:00 in Bangkok is already the new UTC board.
        self.assertEqual(order(jobs(), TODAY, NOW, history(fixture(time='07:00'))), jobs())
        self.assertEqual(offsets(order(jobs(), TODAY, NOW, history(fixture(-1, '07:00')))),
                         [0, -1, 1, -2, 2, -3])
        self.assertEqual(offsets(order(jobs(), TODAY, NOW, history(fixture(-1, '06:59')))),
                         [0, -2, 1, -1, 2, -3])

    def test_bangkok_rollover_excludes_future_kickoffs(self):
        midnight = dt.datetime.fromisoformat('2026-12-31T17:01:00Z')
        self.assertEqual(order(jobs(), TODAY, midnight, history(fixture())), jobs())
        self.assertEqual(offsets(order(jobs(), TODAY, midnight, history(fixture(time='00:00')))),
                         [0, -1, 1, -2, 2, -3])
        self.assertEqual(order(jobs(), TODAY, midnight - dt.timedelta(minutes=2),
                               history(fixture(-1))), jobs())

    def test_unusable_history_cannot_move_jobs(self):
        for change in [dict(status=s) for s in ('completed', 'postponed', 'cancelled')] + [
                dict(provider='Scores24'), dict(sourceConflicts=True), dict(supplemental=True),
                dict(periodScoreConflict=True), dict(kickoffConfirmed=False), dict(bId='A'),
                dict(start='2027-01-01T00:15:00'), dict(time='05:00', start='2027-01-01T00:15:00+07:00'),
                dict(source='https://example.org'), dict(checkedAt='2027-01-02T12:00:00Z')]:
            self.assertEqual(order(jobs(), TODAY, NOW, history(fixture(**change))), jobs(), change)
        def missing(_):
            raise FileNotFoundError
        for read in (missing, lambda d: None, lambda d: {'sport':'basketball', 'date':str(d),
                                                        'matches':[fixture()]}):
            self.assertEqual(order(jobs(), TODAY, NOW, read), jobs())

    def test_absent_source_board_is_never_inserted(self):
        original = [job for job in jobs() if job[4] != day(-1)]
        self.assertEqual(order(original, TODAY, NOW, history(fixture())), original)


if __name__ == '__main__':
    unittest.main()
