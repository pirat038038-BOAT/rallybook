"""Offline football history ambiguity regression."""
import datetime as dt,pathlib,runpy,unittest
ROOT=pathlib.Path(__file__).resolve().parents[1]
M=runpy.run_path(str(ROOT/'scripts/football-history-windows.py'))
class HistoryIntegrity(unittest.TestCase):
    def setUp(self):
        self.r=dict(id='espn-football-1',aKey='ESPN|football|men||11',bKey='ESPN|football|men||22',date='2026-12-07',start='2026-12-07T12:00:00Z',status='completed',score=['2','1'],winner=1)
        self.pair=[self.r['aKey'],self.r['bKey']]
    def archive(self,*rows):return M['Archive'](list(rows))
    def played(self,archive):return archive.project(self.pair,'2026-12-08')['teams'][0]['overall']['5']['played']
    def test_single_and_distinct(self):
        self.assertEqual(self.played(self.archive(self.r)),1)
        later={**self.r,'id':'espn-football-2','date':'2026-12-06','start':'2026-12-06T12:00:00Z'}
        self.assertEqual(self.played(self.archive(self.r,later)),2)
    def test_same_kickoff(self):
        for patch in ({'id':'scores24-football-1'},{'id':'scores24-football-1','status':'unconfirmed'},{'id':'scores24-football-1','aKey':self.pair[1],'bKey':self.pair[0],'score':['1','2'],'winner':2}):
            a=self.archive(self.r,{**self.r,**patch})
            self.assertEqual(self.played(a),0,patch)
    def test_alias_collision(self):
        a={**self.r,'aliasIds':['same-source-id']}
        b={**a,'id':'espn-football-2','date':'2026-12-06','start':'2026-12-06T12:00:00Z'}
        self.assertEqual(self.played(self.archive(a,b)),0)
        self.assertEqual(self.played(self.archive({**a,'aliasIds':[a['id'],'same-source-id']})),1)
    def test_pending_kickoff(self):
        self.assertEqual(self.played(self.archive({**self.r,'kickoffConfirmed':False})),0)
if __name__=='__main__':unittest.main()
