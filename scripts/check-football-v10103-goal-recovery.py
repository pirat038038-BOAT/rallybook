import copy
import datetime as dt
import pathlib
import runpy
import unittest
M=runpy.run_path(str(pathlib.Path(__file__).with_name('football-v10103-goal-recovery.py')))
class Goals(unittest.TestCase):
    def setUp(self):
        self.day='2026-12-09';self.now=dt.datetime.fromisoformat(self.day+'T14:00:00+07:00')
        self.stamp=self.day+'T13:30:00+07:00'
        self.row=dict(id='espn-football-42',provider='ESPN',date=self.day,start=self.day+'T18:00:00+07:00',
            time='18:00',a='Team A',b='Team B',aId='11',bId='22',competition='English Premier League',
            country='England',gender='men',status='scheduled')
        table=lambda rank:dict(rank=rank,played=10,wins=4,draws=2,losses=4,points=14,goalsFor=0,goalsAgainst=12,goalDifference=-12)
        self.board=dict(provider='SportAPI.ai',enabled=True,checkedAt=self.stamp,
            days={self.day:dict(window='complete',sourceCheckedAt={self.day:self.stamp},
            matches=[dict(competition='Premier League',a='Team A',b='Team B',time='18:00',checkedAt=self.stamp,
            standings=dict(checkedAt=self.stamp,season='2026/27',a=table(1),b=table(2)))])})
    def build(self,rows=None):
        return M['build']([self.row] if rows is None else rows,self.board,self.day,self.now)
    def test_complete_standings(self):
        self.row['standings']=[dict(rank=i,points=14,wins=4,draws=2,losses=4,played=10) for i in (1,2)]
        self.row['standings'][0]['views']={'home':{'goalsFor':3},'overall':{'goalsFor':0}}
        before=copy.deepcopy(self.row)
        g=self.build()[self.row['id']]
        self.assertEqual(g['changes'],[{'goalsAgainst':12},{'goalsFor':0,'goalsAgainst':12}])
        self.assertEqual(self.row,before)
    def test_reject(self):
        for rows in ([self.row,self.row],[dict(self.row,gender='women')],
                     [dict(self.row,standings=[{'goalsFor':1},None])],
                     [dict(self.row,standings=[{'season':'2025/26'},None])]):
            self.assertEqual(self.build(rows),{})
        self.board['days'][self.day]['matches'][0]['standings']['a']['goalDifference']=1
        self.assertEqual(self.build(),{})
    def test_disabled(self):
        self.board['enabled']=False
        self.assertEqual(self.build(),{})
if __name__=='__main__':unittest.main()
