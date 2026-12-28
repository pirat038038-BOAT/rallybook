import datetime as dt
import gzip
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

if __package__:
    from . import free_world as f
else:
    import free_world as f


class WorldFreeHistory(unittest.TestCase):
    def test_chess_moves_are_the_main_line_per_player(self):
        self.assertEqual(f.moves("1. e4 { [%clk 0:42:00] } 1... c5 2. Nf3 d6 3. d4 1-0"), [3, 2])
        self.assertEqual(f.moves("1. e4 e5 2. Nf3 Nc6 1/2-1/2"), [2, 2])
        for text in ("1-0", "1. f4 (1. d4) g5 1-0", "1. e4 2... e5 1-0", "12. e4 g6 1-0"):
            self.assertIsNone(f.moves(text))

    def test_chess_identity_result_and_archive_month(self):
        tags = dict(Variant='Standard', BroadcastName='Example', Date='2024.10.20',
                    WhiteFideId='10001', BlackFideId='10002', WhiteElo='2310', BlackElo='2490',
                    White='Player A', Black='Player B', Result='1/2-1/2', ECO='B20',
                    GameURL='https://lichess.org/broadcast/sample/event/ab1c2d3e/de6fg789')
        text = '1. e4 c5 2. Nf3 d6 1/2-1/2'
        row = f.chess_match(tags, text, '2024-10')
        self.assertEqual(row['score'], [.5, .5])
        self.assertEqual(row['stats']['Moves'], [2, 2])
        self.assertEqual(row['stats']['Elo'], [2310, 2490])
        for k, v in [('BlackFideId', '10001'), ('Date', '2024.11.03'), ('Result', '1-0'),
                     ('Variant', 'Chess960'), ('GameURL', 'https://example.com/test')]:
            self.assertIsNone(f.chess_match(dict(tags, **{k: v}), text, '2024-10'))

    def test_rugby_stats_must_reconcile_to_both_scores(self):
        logged = dict(try1="Winger 4' c", con1="Half-back 5'", pen2="Centre 40+2'")
        verified = f.rugby_stats(logged, [7, 3])
        self.assertEqual(verified['Tries'], [1, 0])
        self.assertEqual(verified['Penalty goals'], [0, 1])
        self.assertFalse(f.rugby_stats(logged, [7, 6]))
        self.assertFalse(f.rugby_stats({**logged, 'aet': 'yes'}, [7, 3]))
        self.assertFalse(f.rugby_stats({**logged, 'try1': "Penalty try 4'"}, [7, 3]))

    def test_known_teams_are_order_independent_and_gender_scoped(self):
        row = dict(date='2001-03-02', a='France', b='Wales', gender='women')
        key = f.fixture_key(row)
        self.assertFalse(f.already_known(row, {(key, 'men')}))
        self.assertTrue(f.already_known(dict(row, a='WALES', b='France'), {(key, 'women')}))
        self.assertTrue(f.already_known(row, {(key, 'unknown')}))

    def test_recent_never_replaces_a_previous_result(self):
        self.assertEqual(f.previous_month(dt.date(2027, 1, 4)), '2026-12')
        with tempfile.TemporaryDirectory() as work:
            path = Path(work)
            target = path/'free-chess.json.gz'
            base = dict(id='game', date='2026-12-14', ak='a', bk='b', score=[1, 0], periods=[])
            f.write(path, dict(sport='chess', rows=[base], sources=[]))
            previous = target.read_bytes()
            with patch.object(f, 'chess_rows', return_value=[dict(base, score=[0, 1])]):
                with self.assertRaises(ValueError):
                    f.recent(path, path, 'chess', False, dt.date(2027, 1, 4))
            self.assertEqual(previous, target.read_bytes())
            with patch.object(f, 'chess_rows', return_value=[dict(base, id='other')]):
                refreshed = f.recent(path, path, 'chess', False, dt.date(2027, 1, 4))
            self.assertEqual(len(refreshed['rows']), 2)
            f.write(path, refreshed)
            self.assertEqual(len(json.loads(gzip.decompress(target.read_bytes()))['rows']), 2)


if __name__ == '__main__':
    unittest.main()
