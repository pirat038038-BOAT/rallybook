"""Bangkok daily rollover, retained forms, source failures and native refresh."""
import copy
import datetime as dt
import json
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

    def test_closed_table_after_start_preserves_the_current_pair(self):
        self.update()
        slot = R['load'](self.form)['footballTeamSeasons'][self.extra['id']]
        tables, _ = R['LEAGUE']['fetch_tables'](
            {DAY:{'matches':[self.extra]}}, self.fetch, lambda:NOW)
        slot['previous'][0]=None
        saved = copy.deepcopy(slot)
        row = dict(self.extra,start=(NOW-dt.timedelta(minutes=1)).isoformat())
        keys = [R['LEAGUE']['candidate'](self.extra, DAY, NOW)]
        self.assertEqual(R['close_missing'](row,slot,keys,tables,NOW),1)
        self.assertEqual(dict(slot,previous=saved['previous']),saved)
        self.assertEqual(slot['previous'][1],saved['previous'][1])
        self.assertTrue(slot['previous'][0]['afterKickoff'])
        self.assertFalse(slot['previous'][0]['predictionEligible'])
        self.assertEqual(R['close_missing'](row,slot,keys,tables,NOW),0)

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

    def test_retry_only_missing_previous_after_six_hours(self):
        current, prior = [L['S']['source_url'](L[t]) for t in ('TITLE', 'PRIOR')]

        def no_prior(url, ttl):
            response = self.fetch(url, ttl)
            if url == prior:
                raise TimeoutError()
            return response

        self.assertEqual(self.update(no_prior)['errors'], {L['PRIOR']: 'TimeoutError'})
        first = R['load'](self.form)['footballTeamSeasons']
        for row in (self.row, self.extra):
            self.assertEqual(first[row['id']]['previous'], [None, None])
        self.update()
        self.assertEqual(self.calls, [current, prior])

        path = self.root / 'data/football-week-team-attempts.json'
        attempts = json.loads(path.read_text())
        attempts['National_League'] = (NOW - dt.timedelta(hours=6)).isoformat()
        path.write_text(json.dumps(attempts))
        result = self.update()
        self.assertEqual(self.calls, [current, prior, prior])
        self.assertEqual((result['cachedArticles'], result['fetchedArticles']), (1, 1))
        self.assertEqual(result['days'][DAY]['independent']['recoveredPreviousSides'], 4)
        recovered = R['load'](self.form)['footballTeamSeasons']
        for mid, original in first.items():
            self.assertEqual([s['rank'] for s in recovered[mid]['previous']], [4, 3])
            self.assertEqual(dict(recovered[mid], previous=[None, None]), original)

    def test_late_supplemental_fixture_reuses_daily_tables(self):
        overlay = R['load'](self.overlay)
        R['save'](self.overlay, dict(overlay, matches=[]))
        self.update()
        first = R['load'](self.form)['footballTeamSeasons']
        self.assertEqual(set(first), {self.row['id']})
        R['save'](self.overlay, overlay)
        result = self.update()
        self.assertEqual(len(self.calls), 2)
        self.assertEqual((result['cachedArticles'], result['fetchedArticles']), (2, 0))
        self.assertEqual(result['days'][DAY]['independent']['newPairs'], 1)
        saved = R['load'](self.form)['footballTeamSeasons']
        self.assertEqual(saved[self.row['id']], first[self.row['id']])
        late = saved[self.extra['id']]
        self.assertEqual(late['binding'], R['binding'](self.extra))
        self.assertEqual([s['wins'] for s in late['standings']], [4, 3])
        self.assertEqual([s['rank'] for s in late['previous']], [4, 3])

    def test_corrupt_cache_never_supplies_standings(self):
        overlay = R['load'](self.overlay)
        R['save'](self.overlay, dict(overlay, matches=[]))
        self.update()
        before = self.form.read_bytes()
        R['save'](self.overlay, overlay)
        path = self.root / 'data/football-week-table-cache.json.gz'
        cache = R['load'](path)
        cache['articles'][L['TITLE']]['sections'][0][1]['rows'][0]['wins'] = 99
        R['save'](path, cache)
        self.assertEqual(self.update()['cachedArticles'], 1)
        self.assertEqual(self.form.read_bytes(), before)
        path.write_bytes(b'bad gzip')
        result = self.update()
        self.assertEqual(result['errors']['dailyCache'], 'ignored_invalid')
        self.assertEqual(result['cachedArticles'], 0)
        self.assertEqual(self.form.read_bytes(), before)
        self.assertEqual(len(self.calls), 2)

    def test_tables_expire_at_bangkok_midnight(self):
        midnight = NOW.replace(hour=0)
        before = midnight - dt.timedelta(seconds=1)
        for path in (self.primary, self.overlay):
            board = R['load'](path)
            board['matches'][0]['checkedAt'] = before.isoformat()
            R['save'](path, board)

        def run_at(now):
            return R['run'](self.root, online=True, write=True, clock=lambda: now, delay=0,
                            fetch=lambda url, ttl: (self.fetch(url, ttl)[0], now.isoformat()))

        self.assertEqual(run_at(before)['fetchedArticles'], 2)
        result = run_at(midnight)
        self.assertEqual((result['cachedArticles'], result['fetchedArticles']), (0, 2))
        self.assertEqual(result['days'][DAY]['independent']['refreshedPairs'], 2)
        self.assertEqual(len(self.calls), 4)
        self.assertEqual(R['load'](self.root / 'data/football-week-table-cache.json.gz')['date'], DAY)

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
        result = self.update()
        self.assertEqual(result['days'][DAY]['state'], 'checked')
        self.assertIn('overlay:'+DAY, result['errors'])
        self.assertEqual(set(R['load'](self.form)['footballTeamSeasons']), {self.row['id']})
        self.assertEqual(self.overlay.read_bytes(), b'bad gzip')

    def test_provider_maps_preserved_while_adding_missing_prior(self):
        form = R['load'](self.form)
        form['providerStandings'] = {self.row['id']: {'marker': 'primary'}}
        form['supplementalStandings'] = {self.extra['id']: {'marker': 'secondary'}}
        R['save'](self.form, form)
        self.update()
        result = R['load'](self.form)
        for field in ('providerStandings', 'supplementalStandings'):
            self.assertEqual(result[field], form[field])
            for mid in form[field]:
                self.assertTrue(all(result['footballTeamSeasons'][mid]['previous']))

    def test_older_current_table_can_only_supply_previous_when_clubs_match(self):
        self.update()
        form = R['load'](self.form)
        slots = form['footballTeamSeasons']
        for item in slots.values():
            item['previous'][0] = None
        slots[self.extra['id']]['sourceTeamIds'].reverse()
        R['save'](self.form, form)
        path = self.root / 'data/football-week-table-cache.json.gz'
        tables = R['CACHE']['unpack'](R['load'](path), NOW, R['LEAGUE'])
        for section in tables[L['TITLE']].values():
            section['checkedAt'] = (NOW - dt.timedelta(hours=1)).isoformat()
        R['save'](path, R['CACHE']['pack'](tables, NOW, R['LEAGUE']))
        self.update()
        after = R['load'](self.form)['footballTeamSeasons']
        self.assertEqual(after[self.extra['id']], slots[self.extra['id']])
        restored = after[self.row['id']]
        self.assertEqual(restored['previous'][0]['rank'], 4)
        restored['previous'][0] = None
        self.assertEqual(restored, slots[self.row['id']])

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
