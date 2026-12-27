"""Offline verification of the historical broadcast supplement."""
import collections
import datetime as dt
import unittest
if __package__:
    from . import player_chess as chess
else:
    import player_chess as chess


class HistoricalChess(unittest.TestCase):
    def test_only_finished_matching_rounds_and_verified_ids(self):
        checked = dt.datetime(2026, 2, 1, tzinfo=dt.timezone.utc)
        url = 'https://lichess.org/broadcast/test/round-1/abcdefgh'
        rd = dict(id='abcdefgh', name='Round 1', startsAt=1768661100000, finished=True, url=url)
        doc = dict(tour={'name': 'Fixture'}, rounds=[rd])
        headers = dict(Event='Test', White='Family, Given', Black='Opponent', WhiteFideId='123',
                       BlackFideId='456', Result='1/2-1/2', Variant='Standard', GameURL=url+'/ABCD1234')

        def rows(terminal='1/2-1/2', **changes):
            tags = {**headers, **changes}
            pgn = '\n'.join(f'[{k} "{v}"]' for k,v in tags.items())+'\n\n'+terminal
            return list(chess.parse(doc, pgn.encode(), checked))

        game, = rows()
        self.assertEqual((game['a'],game['aId'],game['bId']), ('Given Family','fide-123','fide-456'))
        self.assertEqual((game['winner'],game['score']), ('draw',[.5,.5]))
        for change in ({'WhiteFideId':''},{'WhiteFideId':'456'},{'terminal':'0-1'},
                       {'GameURL':url.replace('test','other')+'/ABCD1234'},{'Variant':'Chess960'}):
            self.assertEqual(rows(**change),[])
        rd['finished'] = False
        self.assertEqual(rows(),[])
        rd.update(finished=True, startsAt=checked.timestamp()*1000+1)
        self.assertEqual(rows(),[])

    def test_historical_games_and_roles(self):
        doc = chess.CUE['read'](chess.DEST)
        extra = chess.CUE['read'](chess.ROOT / 'dist/center-feeds/EX-chess.json.gz')
        self.assertEqual(doc['sport'],'chess')
        self.assertEqual(doc['attribution'],chess.ATTRIBUTION)
        self.assertGreaterEqual(len({r['competition'] for r in doc['matches']}),3)
        seen = {m['id'] for m in extra['matches']}
        players = collections.defaultdict(set)
        for r in doc['matches']:
            self.assertNotIn(r['id'],seen)
            seen.add(r['id'])
            self.assertEqual(r['provider'],'Lichess')
            self.assertEqual(r['status'],'completed')
            self.assertNotEqual(r['aId'],r['bId'])
            for side in ('a','b'):
                self.assertRegex(r[side+'Id'], r'^fide-[1-9]\d{0,11}$')
                players[r[side+'Id']].add(side)
            self.assertEqual(r['score'],{'a':[1,0],'b':[0,1],'draw':[.5,.5]}[r['winner']])
            self.assertTrue(r['source'].startswith('https://lichess.org/broadcast/'))
            self.assertEqual(r['id'],'lichess-'+'-'.join(r['source'].split('/')[-2:]))
            self.assertEqual(r['date'],chess.CUE['day'](chess.CUE['instant'](r['start'])))
            self.assertLessEqual(r['start'],r['checkedAt'])
            self.assertLessEqual(r['checkedAt'],doc['checkedAt'])
            self.assertNotIn('moves',r)
        self.assertGreater(sum(len(sides)==2 for sides in players.values()),30)
