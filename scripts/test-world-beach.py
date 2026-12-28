"""Offline consistency checks for archived and official FIVB pair rankings."""
import gzip
import json
import runpy
import unittest
from datetime import date
from pathlib import Path

HERE = Path(__file__).resolve().parent
HISTORY = runpy.run_path(str(HERE / 'world-beach-history.py'))
RECORDS = runpy.run_path(str(HERE / 'world-beach.py'))['lists']()
SUPPLEMENT = json.loads(gzip.decompress((HISTORY['ROOT'] / 'supplement.json.gz').read_bytes()))


class BeachRankingTests(unittest.TestCase):
    def test_archive(self):
        self.assertEqual(set(SUPPLEMENT), {'BV-men', 'BV-women'})
        for key, count in [('BV-men', 238), ('BV-women', 242)]:
            dates = SUPPLEMENT[key]
            self.assertEqual(len(dates), 13)
            self.assertEqual(sum(len(r['rows']) for r in dates.values()), count)
            for day, entry in dates.items():
                self.assertEqual(entry['mode'], 'archive')
                self.assertIn('&oldid=', entry['source'])
                self.assertEqual(entry, RECORDS[key][day])

    def test_integrity(self):
        for key, dates in RECORDS.items():
            for day, entry in dates.items():
                with self.subTest(key=key, day=day):
                    self.assertEqual(entry['key'], key)
                    self.assertEqual(entry['date'], date.fromisoformat(day).isoformat())
                    self.assertTrue(entry['source'].startswith('https://'))
                    rows = entry['rows']
                    self.assertEqual(len(rows), len({r[1] for r in rows}))
                    self.assertEqual(rows[0][0], 1)
                    for i, (rank, uid, name, points, country) in enumerate(rows):
                        self.assertEqual(len(name.split(' / ')), 2)
                        self.assertRegex(country, '^[A-Z]{3}$')
                        self.assertGreater(points, 0)
                        if i:
                            self.assertGreaterEqual(rank, rows[i - 1][0])
                            self.assertLessEqual(points, rows[i - 1][3])
                            if rank == rows[i - 1][0]:
                                self.assertEqual(points, rows[i - 1][3])

    def test_cross_date_partnerships(self):
        for key, expected in [('BV-men', 20), ('BV-women', 21)]:
            table = RECORDS[key]['2026-12-21']
            self.assertEqual(table['mode'], 'official')
            official = {r[1]: r for r in table['rows']}
            old = RECORDS[key]['2026-11-30']['rows']
            self.assertEqual(len(old), expected)
            for _, uid, name, _, country in old:
                self.assertEqual((name, country), (official[uid][2], official[uid][-1]))

    def test_partnership_identity(self):
        official = {r[1]: r for r in RECORDS['BV-men']['2026-12-21']['rows']}
        names = ['Anders Mol', 'Christian Sørum']
        team = HISTORY['identity']('NOR', names, official)
        self.assertIn(team[0], official)
        self.assertEqual(team, HISTORY['identity']('NOR', names[::-1], official))
        self.assertNotEqual(team, HISTORY['identity']('NOR', ['Hendrik Mol', names[1]], official))


if __name__ == '__main__':
    unittest.main()
