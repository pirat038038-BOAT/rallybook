"""Regression tests for basketball analytics and dashboard exports."""
import csv
import tempfile
import unittest
from pathlib import Path
from basketball_period_analytics import periods, summarize
from basketball_dashboard_export import build, export_csv

def fixture(**overrides):
    row = dict(id="m1", status="final", home_id="A", away_id="B",
               start="2026-11-30T20:00:00+07:00", league_id="L1",
               season="2026", quarters=[[20,20],[25,20],[20,25],[20,20]],
               overtimes=[[8,8],[10,8]], final=[103,101])
    row.update(overrides)
    return row

class BasketballTests(unittest.TestCase):
    def test_multiple_overtimes(self):
        self.assertEqual(periods(fixture())["OT"], (18,16))
        self.assertIsNone(periods(fixture(overtimes=[[9,8],[9,8]])))
    def test_two_halves(self):
        row=fixture(format="halves", halves=[[35,30],[40,42]], overtimes=[], final=[75,72])
        self.assertNotIn("Q1", periods(row))
        self.assertEqual(periods(row)["H2"],(40,42))
    def test_missing_period(self):
        result=summarize([fixture(quarters=None)],"A")
        self.assertEqual(result["coverage_pct"],0)
        self.assertIsNone(result["periods"]["Q1"]["points_for"])
    def test_sort_and_filter(self):
        older=fixture(id="m0",start="2026-11-29T00:00:00Z")
        data=build([older,fixture(),fixture(id="bad",start="invalid"),fixture(id="other",league_id="L2")],"A",league="L1",limit=1)
        self.assertEqual(data["series"][0]["id"],"m1")
        self.assertEqual(data["quality"]["invalid_start"],1)
    def test_away_h2h_and_duplicate(self):
        row=fixture()
        data=build([row,row],"B","A",venue="away",limit=None)
        self.assertEqual(data["quality"]["duplicate_team_finals"],1)
        self.assertEqual(data["summary"]["periods"]["FT"]["margin"],-2)
        self.assertEqual(data["series"][0]["final_reported"],[101,103])
        self.assertEqual(data["h2h"]["selected"],1)
    def test_csv_missing_and_timezone(self):
        data=build([fixture(quarters=None)],"A")
        with tempfile.TemporaryDirectory() as tmp:
            out=Path(tmp)/"report.csv"
            export_csv(data,out)
            with out.open(encoding="utf-8-sig",newline="") as f:
                rows=list(csv.DictReader(f))
            self.assertEqual(len(rows),8)
            self.assertEqual(rows[0]["Time UTC"],"13:00:00")
            self.assertEqual(rows[0]["Points For"],"")
    def test_final_without_breakdown(self):
        data=build([fixture(quarters=None)],"A","B")
        self.assertEqual(data["summary"]["valid"],0)
        self.assertEqual(data["summary"]["final_sample"],1)
        self.assertEqual(data["summary"]["periods"]["FT"]["points_for"],103)
        self.assertEqual(data["series"][0]["periods"]["FT"],{"for":103,"against":101})
        self.assertFalse(data["series"][0]["breakdown_verified"])
        self.assertEqual(data["h2h"]["periods"]["Q1"]["sample"],0)
    def test_conflicting_duplicate(self):
        data=build([fixture(),fixture(final=[104,101])],"A","B")
        self.assertEqual(data["quality"]["conflicting_final_ids"],1)
        self.assertEqual(data["summary"]["selected"],0)
        self.assertEqual(data["h2h"]["selected"],0)
        self.assertEqual(data["series"],[])
    def test_invalid_filter(self):
        with self.assertRaises(ValueError):
            build([],"A",venue="invalid")
        with self.assertRaises(ValueError):
            build([],"A",limit=0)

if __name__=="__main__":
    unittest.main()
