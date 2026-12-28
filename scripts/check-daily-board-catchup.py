"""Offline checks for scheduling existing Betapilive jobs."""
import copy
import datetime as dt
from pathlib import Path
import runpy
import unittest


select = runpy.run_path(str(Path(__file__).with_name('daily-board-catchup.py')))['select']
NOW = dt.datetime.fromisoformat('2027-01-01T10:00:00+07:00')
TODAY = NOW.date()
BB, VB = 'basketball', 'volleyball'
BASE = Path('sports-daily')


def job(sport, days):
    return ('beta', sport, None, None, TODAY - dt.timedelta(days=days))


def fixture(sport, number, days=1, hour=12, **changes):
    start = (NOW - dt.timedelta(days=days)).replace(hour=hour)
    native = f'{number:024x}'
    row = dict(id=f'betapilive-{sport}-{native}', provider='Betapilive',
               source=f'https://stats.betapilive.com/{sport}/match/a-b-{native}',
               start=start.isoformat(), date=str(start.date()), time=start.strftime('%H:%M'),
               aId='home', bId='away', status='scheduled', checkedAt=NOW.isoformat())
    row.update(changes)
    return row


def archive(sport, *rows):
    docs = {}
    for row in rows:
        day = row['date']
        docs.setdefault(BASE / sport / f'{day}.json.gz',
                        dict(sport=sport, date=day, matches=[]))['matches'].append(row)
    return docs


def choose(jobs, docs, now=NOW):
    def read(path):
        if path not in docs:
            raise FileNotFoundError
        return docs[path]
    return select(jobs, TODAY, now, BASE, read)


class DailyBoardCatchup(unittest.TestCase):
    def test_midnight_combines_two_thai_dates_by_utc_start(self):
        docs = archive(VB, fixture(VB, 1, days=2), fixture(VB, 2, status='live'),
                       fixture(VB, 3, days=0, hour=0, start='2026-12-31T17:00:00Z'))
        jobs = [job(VB, 2), job(VB, 1), job(VB, 0)]
        before = copy.deepcopy((jobs, docs))
        self.assertIs(choose(jobs, docs), jobs[1])
        self.assertEqual((jobs, docs), before)
        # At 07:00 Bangkok the source date has rolled over to today.
        self.assertIsNone(choose(jobs, archive(VB, fixture(VB, 4, days=0, hour=7))))
        self.assertIs(choose(jobs, archive(VB, fixture(VB, 5, days=0, hour=6))), jobs[1])

    def test_oldest_utc_board_and_existing_jobs_only(self):
        docs = archive(BB, fixture(BB, 1, days=2, hour=3))
        chosen = job(BB, 3)
        others = [job(BB, n) for n in (-1, 0, 1, 2, 4)] + [job('football', 3), job(VB, 3),
                  ('scores24', *chosen[1:]), ('beta', BB, None, None, None), None]
        self.assertIsNone(choose(others, docs))
        self.assertIs(choose(others + [chosen], docs), chosen)
        self.assertIsNone(choose([chosen, chosen], docs))
        self.assertIsNone(choose([chosen], archive(BB, fixture(BB, 2, days=3))))

    def test_bangkok_today_beats_older_backlogs_across_sports(self):
        jobs = [job(BB, 2), job(VB, 2), job(VB, 1), job(BB, 1)]
        docs = archive(BB, fixture(BB, 1, days=2), fixture(BB, 2, days=2))
        docs.update(archive(VB, fixture(VB, 3, days=2), fixture(VB, 4, days=2),
                            fixture(VB, 5, days=0, hour=6, status='live')))
        for i in range(5):
            self.assertIs(choose(jobs, docs, NOW + dt.timedelta(hours=i)), jobs[2])
        # Both sports have current-day gaps now. Keep the normal rotation.
        docs.update(archive(BB, fixture(BB, 6, days=0, hour=0), fixture(BB, 7, days=0, hour=3)))
        chosen = [choose(jobs, docs, NOW + dt.timedelta(hours=i)) for i in range(5)]
        self.assertEqual(chosen.count(jobs[2]), 2)
        self.assertEqual(chosen.count(jobs[3]), 3)

    def test_conflicting_or_unverified_rows(self):
        valid = fixture(VB, 1)
        jobs = [job(VB, 1)]
        for changes in (dict(status='completed'), dict(status='postponed'), dict(provider='Scores24'),
                        dict(sport=BB), dict(id=[]), dict(id='betapilive-volleyball-123'), dict(source=valid['source']+'0'),
                        dict(source=valid['source'].replace(VB, BB)), dict(aId='away'), dict(bId=None),
                        dict(date=str(TODAY)), dict(start='invalid'), dict(start='2026-12-31T12:00'),
                        dict(time='12:01'), dict(kickoffConfirmed=False), dict(sourceConflicts=True),
                        dict(supplemental=True), dict(periodScoreConflict=True), dict(halfScoreConflict=True),
                        dict(winner='a'), dict(checkedAt='2027-01-02T12:00Z'),
                        dict(status='live', checkedAt='2026-12-30T12:00Z')):
            self.assertIsNone(choose(jobs, archive(VB, dict(valid, **changes))), changes)
        for duplicate in (valid, fixture(VB, 1, days=2, status='completed')):
            self.assertIsNone(choose(jobs, archive(VB, valid, duplicate)))
        self.assertIsNone(choose(jobs, archive(VB, valid), NOW.replace(tzinfo=None)))
        self.assertIsNone(choose(jobs, archive(VB, valid), NOW - dt.timedelta(days=1)))
        early = NOW.replace(hour=1)
        self.assertIsNone(choose(jobs, archive(VB, fixture(VB, 2, days=0, hour=2,
                                                        checkedAt=early.isoformat())), early))

    def test_bad_archive_and_missing_days_do_not_abort_other_sport(self):
        docs = archive(BB, fixture(BB, 1))
        self.assertIsNone(select([job(BB, 1)], TODAY, NOW, BASE, lambda _: {}))
        def read(path):
            if path not in docs:
                raise EOFError
            return docs[path]
        jobs = [job(VB, 1), job(BB, 1)]
        self.assertIs(select(jobs, TODAY, NOW, BASE, read), jobs[1])
        next(iter(docs.values()))['sport'] = VB
        self.assertIsNone(select(jobs, TODAY, NOW, BASE, read))

    def test_non_hourly_rotation_and_yield(self):
        jobs = [job(VB, 1), job(BB, 1), job(BB, 2)]
        docs = archive(VB, fixture(VB, 1))
        docs.update(archive(BB, fixture(BB, 2), fixture(BB, 3, days=2), fixture(BB, 4, days=2)))
        for step in (1, 2, 3):
            selected = [choose(jobs, docs, NOW + dt.timedelta(hours=step*i)) for i in range(5)]
            self.assertEqual(selected.count(jobs[0]), 2)
            self.assertEqual(selected.count(jobs[2]), 3)
        # An unavailable sport never wastes a slot. An equal tally favors a more recent board.
        self.assertIs(choose(jobs, archive(BB, fixture(BB, 2), fixture(BB, 3, days=2))), jobs[1])


if __name__ == '__main__':
    unittest.main()
