"""Offline tests for the rugby match-player join."""
import io
import gzip
import json
import tempfile
import unittest
import zipfile

if __package__:
    from . import free_rugby_players as rp
else:
    import free_rugby_players as rp


def archive(extra=''):
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, 'w') as z:
        z.writestr('games.csv', 'game_id,sport,date,home_team,away_team,home_score,away_score,has_lineup,has_match_stats\n'
                   '42,union,2023-01-01,A,B,7,0,True,True\n')
        z.writestr('lineups.csv', 'game_id,side,team,player_id,player_name\n'
                   '42,home,A,11,Ann\n42,away,B,22,Bee\n42,away,A,33,Cat\n42,home,A,44,Dot\n')
        z.writestr('team_match_stats.csv', 'game_id,side,tackles,runs,metres,missed_tackles,tries\n'
                   '42,home,70,45,450,10,1\n42,away,33,39,290,6,0\n')
        z.writestr('player_match_stats.csv', 'game_id,side,player_id,player_name,starter,'+','.join(rp.KEYS)+'\n'
                   '42,home,11,Ann,True,1,7,2,3,13,0,\n42,away,22,Bee,True,0,0,0,5,,0,1\n'
                   '42,away,33,Cat,True,0,0,1,0,0,0,0\n42,away,44,Dot,True,0,0,1,0,0,0,0\n'+extra)
    buf.seek(0)
    return zipfile.ZipFile(buf)


class PlayerTests(unittest.TestCase):
    def test_check_team_side_signed_keys_and_nulls(self):
        with archive() as z, tempfile.TemporaryDirectory() as folder:
            target = rp.save(z, folder)
            self.assertIsNotNone(z.fp)
            doc = json.loads(gzip.decompress(target.read_bytes()))
            self.assertEqual(doc['schema'], 1)
            self.assertEqual(doc['rows'], {'vig-rugby-42': [
                [['11', 'Ann', 1, 7, 2, 3, 13, 0, None]],
                [['22', 'Bee', 0, 0, 0, 5, None, 0, 1]]]})

    def test_ambiguous_duplicate_id(self):
        with archive('42,home,11,Ann,True,1,7,3,4,15,0,0\n') as z:
            self.assertEqual(rp.extract(z), {})

    def test_missing_team_metrics_do_not_become_zero(self):
        r = {k: '0' for k in rp.KEYS}
        r.update(points='3', player_id='111', player_name='Ann', starter='True')
        self.assertIsNone(rp.player(r, {}, 0))
        self.assertEqual(rp.player(r, {}, 3)[4:], [None, None, None, None, None])


if __name__ == '__main__':
    unittest.main()
