import datetime as dt
import pathlib,runpy,unittest
A=runpy.run_path(str(pathlib.Path(__file__).with_name("football-v913-column-audit.py")))["measure"]
class Columns(unittest.TestCase):
    def setUp(self):
        self.day="2026-12-08"
        self.now=dt.datetime.fromisoformat("2026-12-08T22:00:00+07:00")
        self.row=dict(id="espn-football-42",provider="ESPN",date=self.day,time="19:00",start=self.day+"T19:00:00+07:00",aId="11",bId="12",a="A",b="B",status="completed",score=[2,1],winner=1)
        self.h=dict(id=self.row["id"],teamIds=["11","12"],start=self.row["start"],final=[2,1],basis="ESPN explicit period IDs, regulation final",periods=[1,2],scores=[[1,1],[0,1]],source="https://www.espn.com/",checkedAt=self.day+"T21:00:00+07:00")
        windows={str(n):dict(played=min(5,n),wins=3,draws=1,losses=1,complete=n==5) for n in (5,10,15,20,25)}
        team=dict(overall=windows,home=windows,away=windows)
        self.form=dict(ids=["11","12"],start=self.row["start"],footballHalves=self.h,footballHistoryWindows=dict(basis="canonical_completed_archive_before_fixture_date",cutoffDate=self.day,teams=[team,team],h2h=windows))
    def audit(self,rows=None):
        return A([self.row] if rows is None else rows,{self.row["id"]:self.form},self.day,self.now)
    def test_exact_half_and_windows(self):
        c=self.audit()["columns"]
        self.assertEqual(c["verifiedFirstHalf"]["available"],1)
        self.assertEqual(c["historyAOverall5"]["available"],1)
        self.assertEqual(c["historyAOverall10"]["available"],0)
        self.assertEqual(c["h2h5"]["available"],1)
    def test_reject_wrong_identity(self):
        self.h["id"]="espn-football-99"
        self.assertEqual(self.audit()["columns"]["verifiedFirstHalf"]["available"],0)
        self.form["ids"]=["12","11"]
        self.assertEqual(self.audit()["columns"]["historyAOverall5"]["available"],0)
    def test_exclusion(self):
        r=self.audit([self.row,self.row])
        self.assertEqual(r["evaluatedRows"],0)
        self.assertEqual(r["excluded"]["invalid_or_duplicate"],2)
        self.assertEqual(self.audit([{**self.row,"supplemental":True}])["evaluatedRows"],0)
if __name__=="__main__":unittest.main()
