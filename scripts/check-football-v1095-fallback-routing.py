import collections
import copy
import datetime as dt
import pathlib
import runpy
import unittest

ROOT=pathlib.Path(__file__).resolve().parents[1]
M=runpy.run_path(str(ROOT/'scripts/football-v1095-fallback-routing.py'))
F=runpy.run_path(str(ROOT/'scripts/football-data-free-recovery.py'))

class Routing(unittest.TestCase):
    def setUp(self):
        self.day='2026-12-09'
        self.now=dt.datetime.fromisoformat(self.day+'T14:00:00+07:00')
        self.stamp=self.day+'T13:30:00+07:00'
        self.row=dict(id='espn-football-42',provider='ESPN',date=self.day,
            start=self.day+'T18:00:00+07:00',time='18:00',a='Team A',b='Team B',aId='11',bId='22',
            competition='English Premier League',country='England',gender='men',status='scheduled',
            sourceContexts=[dict(provider='ESPN',feed='soccer/eng.1',seasonYear=2026,
                                 tableKey='ESPN|soccer/eng.1|2026',teamIds=['11','22'])])
        table=lambda rank:dict(rank=rank,played=10,wins=4,draws=2,losses=4,points=14)
        self.board=dict(provider='SportAPI.ai',enabled=True,checkedAt=self.stamp,
            days={self.day:dict(window='complete',sourceCheckedAt={self.day:self.stamp},
            matches=[dict(competition='Premier League',a='Team A',b='Team B',time='18:00',checkedAt=self.stamp,
            standings=dict(checkedAt=self.stamp,season='2026/27',a=table(1),b=table(2)))])})
        self.key=('soccer/eng.1',2026)
    def route(self,rows=None,board=None):
        docs=[dict(sport='football',date=self.day,matches=[self.row] if rows is None else rows)]
        scores,_=F['inspect_targets'](docs)
        before=copy.deepcopy(docs)
        result=M['route'](docs,self.board if board is None else board,self.now,scores,F['target'],F['missing'])
        self.assertEqual(docs,before)
        return result
    def test_fresh_pair(self):
        scores,report=self.route()
        self.assertEqual(scores,{})
        self.assertEqual(report['removedMissingFields'],10)
        self.assertEqual(report['affectedFixtures'],1)
    def test_other_fixture_remains(self):
        other=dict(self.row,id='espn-football-43',a='Team C',b='Team D',aId='33',bId='44')
        scores,report=self.route([self.row,other])
        self.assertEqual(scores[self.key],10)
        self.assertEqual(report['removedMissingFields'],10)
    def test_unavailable(self):
        for board in ({},dict(self.board,enabled=False),dict(self.board,checkedAt=self.day+'T10:00:00+07:00')):
            scores,report=self.route(board=board)
            self.assertEqual(scores[self.key],10)
            self.assertEqual(report['removedMissingFields'],0)
    def test_conflict_and_duplicate(self):
        for rows in ([self.row,self.row],[dict(self.row,standings=[{'rank':99},None])],
                     [dict(self.row,status='live')],[dict(self.row,aId='unknown')]):
            scores,report=self.route(rows)
            self.assertGreater(scores[self.key],0)
            self.assertEqual(report['removedMissingFields'],0)
    def test_stale_receipts_or_table(self):
        for field in ('sourceCheckedAt','standings'):
            board=copy.deepcopy(self.board)
            batch=board['days'][self.day]
            if field=='sourceCheckedAt':batch[field][self.day]=self.day+'T10:00:00+07:00'
            else:batch['matches'][0][field]['checkedAt']=self.day+'T10:00:00+07:00'
            self.assertEqual(self.route(board=board)[0][self.key],10)

if __name__=='__main__':unittest.main()
