"""Offline checks for BWF week and FIDE Top Records retention."""
from datetime import date, datetime, timezone
from pathlib import Path
import runpy
import gzip
import json
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

api = runpy.run_path(str(Path(__file__).resolve().parents[1] / 'scripts/history-official.py'))
stamp = date(2026, 12, 1)


def listing(pid=43, cat=6, size=500):
    def entry(i):
        return dict(ranking_publication_id=pid, ranking_category_id=cat,
                    rank=i, points=str(size - i), player1_id=i, player2_id=None,
                    player1_model=dict(id=str(i), name_display_bold=f'Player <b>{i}</b>'))
    return dict(total=size, per_page=size, current_page=1, data=[entry(i) for i in range(1, size+1)])


def records(*rows):
    return ('<table><tr><th>Period</th><th>Position</th><th>Rating</th></tr>' +
            ''.join(f'<tr><td>Top 100 {group} {date}</td><td><span>{rank}</span></td>'
                    f'<td>g</td><td>{elo}</td><td>4</td></tr>' for group, date, rank, elo in rows) +
            '</table>')


class Rankings(unittest.TestCase):
    def test_bwf_identity_and_publication(self):
        issue = api['bwf_issue'](6, stamp, 43, listing())
        self.assertEqual(issue['date'], '2026-12-01')
        self.assertEqual(issue['rows'][0][:3], [1, 'bwf-1', 'Player 1'])
        for invalid in [listing(pid=44), listing(cat=8), listing(size=400)]:
            with self.assertRaises(ValueError):
                api['bwf_issue'](6, stamp, 43, invalid)
        mismatch = listing()
        mismatch['data'][2]['player1_id'] = 9999
        with self.assertRaises(ValueError):
            api['bwf_issue'](6, stamp, 43, mismatch)

    def test_duplicates_do_not_shift_any_published_rank(self):
        result = listing()
        result['data'][90] = result['data'][89].copy()
        issue = api['bwf_issue'](6, stamp, 43, result)
        self.assertEqual(len(issue['rows']), 499)
        self.assertEqual(issue['rows'][90][0], 92)
        result['data'][90]['points'] = '20'
        with self.assertRaises(ValueError):
            api['bwf_issue'](6, stamp, 43, result)

    def test_bwf_pair_keeps_both_players_and_rejects_repeated_partner(self):
        result = listing(cat=10)
        for i, row in enumerate(result['data'], 1001):
            row.update(player2_id=i, player2_model=dict(id=str(i), name_display_bold=f'Other {i}'))
        doc = api['bwf_issue'](10, stamp, 43, result)
        self.assertEqual(doc['rows'][0][1:3], ['bwf-1+1001', 'Player 1 / Other 1001'])
        row = result['data'][0]
        row.update(player2_id=1, player2_model=row['player1_model'])
        with self.assertRaises(ValueError):
            api['bwf_issue'](10, stamp, 43, result)

    def test_fide_distinct_groups_future_issues_and_conflicts(self):
        valid = [('Women', 'November 2026', 1, 2590), ('Players', 'November 2026', 99, 2590)]
        parsed = api['fide_profile'](records(*valid, ('Players', 'January 2027', 70, 2650),
                                            ('Players', 'June 2026', 110, 2541),
                                            ('Juniors', 'December 2024', 20, 2315),
                                            ('Rapid', 'December 2026', 3, 2810)), stamp)
        self.assertEqual(parsed, {('CH-women', '2026-11-01'): (1, 2590),
                                  ('CH-open', '2026-11-01'): (99, 2590)})
        with self.assertRaises(ValueError):
            api['fide_profile'](records(*valid, ('Women', 'November 2026', 12, 2510)), stamp)
        book = {}
        api['insert_fide'](book, 'fide-1', 'A Player', parsed)
        entry = book['CH-women']['2026-11-01']
        self.assertTrue(entry['partial'])
        self.assertEqual(entry['rows'][0][1], 'fide-1')
        self.assertTrue(entry['source'].format(id=1).endswith('event=1'))

    def test_refresh_adds_verified_rows_without_reading_tennis_or_future_data(self):
        live = {'CH-open': {'2026-12-01': {'mode': 'derived', 'rows': [[9, 'fide-100', 'A Name']]}}}
        def read(path):
            self.assertNotIn('TN', path)
            if path == 'data/world-rank/CH.json.gz':
                return api['packed'](live)
            raise FileNotFoundError
        def fetch(url):
            if url == api['FIDE_PROFILE'].format(id=100):
                return records(('Players', 'November 2026', 15, 2734)).encode()
            if 'week?' in url:
                return json.dumps([{'date': '2026-12-01', 'id': 43}, {'date': '2026-12-08', 'id': 44}])
            self.assertIn('publicationId=43', url)
            if 'catId=6&' in url:
                return json.dumps({'results': listing()})
            raise OSError
        with patch('time.sleep'):
            result = api['refresh'](read, datetime(2026, 12, 2, tzinfo=timezone.utc), fetch)
        chess = json.loads(gzip.decompress(result[api['BASE']+'CH.json.gz']))
        self.assertEqual(chess['CH-open']['2026-11-01']['rows'][0][0], 15)
        self.assertNotIn('2026-12-01', chess['CH-open'])
        bwf = json.loads(gzip.decompress(result[api['BASE']+'BD.json.gz']))
        self.assertEqual(len(bwf['BD-MS']['2026-12-01']['rows']), 500)

    def test_source_failure_does_not_overwrite_existing_evidence(self):
        when = datetime(2026, 12, 1, tzinfo=timezone.utc)
        inputs = {api['BASE'] + 'BD.json.gz': api['packed']({'BD-MS': {'2026-10-27': {'rows': [[1]]}}})}
        def offline(url):
            raise OSError('disconnected')
        updates = api['refresh'](inputs.__getitem__, when, offline)
        self.assertEqual(list(updates), [api['BASE'] + 'checkpoint.json'])
        self.assertEqual(api['refresh'](updates.__getitem__, when, offline), {})

    def test_merge_preserves_full_official_issue_and_never_merges_partial_chess_lists(self):
        with TemporaryDirectory() as folder:
            root = Path(folder)
            target = root / api['BASE']
            target.mkdir(parents=True)
            doc = api['bwf_issue'](6, stamp, 43, listing())
            (target / 'BD.json.gz').write_bytes(api['packed']({'BD-MS': {stamp.isoformat(): doc}}))
            (target / 'CH.json.gz').write_bytes(b'not a complete release')
            live = {'mode': 'official', 'full': True}
            groups = {'BD': {'BD-MS': {stamp.isoformat(): live}}}
            with patch.dict(api['merge'].__globals__, ROOT=root):
                api['merge'](groups)
                self.assertIs(groups['BD']['BD-MS'][stamp.isoformat()], live)
                self.assertNotIn('CH', groups)
                groups['BD']['BD-MS'][stamp.isoformat()] = {'mode': 'wiki'}
                api['merge'](groups)
                self.assertEqual(groups['BD']['BD-MS'][stamp.isoformat()], doc)


if __name__ == '__main__':
    unittest.main()
