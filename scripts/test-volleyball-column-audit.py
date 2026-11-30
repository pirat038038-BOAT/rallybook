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

if __name__=="__main__":
    unittest.main()
