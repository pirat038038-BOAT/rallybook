"""Run offline using python3 tests/history-tt-prices.py."""
from pathlib import Path
from unittest.mock import patch
from urllib.error import HTTPError
import gzip
import json
import runpy
import unittest

tt = runpy.run_path(str(Path(__file__).resolve().parents[1] / 'scripts/history-tt-prices.py'))
util = tt['UTIL']
now = util['instant']('2026-12-29T00:00:00Z')
game = dict(id='TT1/2026/q1', source=tt['PREFIX']+'part-1', provider='Scores24',
            date='2026-12-08', start='2026-12-07T19:00:00Z', status='completed',
            a='Alice', b='Bea', score='3 - 1', winner='a')
ref = {tt['NATIVE']+'id1': [game['date'], game['id']]}
fixture = ['part-1', 'id1', game['start'], 'Alice', 'Bea', 3, 1, game['id']]
priced = fixture + [[1.55, 2.25], '2026-12-09T00:00:00Z']
doc = {'prices': {'id1': priced}}
pending = {'pending':[fixture], 'prices':{}}


class TableTennis(unittest.TestCase):
    def test_ref_map_and_active_exclusion(self):
        self.assertEqual(tt['seed']([game], ref, set(), now), [fixture])
        self.assertFalse(tt['seed']([game], ref, {game['source']}, now))
        self.assertFalse(tt['seed']([game], {**ref, tt['NATIVE']+'other': next(iter(ref.values()))}, set(), now))
        self.assertFalse(tt['seed']([game, game], ref, set(), now))
        self.assertFalse(tt['seed']([dict(game, date='2026-12-07')], ref, set(), now))

    def test_orientation_and_identity(self):
        row = dict(game)
        self.assertEqual(tt['attach']({'k':[row]}, doc, now), 1)
        self.assertEqual(row['prices'], [1.55, 2.25])
        self.assertEqual(row['phase'], 'archive')
        self.assertNotIn('at', row)
        self.assertEqual(tt['attach']({'k':[row]}, doc, now), 0)
        for change in (dict(id='another'), dict(a='Other'), dict(start='2026-12-07T19:01:00Z'),
                       dict(source=tt['PREFIX']+'different'), dict(score='3 - 2'),
                       dict(winner='b'), dict(historyIdentityReview=True)):
            self.assertFalse(tt['attach']({'k':[dict(game, **change)]}, doc, now), change)

    def test_bounded_retries(self):
        state = {tt['FILE']:util['packed'](pending)}
        with patch.dict(util, {'collect':lambda code, chunk: {'id1': priced}}):
            result = tt['refresh'](state.get)
        payload = json.loads(gzip.decompress(result[tt['FILE']]))
        self.assertEqual(payload['prices'], doc['prices'])
        self.assertFalse(payload['pending'])
        self.assertFalse(tt['refresh'](result.get))
        with patch.dict(util, {'collect':lambda *args: (_ for _ in ()).throw(HTTPError('', 429, '', {}, None))}):
            retry = tt['refresh'](state.get)
        self.assertEqual(json.loads(gzip.decompress(retry[tt['FILE']]))['pending'], pending['pending'])
        self.assertFalse(tt['refresh'](retry.get))


if __name__ == '__main__':
    unittest.main()
