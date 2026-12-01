import unittest
import runpy
from pathlib import Path

audit=runpy.run_path(str(Path(__file__).with_name("volleyball-column-audit.py")))["audit"]

class AuditTests(unittest.TestCase):
    def row(self,**kw):
        return dict(dict(id="m",aId="a",bId="b",start="2026-11-30T14:00:00Z",status="scheduled",date="2026-11-30",a="A",b="B"),**kw)
    def test_missing_and_not_applicable(self):
        a=audit({"matches":[self.row()]},{})["columns"]
        self.assertEqual(a["rankA"]["missing"],1)
        self.assertEqual(a["score"]["notApplicable"],1)
        self.assertEqual(a["drawsA"]["notApplicable"],1)
    def test_zero_record(self):
        a=audit({"matches":[self.row(standings=[dict(rank=1,wins=0,losses=0,points=0),None])]}, {})["columns"]
        self.assertEqual(a["winsA"]["available"],1)
        self.assertEqual(a["pointsA"]["available"],1)
        self.assertEqual(a["rankB"]["missing"],1)
    def test_mismatched_form(self):
        row=self.row()
        f={"matches":{"m":{"ids":["a","other"],"start":row["start"],"previous":[{"rank":1},None],"records":[[2,0,1],[1,0,2]]}}}
        a=audit({"matches":[row]},f)["columns"]
        self.assertEqual(a["previousRankA"]["missing"],1)
        self.assertEqual(a["winsA"]["missing"],1)
    def test_matching_form(self):
        row=self.row()
        f={"matches":{"m":{"ids":["a","b"],"start":row["start"],"previous":[{"rank":1},None],"records":[[2,0,1],[1,0,2]]}}}
        a=audit({"matches":[row]},f)["columns"]
        self.assertEqual(a["previousRankA"]["available"],1)
        self.assertEqual(a["winsA"]["available"],1)
        self.assertEqual(a["lossesB"]["available"],1)

    def test_string_scores_and_sets(self):
        r=self.row(status="completed",score=["3","0"],periodScores=[["25","25","25"],["10","20","22"]])
        a=audit({"matches":[r]}, {})["columns"]
        self.assertEqual(a["score"]["available"],1)
        self.assertEqual(a["periodScores"]["available"],1)
    def test_missing_set_scores(self):
        r=self.row(status="completed",score=["3","1"],periodScores=[["25"],[]])
        a=audit({"matches":[r]}, {})["columns"]
        self.assertEqual(a["periodScores"]["missing"],1)

    def test_fresh_price_not_same_as_recorded(self):
        from datetime import datetime, timezone
        now=datetime(2026,11,30,12,tzinfo=timezone.utc)
        q=dict(checkedAt="2026-11-30T11:30:00Z",phase="prematch",sameBookmaker=True,sides=[dict(bookmaker="Book",price=1.8),dict(bookmaker="Book",price=2.0)])
        r=self.row(prices=[1.8,2.0],priceInfo=q)
        report=audit({"matches":[r]}, {},now)
        self.assertEqual(report["columns"]["freshPrice"]["available"],1)
        q["checkedAt"]="2026-11-30T10:30:00Z"
        report=audit({"matches":[r]}, {},now)
        self.assertEqual(report["columns"]["priceA"]["available"],1)
        self.assertEqual(report["columns"]["freshPrice"]["missing"],1)
        self.assertIn("MoviOdds",report["sourceRoutes"]["freshPrice"])
    def test_wrong_phase_and_mixed_books(self):
        from datetime import datetime, timezone
        now=datetime(2026,11,30,12,tzinfo=timezone.utc)
        q=dict(checkedAt="2026-11-30T11:30:00Z",phase="prematch",sides=[dict(bookmaker="Book",price=1.8),dict(bookmaker="Book",price=2.0)])
        r=self.row(status="live",start="2026-11-30T11:00:00Z",prices=[1.8,2.0],priceInfo=q)
        self.assertEqual(audit({"matches":[r]}, {},now)["columns"]["freshPrice"]["missing"],1)
        q["phase"]="live"
        self.assertEqual(audit({"matches":[r]}, {},now)["columns"]["freshPrice"]["available"],1)
        q["sides"][1]["bookmaker"]="Other"
        self.assertEqual(audit({"matches":[r]}, {},now)["columns"]["freshPrice"]["missing"],1)
    def test_finished_not_required_fresh(self):
        self.assertEqual(audit({"matches":[self.row(status="completed")]}, {})["columns"]["freshPrice"]["notApplicable"],1)

    def test_truncated_completed_sets(self):
        r=self.row(status="completed",score=["3","1"],periodScores=[["25"],["20"]])
        a=audit({"matches":[r]}, {})["columns"]
        self.assertEqual(a["periodScores"]["missing"],1)

    def test_kickoff_and_disputed_pair(self):
        from datetime import datetime, timezone
        now=datetime(2026,11,30,12,tzinfo=timezone.utc)
        q=dict(checkedAt="2026-11-30T11:30:00Z",phase="prematch",sameBookmaker=True,sides=[dict(bookmaker="Book",price=1.8),dict(bookmaker="Book",price=2.0)])
        r=self.row(start="2026-11-30T11:00:00Z",prices=[1.8,2.0],priceInfo=q)
        self.assertEqual(audit({"matches":[r]}, {},now)["columns"]["freshPrice"]["missing"],1)
        r.update(status="live",start="2026-11-30T11:45:00Z")
        q["phase"]="live"
        self.assertEqual(audit({"matches":[r]}, {},now)["columns"]["freshPrice"]["missing"],1)
        r["start"]="2026-11-30T11:00:00Z"
        self.assertEqual(audit({"matches":[r]}, {},now)["columns"]["freshPrice"]["available"],1)
        r["sourceConflicts"]=["disputed"]
        self.assertEqual(audit({"matches":[r]}, {},now)["columns"]["freshPrice"]["missing"],1)

    def test_disputed_final_and_future_score(self):
        r=self.row(status="completed",score=["3","0"],periodScores=[["25"]*3,["20"]*3],sourceConflicts=["disputed"])
        a=audit({"matches":[r]}, {})["columns"]
        self.assertEqual(a["score"]["missing"],1)
        self.assertEqual(a["periodScores"]["missing"],1)
        r=self.row(score=["0","0"])
        self.assertEqual(audit({"matches":[r]}, {})["columns"]["score"]["notApplicable"],1)

    def test_completed_tie_or_wrong_winner_is_missing(self):
        for score,winner in [([0,0],None),([2,2],None),([3,1],2),([3,1],True)]:
            with self.subTest(score=score,winner=winner):
                r=self.row(status="completed",score=score,winner=winner)
                self.assertEqual(audit({"matches":[r]}, {})["columns"]["score"]["missing"],1)

    def test_sets_conflict_with_final(self):
        r=self.row(status="completed",score=[3,0],periodScores=[[25,20,25],[20,25,20]])
        a=audit({"matches":[r]}, {})["columns"]
        self.assertEqual(a["score"]["available"],1)
        self.assertEqual(a["periodScores"]["missing"],1)

    def test_tied_or_one_point_set_is_missing(self):
        for b in (25,24):
            r=self.row(status="completed",score=[2,0],periodScores=[[25,25],[20,b]])
            self.assertEqual(audit({"matches":[r]}, {})["columns"]["periodScores"]["missing"],1)

    def test_alternative_format_and_live_tie(self):
        r=self.row(status="completed",score=[2,1],winner=1,periodScores=[[25,20,15],[20,25,13]])
        self.assertEqual(audit({"matches":[r]}, {})["columns"]["periodScores"]["available"],1)
        r=self.row(status="live",score=[1,1],periodScores=[[25,20,5],[20,25,5]])
        a=audit({"matches":[r]}, {})["columns"]
        self.assertEqual(a["score"]["available"],1)
        self.assertEqual(a["periodScores"]["available"],1)

    def test_malformed_score_and_sets_do_not_crash(self):
        for score,parts in [(42,True),("30",{}),([3,0],42)]:
            r=self.row(status="completed",score=score,periodScores=parts)
            self.assertEqual(audit({"matches":[r]}, {})["columns"]["periodScores"]["missing"],1)

if __name__=="__main__":
    unittest.main()
