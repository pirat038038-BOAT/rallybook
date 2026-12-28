"""Offline Korisliiga parsing, cache and fixture linkage checks."""
from datetime import datetime, timedelta, timezone
import gzip
import importlib.util
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

spec = importlib.util.spec_from_file_location('fi', Path(__file__).with_name('league-feed-fi.py'))
fi = importlib.util.module_from_spec(spec)
spec.loader.exec_module(fi)
NOW = datetime(2026, 12, 28, 5, tzinfo=timezone.utc)
LEAGUE = dict(id='0bcc924c46009b06e6', division='BB-XBB8B7DC1DE0', country='Finland',
              league='Korisliiga', season='2026', gender='Men', kind='League')
FIXTURE = dict(code='BB', league='Korisliiga', edition=LEAGUE['id'], division=LEAGUE['division'],
               a='Kataja', b='UU-Korihait Uusikaupunki')


def page():
    rows = []
    # Equal scores throughout so any re-ranking of teams would be detected.
    for n, pid in enumerate('58615 678 1593 1864 2912 1026 3989 10242 1642 1022 20925 12761'.split(), 1):
        club = fi.CLUBS[pid][0]
        rows.append(f'<tr><td><div>{n}</div></td><td><a href="https://basketball.eurobasket.com/team/'
                    f'{club}/{pid}">{club}</a></td><td>10</td><td>5</td><td>5</td></tr>')
    return ('<div class="menicon">Men</div><div class="PageTitle">Korisliiga Standings (2026-2027)</div>'
            '<div id="overall"><table class="FullStandingTable">'
            '<tr><th>#</th><th>Team</th><th>Games</th><th>Won</th><th>Lost</th></tr>'
            + ''.join(rows) + '</table></div>').encode()


class TestKorisliiga(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.enterContext(patch.object(fi, 'ROOT', Path(temp.name)))
        self.clock = self.enterContext(patch.object(fi, 'datetime', wraps=datetime))
        self.clock.now.return_value = NOW
        self.fetch = self.enterContext(patch.object(fi, 'fetch', return_value=page()))
        self.files = fi.refresh({}.__getitem__)
        path = fi.ROOT / fi.FILE
        path.parent.mkdir(parents=True)
        path.write_bytes(self.files[fi.FILE])

    def test_fixture_order_and_provenance(self):
        position = fi.resolver(None, 'BB')
        for name, expected in [('Kataja', 4), ('UU-Korihait Uusikaupunki', 6), ('Salon Vilpas Vikings', 3),
                               ('KTP Kotka', 2), ('Helsinki Seagulls', 5), ('Lokoko Bisons', 12),
                               ('Kipinä Basket', 1), ('Pyrinto Tampereen', 9)]:
            for side in 'ab':
                result = position(LEAGUE, {**FIXTURE, side: name}, side)
                self.assertEqual(result[:2], [expected, 'source'])
                self.assertEqual(result[3:6], [NOW.isoformat(), 'Eurobasket', '2026'])
                self.assertEqual(result[9], fi.SOURCE)

    def test_no_leakage(self):
        position = fi.resolver(None, 'BB')
        for change in [dict(league='Korisliiga B'), dict(country='Sweden'), dict(gender='Women'),
                       dict(season='2025'), dict(kind='Cup')]:
            self.assertIsNone(position({**LEAGUE, **change}, FIXTURE, 'a'))
        for change in [dict(edition='other'), dict(division='other'), dict(a='Kataja II')]:
            self.assertIsNone(position(LEAGUE, {**FIXTURE, **change}, 'a'))
        self.assertIsNone(fi.resolver(None, 'TN')(LEAGUE, FIXTURE, 'a'))
        self.clock.now.return_value += timedelta(days=4)
        self.assertIsNone(fi.resolver(None, 'BB')(LEAGUE, FIXTURE, 'a'))

    def test_layout_and_integrity(self):
        for token in [b'2026', b'menicon', b'overall', b'Team', b'/58615"', b'<div>12</div>', b'<td>5</td>']:
            with self.assertRaises(ValueError):
                fi.parse(page().replace(token, b'invalid', 1), NOW)

    def test_refresh(self):
        self.assertEqual(fi.refresh(self.files.__getitem__), {})
        self.fetch.assert_called_once()
        self.clock.now.return_value += timedelta(hours=7)
        doc = json.loads(gzip.decompress(self.files[fi.FILE]))
        doc['rows']['678']['played'] += 1
        self.assertEqual(fi.refresh(lambda _: gzip.compress(json.dumps(doc).encode())), {})
        self.assertIn(fi.FILE, fi.refresh(self.files.__getitem__))
        self.fetch.side_effect = TimeoutError
        self.assertEqual(fi.refresh(self.files.__getitem__), {})


if __name__ == '__main__':
    unittest.main()
