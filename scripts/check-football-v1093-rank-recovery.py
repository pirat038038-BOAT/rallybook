import copy
import datetime as dt
import pathlib
import runpy
import unittest
M=runpy.run_path(str(pathlib.Path(__file__).with_name('football-v1093-rank-recovery.py')))

class RankRecovery(unittest.TestCase):
    def setUp(self):
        self.day='2026-12-09'
        self.now=dt.datetime.fromisoformat(self.day+'T22:00:00+07:00')
        self.row=dict(id='betapilive-football-42',provider='Betapilive',date=self.day,
            start=self.day+'T23:00:00+07:00',a='Team A',b='Team B',aId='11',bId='22',
            competition='England. Premier League',gender='men')
        self.q=dict(binding=M['P']['B']['binding'](self.row),
            standings=[dict(provider='SportAPI.ai',source='https://sportapi.ai/',
                scope='English Premier League',season='2026/27',checkedAt=self.day+'T21:00:00+07:00',
                rank=i,played=10,wins=5,draws=2,losses=3,points=17) for i in (1,2)])
    def build(self,rows,q=None):
        return M['build'](rows,{self.row['id']:self.q if q is None else q},self.day,self.now)
    def test_fill(self):
        row=dict(self.row,standings=[{'points':17}, {'rank':2,'points':17}])
        before=copy.deepcopy(row)
        result=self.build([row])[row['id']]
        self.assertEqual(result['ranks'],[1,None])
        self.assertEqual(result['before'],row['standings'])
        self.assertEqual(row,before)
    def test_all_missing(self):
        self.assertEqual(self.build([self.row])[self.row['id']]['ranks'],[1,2])
    def test_reject(self):
        for rows in ([self.row,self.row],
                     [dict(self.row,aId='unknown')],
                     [dict(self.row,gender='women')],
                     [dict(self.row,sourceConflicts=True)],
                     [dict(self.row,standings=[{'rank':3},None])],
                     [dict(self.row,standings=[{'points':18},None])],
                     [dict(self.row,standings=[{'season':'2025/26'},None])],
                     [dict(self.row,standings=[{'rank':1},{'rank':2}])]):
            self.assertEqual(self.build(rows),{})
        q=copy.deepcopy(self.q);q['standings'][1]['checkedAt']=self.day+'T23:30:00+07:00'
        self.assertEqual(self.build([self.row],q),{})

if __name__=='__main__':unittest.main()
