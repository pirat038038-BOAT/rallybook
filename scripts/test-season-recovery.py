"""Manual, offline checks. Run python3 scripts/test-season-recovery.py."""
from collections import Counter, defaultdict
from datetime import datetime, timezone
from itertools import chain
from pathlib import Path
import runpy
import unittest

HERE = Path(__file__).resolve().parent
R = runpy.run_path(str(HERE/'season-recovery.py'))
T = runpy.run_path(str(HERE/'season-tables.py'))
DAY, KICK = '2026-03-02', '2026-03-02T09:00:00Z'
KEY = ('Test', 'Division')
NOW = datetime(2026, 3, 3, tzinfo=timezone.utc)


def fixture(**values):
    return dict(dict(id='native', date=DAY, start=KICK, a='North', b='South',
                     score='1 - 3', status='completed', provider='Original'), **values)


def feed(a='South', b='North', utc=KICK, mid='007', score=(3, 1)):
    return [mid, DAY, utc, *KEY, a, b, *score, [1.6, 4.1, 5.2]]


def recover(rows, *items, women=None, mapped=True):
    counts = defaultdict(Counter)
    R['fill_tv']('FB', {'s': {'division': 'FB-DEMO'}}, {'s': rows},
                 {KEY: 'FB-DEMO'} if mapped else {}, {KEY: women}, lambda *_: 's',
                 counts, NOW, items)
    return counts['FB-DEMO']


class Recovery(unittest.TestCase):
    def test_verified_reversal(self):
        row = fixture(checkedAt=KICK)
        self.assertEqual(recover([row], feed())['quotes'], 1)
        self.assertEqual(row['prices'], [5.2, 4.1, 1.6])
        self.assertEqual((row['matchProvider'], row['matchCheckedAt']), ('Original', KICK))
        self.assertNotIn('checkedAt', row)
        for bad in (feed(score=(1, 3)), feed(utc='2026-03-02T15:00:00Z')):
            rows = [fixture()]
            recover(rows, bad)
            self.assertEqual(rows, [fixture()])

    def test_protect_existing_quote_and_ambiguous_results(self):
        for rows in ([fixture(prices=[2, 3, 4], book='Local')], [fixture(), fixture(id='other')]):
            before = [dict(r) for r in rows]
            recover(rows, feed())
            self.assertEqual(rows, before)

    def test_unconfirmed_needs_mapping_and_near_kickoff(self):
        pending = fixture(status='unconfirmed', score=None)
        for event, mapped in [(feed(), False), (feed('South', 'West'), True),
                              (feed(utc='2026-03-02T09:16:00Z'), True)]:
            rows = [pending.copy()]
            recover(rows, event, mapped=mapped)
            self.assertEqual(rows, [pending])
        stats = recover([pending], feed())
        self.assertEqual(stats['verified'], 1)
        self.assertEqual((pending['score'], pending['winner'], pending['status']), ('1 - 3', 'b', 'completed'))

    def test_duplicate_provider_id(self):
        rows = []
        recover(rows, feed(), feed('West', 'East'))
        recover(rows, feed())
        self.assertEqual([x['id'] for x in rows], ['tvevents-007'])

    def test_both_sides_must_match_gender_rule(self):
        for rule in (True, False):
            for a, b in [('A', 'B'), ('A W', 'B W'), ('A W', 'B'), ('A', 'B W')]:
                rows = []
                recover(rows, feed(a, b), women=rule)
                self.assertEqual(len(rows), int(a.endswith(' W') == b.endswith(' W') == rule))

    def test_registry_and_archive_routes(self):
        grab = R['grab']
        reg = grab('register.json')
        self.assertEqual(len(reg), 938)
        self.assertEqual(Counter(r['code'] for r in reg.values()), dict(FB=358, BB=225, VB=355))
        for ref, r in reg.items():
            self.assertEqual(ref, r['ref'])
            self.assertTrue(ref.startswith(r['code']))
        for path in R['ROOT'].glob('tv-*.json.gz'):
            code = path.name.split('-')[1].split('.')[0]
            archive = grab(path.name)
            self.assertEqual(len(archive), len({m[0] for m in archive}), code)
            keys = {tuple(m[3:5]) for m in archive}
            links = grab(code+'.json', {})
            routes = {}
            extras = ((None, item) for item in grab(code+'-more.json', []))
            for ref, item in chain(links.items(), extras):
                if ref:
                    self.assertEqual(reg[ref]['code'], code)
                    if 'women' in item:
                        self.assertIs(item['women'], reg[ref]['gender']=='Women')
                else:
                    self.assertIn('division', item)
                self.assertTrue(item.get('division') or item.get('tv'))
                div = item.get('division') or code+'-'+ref
                self.assertTrue(div.startswith(code+'-'), div)
                for pair in item['tv']:
                    k = tuple(pair)
                    self.assertIn(k, keys)
                    self.assertEqual(routes.setdefault(k, div), div, k)


class Tables(unittest.TestCase):
    def test_points_and_summary(self):
        # Empty source directory forces deterministic calculations.
        for code in ('FB', 'FS', 'VB', 'BB'):
            fn = T['prepare'](HERE, code)
            rows = [fixture(score='3 - 2'), fixture(id='live', status='live'),
                    fixture(id='postponed', status='postponed')]
            table = fn({'kind': 'League'}, rows)
            a, b = table['groups'][0]['rows']
            self.assertEqual((a[1], a[2], a[3], a[9], b[9]), ('North', 1, 1, 100, 0))
            self.assertEqual((a[8], b[8]), {'VB': (2, 1), 'BB': (None, None)}.get(code, (3, 0)))
            self.assertEqual(table['type'], 'summary' if code == 'BB' else 'computed')
            cup = fn({'kind': 'Cup'}, rows)
            self.assertTrue(all(r[0] is None and r[8] is None for r in cup['groups'][0]['rows']))
            self.assertIsNone(fn({'kind': 'League'}, rows[1:]))


if __name__ == '__main__':
    unittest.main()
