import copy
import datetime as dt
import pathlib
import runpy
import unittest

M = runpy.run_path(str(pathlib.Path(__file__).with_name('football-v104-rank-preview.py')))

class RankPreview(unittest.TestCase):
    def setUp(self):
        self.day = '2026-12-09'
        self.now = dt.datetime.fromisoformat(self.day+'T22:00:00+07:00')
        self.row = dict(id='betapilive-football-42',provider='Betapilive',
            date=self.day,start=self.day+'T23:00:00+07:00',time='23:00',
            a='Team A',b='Team B',aId='11',bId='22',
            competition='England. Premier League',status='scheduled')
        self.q = dict(binding=M['P']['B']['binding'](self.row),
            standings=[dict(provider='SportAPI.ai',source='https://sportapi.ai/',
                scope='English Premier League',season='2026/27',
                checkedAt=self.day+'T21:00:00+07:00',rank=i,played=10,
                wins=5,draws=2,losses=3,points=17) for i in (1,2)])
    def report(self, rows, q=None):
        return M['preview'](rows, {'providerStandings':{self.row['id']:self.q if q is None else q}},
                            self.day,self.now)
    def test_missing(self):
        before=copy.deepcopy(self.row)
        r=self.report([self.row])
        self.assertEqual([(p['side'],p['rank']) for p in r['proposals']],[('A',1),('B',2)])
        self.assertEqual(r['coverage']['A'],dict(eligible=1,before=0,after=1))
        self.assertEqual(self.row,before)
        self.assertEqual(r['writes'],0)
    def test_preserve(self):
        row=dict(self.row,standings=[{'rank':3},None])
        r=self.report([row])
        self.assertEqual([p['side'] for p in r['proposals']],['B'])
        self.assertEqual(r['coverage']['A']['before'],1)
        row=dict(self.row,standings=[{'rank':2},None])
        self.assertEqual(self.report([row])['proposedCells'],0)
        row=dict(self.row,standings=[{'rank':1,'season':'2025/26'},None])
        self.assertEqual(self.report([row])['proposedCells'],0)
    def test_rejections(self):
        for rows in ([self.row,self.row],[dict(self.row,aId='99')],
                     [dict(self.row,sourceConflicts=True)]):
            self.assertEqual(self.report(rows)['proposedCells'],0)
        q=copy.deepcopy(self.q);q['standings'][0]['scope']='Other League'
        self.assertEqual(self.report([self.row],q)['proposedCells'],0)

if __name__=='__main__':unittest.main()
