import copy
import datetime as dt
import pathlib
import runpy
import unittest
M=runpy.run_path(str(pathlib.Path(__file__).with_name('football-v10102-data-loss-audit.py')))

class LossAudit(unittest.TestCase):
    def setUp(self):
        self.day='2026-12-09';self.next='2026-12-10'
        self.now=dt.datetime.fromisoformat(self.day+'T22:00:00+07:00')
        self.row=dict(id='espn-football-1',provider='ESPN',date=self.day,
            start=self.day+'T20:00:00+07:00',aId='1',bId='2',competition='League',
            gender='men',discipline='teams',country='England',round='10',
            standings=[{'rank':1,'points':-1,'wins':0,'played':4},None],
            status='completed',score=[1,0],winner=1)
    def docs(self,rows,other=()):
        return {self.day:{'matches':rows},self.next:{'matches':list(other)}}
    def compare(self,after,before=None):
        before=self.docs([self.row]) if before is None else before
        original=copy.deepcopy((before,after))
        r=M['compare'](before,after,self.now,self.now+dt.timedelta(minutes=1))
        self.assertEqual((before,after),original)
        return r
    def test_missing_cells_and_gain(self):
        q=copy.deepcopy(self.row)
        q.pop('gender');q['standings'][0].pop('wins');q['standings'][0]['draws']=2
        r=self.compare(self.docs([q]))
        self.assertEqual(r['missingByColumn'],{'gender':1,'winsA':1})
        self.assertEqual(r['newlyAvailableByColumn'],{'drawsA':1})
        self.assertEqual(r['counts']['comparableFixtures'],1)
    def test_no_loss_for_status_transition(self):
        q=dict(self.row,status='postponed',score=None,winner=None)
        r=self.compare(self.docs([q]))
        self.assertEqual(r['missingPreviouslyAvailableCells'],0)
        self.assertEqual(r['counts']['statusChanged'],1)
    def test_cross_date_duplicate_and_unavailable(self):
        q=dict(self.row,date=self.next,start=self.next+'T20:00:00+07:00')
        r=self.compare(self.docs([], [q]))
        self.assertEqual(r['counts']['dateChangedOrUnbound'],1)
        self.assertEqual(r['missingPreviouslyAvailableCells'],0)
        r=self.compare(self.docs([self.row],[q]))
        self.assertEqual(r['counts']['ambiguousDuplicateIds'],1)
        r=self.compare({self.next:{'matches':[]}})
        self.assertEqual(r['counts']['snapshot_unavailable'],1)
        self.assertEqual(r['missingPreviouslyAvailableCells'],0)
    def test_identity_conflicts(self):
        for q in (dict(self.row,aId='3'),dict(self.row,gender='women'),dict(self.row,sourceConflicts=True)):
            r=self.compare(self.docs([q]))
            self.assertEqual(r['counts']['identityChangedOrUnverified'],1)
            self.assertEqual(r['missingPreviouslyAvailableCells'],0)
    def test_goal_fields(self):
        self.row['standings'][0].update(goalsFor=0,goalsAgainst=5,goalDifference=-5)
        q=copy.deepcopy(self.row)
        q['standings'][0].pop('goalsFor')
        q['standings'][0]['goalDifference']=False
        r=self.compare(self.docs([q]))
        self.assertEqual(r['missingByColumn'],{'goalDifferenceA':1,'goalsForA':1})
        self.assertEqual(len(M['COLS']),24)
    def test_same_snapshot(self):
        r=self.compare(self.docs([self.row]))
        self.assertEqual(r['missingPreviouslyAvailableCells'],0)
        self.assertEqual(r['newlyAvailableCells'],0)
if __name__=='__main__':unittest.main()
