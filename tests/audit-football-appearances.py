"""Offline fixtures for football-career.js appearance coverage."""
import contextlib
import csv
import gzip
import io
import json
from pathlib import Path
import runpy
import tempfile
import unittest

module = runpy.run_path(str(Path(__file__).resolve().parents[1] / 'scripts/audit-football-appearances.py'))
audit, main = module['audit'], module['main']


def roster(team, year, apps, league='eng.1'):
    return [team, year, league, 7, 'F', dict(apps=apps), '', year[:4]]


def game(n, season='2025/26', feed=None, code='E0'):
    return dict(id=f'{code}/2526/{n}', day=f'2025-09-{n:02}', feed=feed, league='Other',
                season=season, aId='1', bId='2', score=[3, 0])


def log(index, side, role):
    return [index, side, dict(role=role)]


class AppearanceAuditTest(unittest.TestCase):
    def setUp(self):
        self.index = {
            'people': {'10': {'name': 'สมพล', 'played': 3}, '20': {'name': '=SUM(1)'},
                       '30': {'name': 'คลัง'}, '40': {'name': 'Sam'}, '50': {'name': 'Sam'}},
            'teams': {'1': {'name': 'A'}, '2': {'name': 'B'}},
            'totals': {'10': [roster('1', '2025-26', 2), roster('2', '2025', 1)],
                       '20': [roster('1', '2025', None)],
                       '30': [roster('1', '2025', 0)],
                       '40': [roster('2', '2025', 1)],
                       '50': [roster('1', '', None)]},
        }
        self.history = {
            'games': [game(1, '2025'), game(2), game(3, code='FAC'), game(4, feed='eng.1', code='FAC'),
                      game(5, season=''), game(6, code='ZZ'), game(7)],
            'logs': {
                '10': [log(0, 0, 'starter'), log(1, 1, 'sub'), log(2, 0, 'played'), log(3, 0, 'bench')],
                '20': [log(1, 0, 'unused'), log(4, 0, 'listed')],
                '40': [log(1, 1, 'bench')],
                '50': [log(4, 0, 'sub'), log(5, 0, None)],
            },
        }

    def test_summary_denominators_and_sheet_roles(self):
        r, _, _ = audit(self.index, self.history)
        self.assertEqual((r['profiles'], r['playersWithSheets'], r['playersWithPlayed']), (5, 4, 2))
        self.assertEqual((r['playersWithoutPlayed'], r['playersWithoutSheets']), (3, 1))
        self.assertEqual((r['matches'], r['matchesWithSheets'], r['teamSheets']), (7, 6, 7))
        self.assertEqual((r['entries'], r['confirmed'], r['bench'], r['unused'], r['otherRole']), (9, 4, 2, 1, 1))
        self.assertEqual((r['unknown'], r['undated'], r['zero'], r['extra']), (2, 1, 1, 3))
        self.assertEqual((r['complete'], r['partial'], r['missing'], r['excess']), (1, 1, 1, 0))
        self.assertEqual((r['observed'], r['expected'], r['coverage']), (2, 4, 50.0))
        self.assertEqual(r['shortWithOtherClub'], 1)
        self.assertEqual(r['shortEqualsCombined'], 1)
        self.assertEqual(r['sheetMatchesByYear'], {'2025': 6})

    def test_competition_team_and_player_season_normalization(self):
        _, clubs, rows = audit(self.index, self.history)
        keys = {(pid, *key): (state, other, counts['confirmed']) for key, pid, state, _, other, counts in rows}
        self.assertEqual(keys['10', 'eng.1', '2025/26', '1'], ('partial', 1, 1))
        self.assertEqual(keys['10', 'eng.1', '2025', '2'], ('complete', 1, 1))
        self.assertEqual(keys['10', 'eng.fa', '2025/26', '1'], ('extra', 0, 1))
        self.assertEqual(clubs['eng.1', '2025/26', '1']['bench'], 1)
        self.assertEqual(clubs['eng.1', '2025', '2']['matches'], 1)
        self.assertEqual(keys['50', 'eng.1', '', '1'], ('unknown', 0, 0))
        self.assertEqual(keys['50', 'eng.1', '2025', '1'], ('extra', 0, 1))
        self.assertIn(('50', 'Other', '2025/26', '1'), keys)
        self.assertEqual(module['game_key'](game(1, code='WFAC'))[0], 'eng.w.fa')
        self.assertFalse(module['same_year']('2025/26', '2025/27'))

    def test_excess_never_offsets_another_players_shortfall(self):
        self.index['totals']['10'][1][5]['apps'] = 0
        r, _, _ = audit(self.index, self.history)
        self.assertEqual((r['excess'], r['observed'], r['covered'], r['gap'], r['coverage']), (1, 2, 1, 2, 33.33))
        for roster_rows in self.index['totals'].values():
            for row in roster_rows:
                row[5]['apps'] = False
        r, _, _ = audit(self.index, self.history)
        self.assertEqual(r['unknown'], 6)
        self.assertIsNone(r['coverage'])

    def test_refuse_ambiguous_or_corrupt_counts(self):
        for label, mutate in [
            ('duplicate match ID', lambda ix, h: h['games'].append(game(1))),
            ('duplicate fixture', lambda ix, h: h['games'].append(game(1, code='XX'))),
            ('duplicate player', lambda ix, h: h['logs']['10'].append(log(0, 1, 'sub'))),
            ('duplicate season', lambda ix, h: ix['totals']['10'].append(roster('1', '2025/26', 2))),
            ('invalid sheet', lambda ix, h: h['logs']['10'].append(log(-1, 0, 'starter'))),
            ('invalid sheet', lambda ix, h: h['logs']['10'].append(log(5, True, 'starter'))),
            ('unknown player', lambda ix, h: h['logs'].update(x=[])),
            ('played count', lambda ix, h: ix['people']['10'].update(played=4)),
        ]:
            with self.subTest(label=label):
                ix, h = json.loads(json.dumps([self.index, self.history]))
                mutate(ix, h)
                with self.assertRaisesRegex(ValueError, label):
                    audit(ix, h)


    def test_sharded_packets_match_legacy_and_reject_stale_or_misplaced_shards(self):
        with tempfile.TemporaryDirectory() as d:
            folder = Path(d)
            index = {**self.index, 'packets': dict(legacy=False, generation='current', count=2)}
            shards = [{}, {}]
            for pid, logs in self.history['logs'].items():
                shards[module['bucket'](pid, 2)][pid] = logs

            def write(name, **doc):
                target = folder / f'football-{name}.json.gz'
                target.write_bytes(gzip.compress(json.dumps(doc).encode()))

            def report():
                history = module['load_history'](folder, index)
                return audit(index, history, keep_players=False)

            write('games', games=[], logs={})  # Stale legacy output must be ignored.
            write('fixtures', generation='current', games=self.history['games'])
            for i, logs in enumerate(shards):
                write(f'player-{i}', generation='current', logs=logs)
            expected = audit(self.index, self.history, keep_players=False)
            self.assertEqual(report(), expected)
            write('fixtures', generation='previous', games=self.history['games'])
            with self.assertRaisesRegex(ValueError, 'wrong generation for football-fixtures'):
                report()
            write('fixtures', generation='current', games=self.history['games'])
            write('player-1', generation='previous', logs=shards[1])
            with self.assertRaisesRegex(ValueError, 'wrong generation for football-player-1'):
                report()
            write('player-1', generation='current', logs=shards[0])
            with self.assertRaisesRegex(ValueError, 'wrong packet'):
                report()

    def test_cli_csv_and_utf8(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            folder = root / 'center/data/athletes'
            folder.mkdir(parents=True)
            for kind, data in [('index', self.index), ('games', self.history)]:
                with gzip.open(folder / f'football-{kind}.json.gz', 'wt', encoding='utf-8') as output:
                    json.dump(data, output)
            clubs, players = root / 'clubs.csv', root / 'players.csv'
            with contextlib.redirect_stdout(io.StringIO()) as buffer:
                main([d, '--csv', str(clubs), '--players', str(players)])
            report = json.loads(buffer.getvalue())
            for path, key in [(clubs, 'clubGroups'), (players, 'seasonGroups')]:
                self.assertTrue(path.read_bytes().startswith(b'\xef\xbb\xbf'))
                with path.open(encoding='utf-8-sig', newline='') as src:
                    rows = list(csv.DictReader(src))
                self.assertEqual(len(rows), report[key])
                self.assertEqual(sum(int(r['ลงเล่นยืนยัน']) for r in rows), 4)
            self.assertIn("'=SUM(1)", {r['นักเตะ'] for r in rows})
            self.assertEqual({r['ยอดลงเล่นฤดูกาล'] for r in rows if r['นักเตะ'] == 'คลัง'}, {'0'})
            self.assertEqual({r['ยอดลงเล่นฤดูกาล'] for r in rows if r['รหัสนักเตะ'] == '20'}, {''})


if __name__ == '__main__':
    unittest.main()
