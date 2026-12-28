"""Offline checks for sport-scoped match references and observable price times."""
import unittest
import gzip
import json
import runpy
from datetime import datetime,timezone,timedelta
from pathlib import Path

HERE=Path(__file__).resolve().parent
meet=runpy.run_path(str(HERE/'meeting-index.py'))
quotes=runpy.run_path(str(HERE/'observe-odds.py'))
now=datetime(2026,12,20,8,tzinfo=timezone.utc)
game=dict(code='FB',status='scheduled',a='Alpha',b='Beta',book='example',date='2026-12-20',
          id='game-1',prices=[1.1,5,17],checkedAt='2026-12-20T07:56:01Z',start='2026-12-20T09:00:00Z',phase='pre',provider='test')

class Tests(unittest.TestCase):
    def test_quotes(self):
        capture=quotes['capture']
        first=capture([game],None,now)
        self.assertTrue(first)
        self.assertIsNone(capture([dict(game,checkedAt='2026-12-20T07:57:01Z')],first,now))
        revised=dict(game,prices=[1.15,4.7,16],checkedAt='2026-12-20T07:58:01Z')
        second=capture([revised],first,now+timedelta(minutes=10))
        history=list(json.loads(gzip.decompress(second)).values())[0]['quotes']
        self.assertEqual(len(history),2)
        self.assertNotIn('at',history[0])
        self.assertNotEqual(history[0]['savedAt'],history[0]['checkedAt'])
        for invalid in [dict(status='completed'),dict(checkedAt='2027-01-01T00:00:00Z'),
                        dict(start=now.isoformat()),dict(prices=[0,1.8]),dict(phase='live')]:
            self.assertIsNone(capture([dict(game,**invalid)],None,now))
    def test_chess(self):
        out={}
        meet['add_chess'](out,dict(stats=dict(Elo=['2501','?']),ak='lichess:fide:1234567',bId='other-1'))
        self.assertEqual(out,{'elo':[2501,None],'aId':'fide-1234567'})
    def test_meet(self):
        edition=dict(id='e',division='d',country='USA',league='L',season='2026',parts=['p1'],gender='Women')
        rows=[dict(game,status='cancelled'),dict(game,status='completed',winner='draw',court='neutral'),game]
        output={}
        meet['build'](HERE,'FB',[edition],{'e':rows},lambda _,data:output.update(data),now)
        self.assertEqual(output['teams'],['Alpha','Beta'])
        self.assertEqual(output['events'][game['date']],[[0,1,0,1,3,2],[0,1,0,2,-1,0]])

if __name__=='__main__':unittest.main()
