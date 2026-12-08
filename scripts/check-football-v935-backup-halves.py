"""Offline explicit Football-Data.org halves regression."""
import datetime as dt,pathlib,runpy,unittest,copy
ROOT=pathlib.Path(__file__).resolve().parents[1]
M=runpy.run_path(str(ROOT/'scripts/football-data-free-recovery.py'))
class Halves(unittest.TestCase):
    def setUp(self):
        self.today=dt.date(2026,12,8);self.stamp='2026-12-08T15:00:00Z'
        self.match={'id':42,'competition':{'code':'PL','name':'Premier League'},'utcDate':'2026-12-08T12:00:00Z','homeTeam':{'id':1,'name':'Team A'},'awayTeam':{'id':2,'name':'Team B'},'status':'FINISHED','score':{'duration':'REGULAR','fullTime':{'home':3,'away':1},'halfTime':{'home':1,'away':1}}}
    def rows(self,m=None,stamp=None):
        return M['normalize_matches']({'matches':[m or self.match]},self.today,stamp or self.stamp)
    def test_regulation(self):
        r=self.rows()[0]
        self.assertEqual(r['regulationHalves']['firstHalf'],[1,1])
        self.assertEqual(r['regulationHalves']['secondHalf'],[2,0])
        self.assertEqual(r['regulationHalves']['final'],[3,1])
        self.assertEqual(r['regulationHalves']['checkedAt'],self.stamp)
    def test_no_guess(self):
        for patch in ({'duration':'EXTRA_TIME'},{'duration':'PENALTY_SHOOTOUT'},{'duration':None},{'halfTime':None},{'halfTime':{'home':4,'away':0}},{'halfTime':{'home':True,'away':0}},{'halfTime':{'home':1,'away':None}}):
            m=copy.deepcopy(self.match);m['score'].update(patch)
            self.assertIsNone(self.rows(m)[0]['regulationHalves'],patch)
        for status in ('IN_PLAY','AWARDED','TIMED'):
            self.assertIsNone(self.rows({**self.match,'status':status})[0]['regulationHalves'])
        self.assertIsNone(self.rows(stamp='2026-12-08T11:00:00Z')[0]['regulationHalves'])
if __name__=='__main__':unittest.main()
