import copy
import datetime as dt
import pathlib
import runpy
import unittest

M = runpy.run_path(str(pathlib.Path(__file__).with_name('football-v105-stat-preview.py')))

class StatsPreview(unittest.TestCase):
    def setUp(self):
        self.day='2026-12-09'
        self.now=dt.datetime.fromisoformat(self.day+'T22:00:00+07:00')
        self.row=dict(id='betapilive-football-42',provider='Betapilive',
            date=self.day,start=self.day+'T23:00:00+07:00',time='23:00',
            a='Team A',b='Team B',aId='11',bId='22',
            competition='England. Premier League',status='scheduled')
        self.q=dict(binding=M['P']['B']['binding'](self.row),
            standings=[dict(provider='SportAPI.ai',source='https://sportapi.ai/',
                scope='English Premier League',season='2026/27',
                checkedAt=self.day+'T21:00:00+07:00',rank=i,played=10,
                wins=5,draws=2,losses=3,points=17) for i in (1,2)])
    def report(self,rows,q=None):
        return M['preview'](rows,{'providerStandings':{self.row['id']:self.q if q is None else q}},self.day,self.now)
    def test_missing(self):
        before=copy.deepcopy(self.row)
        r=self.report([self.row])
        self.assertEqual(r['proposedCells'],10)
        self.assertEqual(r['coverage']['pointsA'],dict(eligible=1,before=0,after=1))
        self.assertEqual(self.row,before)
        self.assertEqual(r['writes'],0)
    def test_existing(self):
        r=self.report([dict(self.row,standings=[{'points':17},None])])
        self.assertEqual(r['proposedCells'],9)
        r=self.report([dict(self.row,standings=[{'points':18},None])])
        self.assertEqual(r['proposedCells'],0)
        r=self.report([dict(self.row,standings=[{'views':{'overall':{'wins':5}}},None])])
        self.assertEqual(r['proposedCells'],9)
    def test_reject(self):
        for rows in ([self.row,self.row],[dict(self.row,aId='99')],
                     [dict(self.row,sourceConflicts=True)],
                     [dict(self.row,standings=[{'season':'2025/26'},None])]):
            self.assertEqual(self.report(rows)['proposedCells'],0)
        q=copy.deepcopy(self.q);q['standings'][0]['played']=11
        self.assertEqual(self.report([self.row],q)['proposedCells'],0)
if __name__=='__main__':unittest.main()
