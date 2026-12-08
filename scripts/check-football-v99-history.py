"""Offline regression for bounded archive windows."""
import pathlib,runpy,unittest
from datetime import date,timedelta
A=runpy.run_path(str(pathlib.Path(__file__).with_name('football-history-windows.py')))['Archive']
def fixture(i,**patch):
    d=(date(2026,11,1)+timedelta(days=i)).isoformat()
    return dict(id=str(i),date=d,start=d+'T12:00:00+07:00',aKey='A',bKey='B',status='completed',winner=1,score=[1,0],**patch)
class Windows(unittest.TestCase):
    def test_caps_and_cutoff(self):
        rows=[fixture(i) for i in range(30)]
        h=A(rows).project(['A','B'],'2026-11-29')
        for n in (5,10,15,20,25):
            self.assertEqual(h['teams'][0]['overall'][str(n)],dict(played=n,wins=n,draws=0,losses=0,complete=True))
            self.assertEqual(h['teams'][1]['away'][str(n)]['losses'],n)
        self.assertEqual(h['teams'][0]['away']['5']['played'],0)
        self.assertEqual(A(rows).project(['A','B'],'2026-11-03')['h2h']['5']['played'],2)
    def test_partial_and_reversed(self):
        rows=[fixture(0),{**fixture(1),'aKey':'B','bKey':'A','winner':'draw','score':[0,0]}]
        h=A(rows).project(['B','A'],'2026-11-04')
        self.assertEqual(h['h2h']['5'],dict(played=2,wins=0,draws=1,losses=1,complete=False))
        self.assertEqual(h['teams'][0]['home']['5']['draws'],1)
    def test_bad_records(self):
        rows=[fixture(0),fixture(0),{**fixture(1),'winner':True},{**fixture(2),'sourceConflicts':True},{**fixture(3),'status':'live'},{**fixture(4),'start':'invalid'},{**fixture(5),'score':[None,0]},fixture(6)]
        h=A(rows).project(['A','B'],'2026-11-09')
        self.assertEqual(h['h2h']['25']['played'],1)
        self.assertIsNone(A(rows).project(['A','A'],'2026-11-09'))
        self.assertIsNone(A(rows).project(['A','unknown'],'2026-11-09'))
if __name__=='__main__':unittest.main()
