"""Offline regression for approved football standings recovery."""
import copy
import datetime as dt
import pathlib
import runpy
import unittest

ROOT=pathlib.Path(__file__).resolve().parents[1]
P=runpy.run_path(str(ROOT/'scripts/football-published-standings.py'))['project']

class Standings(unittest.TestCase):
    def setUp(self):
        self.day='2026-12-08'
        self.now=dt.datetime.fromisoformat('2026-12-08T12:00:00+00:00')
        self.checked='2026-12-08T11:00:00+00:00'
        self.row=dict(id='betapilive-football-1',provider='Betapilive',country='Italy',
                      competition='Italy. Serie B',a='Carrarese',b='Pisa',
                      aId='11',bId='22',start='2026-12-08T14:00:00+00:00',time='21:00',date=self.day)
        self.a=dict(rank=8,played=15,wins=7,draws=1,losses=7,points=22)
        self.b=dict(rank=6,played=15,wins=6,draws=5,losses=4,points=23)
        self.source=dict(time='21:00',competition='Italian Serie B',a='Carrarese',b='Pisa',
                         checkedAt=self.checked,standings=dict(season='2026/27',checkedAt=self.checked,a=self.a,b=self.b))
        self.board=dict(provider='SportAPI.ai',enabled=True,checkedAt=self.checked,
                        days={self.day:dict(window='complete',sourceCheckedAt={self.day:self.checked},matches=[self.source])})

    def run_projection(self,row=None):
        return P([self.row if row is None else row],self.day,self.board,{},self.now)

    def test_new_scope_and_points_only_gap(self):
        self.row['standings']=[{k:v for k,v in s.items() if k!='points'} for s in (self.a,self.b)]
        before=copy.deepcopy(self.row)
        result=self.run_projection()[self.row['id']]['standings']
        self.assertEqual([s['points'] for s in result],[22,23])
        self.assertEqual(before,self.row)
        self.row['standings']=[self.a,self.b]
        self.assertEqual(self.run_projection(),{})

    def test_conflicting_points_and_scope(self):
        self.row['standings']=[{'points':99},None]
        self.assertEqual(self.run_projection(),{})
        self.row.pop('standings')
        for patch in ({'country':'Brazil'},{'competition':'Serie B','country':''},{'gender':'women'},{'a':'Wrong team'},{'kickoffConfirmed':False}):
            self.assertEqual(self.run_projection({**self.row,**patch}),{})

    def test_duplicate_rank_and_partial_board(self):
        self.source['standings']['b']={**self.b,'rank':8}
        self.assertEqual(self.run_projection(),{})
        self.source['standings']['b']=self.b
        self.board['days'][self.day]['window']='partial'
        self.assertEqual(self.run_projection(),{})

    def test_la_liga_scope(self):
        self.row.update(country='Spain',competition='Spain. La Liga')
        self.source['competition']='Spanish La Liga'
        self.assertIn(self.row['id'],self.run_projection())

if __name__=='__main__':unittest.main()
