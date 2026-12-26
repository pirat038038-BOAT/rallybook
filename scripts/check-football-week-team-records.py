"""Bangkok daily rollover, retained forms, source failures and native refresh."""
import copy
import datetime as dt
import runpy
import tempfile
import unittest
from pathlib import Path
from urllib.error import HTTPError

HERE = Path(__file__).parent
R = runpy.run_path(str(HERE/'football-week-team-records.py'))
L = runpy.run_path(str(HERE/'check-football-week-league-source.py'))
N = runpy.run_path(str(HERE/'check-football-week-standings.py'))
DAY, NOW = L['DAY'], L['NOW']
W = R['WEEK']


class TeamRecords(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.calls = []
        self.row, self.extra = L['beta'](), L['overlay']()
        self.board = dict(sport='football', date=DAY, matches=[self.row])
        self.primary = self.put('sports-daily/football', self.board)
        self.overlay = self.put('moviodds-daily/football', dict(self.board, matches=[self.extra], supplementalOnly=True))
        self.form = self.put('sports-detail/football/form', {'matches': {}, 'marker': 'retain'})

    def put(self, path, data):
        dest = self.root / 'dist' / path / (DAY+'.json.gz')
        dest.parent.mkdir(parents=True, exist_ok=True)
        R['save'](dest, data)
        return dest

    def fetch(self, url, ttl):
        self.calls.append(url)
        title = L['TITLE'] if url == L['S']['source_url'](L['TITLE']) else L['PRIOR']
        return L['article'](title), NOW.isoformat()

    def update(self, fetch=None):
        return R['run'](self.root, online=True, write=True, clock=lambda: NOW, fetch=fetch or self.fetch, delay=0)

    def test_both_boards_once_per_bangkok_day(self):
        before = self.primary.read_bytes(), self.overlay.read_bytes()
        result = self.update()
        self.assertEqual(result['days'][DAY]['independent']['newPairs'], 2)
        self.assertEqual(len(self.calls), 2)
        doc = R['load'](self.form)
        self.assertEqual(doc['marker'], 'retain')
        for row in [self.row, self.extra]:
            item = doc['footballTeamSeasons'][row['id']]
            self.assertEqual(item['binding'], R['binding'](row))
            self.assertEqual([s['rank'] for s in item['previous']], [4, 3])
            self.assertEqual([s['wins'] for s in item['standings']], [4, 3])
        mtime = self.form.stat().st_mtime_ns
        self.assertEqual(self.update()['fetchedArticles'], 0)
        self.assertEqual(len(self.calls), 2)
        self.assertEqual(self.form.stat().st_mtime_ns, mtime)
        self.assertEqual(before, (self.primary.read_bytes(), self.overlay.read_bytes()))
        boards = {DAY: R['load_day'](self.root/'dist', DAY)}
        self.assertEqual(R['needed'](boards, NOW, {}), [])
        yesterday = '2026-12-25T16:59:59Z'
        for rec in boards[DAY]['form']['footballTeamSeasons'].values():
            rec['checkedAt'] = yesterday
        for row in boards[DAY]['matches']:
            row['checkedAt'] = yesterday
        midnight = dt.datetime.fromisoformat('2026-12-25T17:00:00Z')
        self.assertEqual(R['needed'](boards, midnight, {'National_League':yesterday}), ['National_League'])

    def test_preserves_data_and_suppresses_retry_after_rate_limit(self):
        def limited(url, ttl):
            self.calls.append(url)
            raise HTTPError(url, 429, 'limited', {}, None)
        before = self.form.read_bytes()
        self.assertEqual(self.update(limited)['errors'], {L['TITLE']:'HTTPError'})
        self.assertEqual(self.update()['fetchedArticles'], 0)
        self.assertEqual(self.form.read_bytes(), before)
        self.assertEqual(len(self.calls), 1)

    def test_invalid_overlay_isolated(self):
        self.overlay.write_bytes(b'bad gzip')
        before = self.form.read_bytes()
        self.assertEqual(self.update()['days'][DAY]['state'], 'retained_invalid')
        self.assertEqual(self.form.read_bytes(), before)
        self.assertFalse(self.calls)

    def test_native_refresh_is_atomic_and_id_bound(self):
        f = N['Standings']()
        f.setUp()
        row = f.row
        N['apply']([row], f.doc, f.day, f.now)
        self.assertTrue(W['due_for_refresh'](row, f.now))
        f.table['checkedAt'] = '2026-12-31T15:00:00Z'
        for change in [dict(teamId='999'), dict(played=4), dict(wins=3)]:
            bad = copy.deepcopy(row)
            bad['standings'][1].update(change)
            old = copy.deepcopy(bad)
            self.assertEqual(W['refresh_pairs']([bad], f.doc, f.day, f.now), 0)
            self.assertEqual(bad, old)
        self.assertEqual(W['refresh_pairs']([row], f.doc, f.day, f.now), 1)
        self.assertFalse(W['due_for_refresh'](row, f.now))
        self.assertEqual([s['checkedAt'] for s in row['standings']], [f.table['checkedAt']]*2)


if __name__ == '__main__':
    unittest.main()
