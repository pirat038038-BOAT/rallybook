"""Offline safeguards for US college polls."""
from datetime import date, datetime, timedelta, timezone
import gzip
import json
from pathlib import Path
import runpy
import unittest

root = Path(__file__).resolve().parents[1]
api = runpy.run_path(str(root/'scripts/history-extra-leagues.py'))


class PollTests(unittest.TestCase):
    def test_all_divisions_and_precedence(self):
        for key, poll in api['POLLS'].items():
            with self.subTest(key=key):
                code = key[:2]
                with gzip.open(root/(api['BASE']+code+'.json.gz')) as f:
                    archive = json.load(f)[key]
                doc = archive[sorted(archive)[1]]
                self.assertEqual(doc['mode'], 'poll')
                a, b = doc['rows'][0], doc['rows'][1]
                day = date.fromisoformat(doc['date'])
                def match(offset=1, **kw):
                    row = dict(a=a[2], b=b[2], status='completed',
                               start=f'{day + timedelta(days=offset)}T19:00:00Z')
                    row.update(kw)
                    return row
                rows = [match(), match(0), match(status='scheduled'), match(start=''),
                        match(historyRanks=[['existing'], None]), match(b='No Such Team')]
                info = dict(division=key, league=poll.league, gender=poll.gender)
                apply = api['apply']
                self.assertFalse(apply('TN', {0: info}, {0: rows}))
                self.assertFalse(apply(code, {0: dict(info, gender='Unknown')}, {0: rows}))
                self.assertEqual(apply(code, {0: info}, {0: rows}), {'poll': 3})
                self.assertFalse(apply(code, {0: info}, {0: rows}))
                self.assertEqual(rows[0]['historyRanks'][0][3:], [doc['date'], doc['source'], 'poll', a[1]])
                for row in rows[1:4]:
                    self.assertNotIn('historyRanks', row)
                self.assertEqual(rows[4]['historyRanks'], [['existing'], None])
                self.assertIsNone(rows[5]['historyRanks'][1])

    def test_conflict_and_invalid_issue(self):
        entries = [{'team':{'displayName':'Same name','id':i}} for i in (1, 2)]
        names = api['teams']({'sports':[{'leagues':[{'teams':entries}]}]})
        self.assertFalse(any(names.values()))
        key = next(iter(api['POLLS']))
        with self.assertRaises(ValueError):
            api['parse'](key, 2026, 3, {'$ref': 'https://invalid.example/'}, names)

    def test_daily_checkpoint(self):
        now = datetime(2026, 12, 15, 19, tzinfo=timezone.utc)
        data = api['refresh']({}.__getitem__, now, budget=0)
        self.assertEqual(api['refresh'](data.__getitem__, now, getter=self.fail), {})


if __name__ == '__main__':
    unittest.main()
