"""Offline football 1X2 market identity regression."""
import datetime as dt,pathlib,runpy,unittest
M=runpy.run_path(str(pathlib.Path(__file__).with_name('free-odds-supplement.py')))
class ResultIdentity(unittest.TestCase):
    def setUp(self):
        self.now=dt.datetime.fromisoformat('2026-12-08T12:00:00+00:00')
        self.row={'id':'m1','a':'Team B','b':'Team A','start':'2026-12-08T15:00:00Z'}
        self.match={'id':'s1','home':'Team A','away':'Team B','in_play':False}
        self.base={'fixture_id':'s1','group_id':'40','group_name':'Full Time Result','phase':'prematch','ts':'2026-12-08T11:59:00Z','odds_dec':1.9,'suspended':False}
    def quote(self,**patch):
        return M['market_row']({**self.base,**patch},self.match,self.row,'football',self.now)
    def test_consistent_orientation(self):
        self.assertEqual(self.quote(side='H',label='Team A',n2='1')['selection'],'B')
        self.assertEqual(self.quote(side='A',label='Team B',n2='2')['selection'],'A')
        self.assertEqual(self.quote(label='Draw',n2='X')['selection'],'X')
        self.assertEqual(self.quote(n2='1')['selection'],'B')
    def test_conflict(self):
        for patch in ({'side':'H','label':'Team B'},{'side':'H','n2':'2'},{'label':'Draw','n2':'1'},{'label':'Team A','line':'0.5'},{'label':'Team A','handicap':0},{'label':'Team A','group_name':'Handicap 2-way'},{'label':'Unknown'}):
            self.assertIsNone(self.quote(**patch),patch)
if __name__=='__main__':unittest.main()
