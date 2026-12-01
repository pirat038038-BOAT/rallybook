"""Offline regression for the shared missing-column recovery scheduler."""
import datetime as dt
import runpy
import unittest
from pathlib import Path

M=runpy.run_path(str(Path(__file__).with_name("daily-column-recovery.py")))
class Tests(unittest.TestCase):
    def test_volleyball_draws_not_required(self):
        side={"rank":1,"points":0,"wins":0,"losses":0}
        self.assertEqual(M["missing_table_fields"]({"standings":[side,side]},"volleyball"),0)
        self.assertEqual(M["missing_table_fields"]({"standings":[side,side]},"football"),2)
    def test_flat_fallback(self):
        side={"rank":1,"points":0,"wins":0,"losses":0,"views":{"overall":{"wins":None,"losses":None}}}
        self.assertEqual(M["missing_table_fields"]({"standings":[side,side]},"volleyball"),0)
    def test_missing_counts(self):
        self.assertEqual(M["missing_table_fields"]({},"volleyball"),8)
        self.assertEqual(M["missing_table_fields"]({},"football"),10)
        self.assertEqual(M["missing_table_fields"]({},"basketball"),6)
        self.assertEqual(M["missing_table_fields"]({},"badminton"),0)
    def test_priority_excludes_conflicts(self):
        row={"status":"scheduled","sourceContexts":[{"tableKey":"league"}]}
        day=dt.date(2026,12,1)
        docs={("volleyball",day.isoformat()):(None,{"matches":[row,{**row,"sourceConflicts":["disputed"]},{**row,"status":"completed"}]})}
        self.assertEqual(M["table_priority"](docs,day),{"league":8})
    def test_invalid_values_missing(self):
        side={"rank":0,"points":-1,"wins":True,"losses":float("nan")}
        self.assertEqual(M["missing_table_fields"]({"standings":[side,side]},"volleyball"),8)
if __name__=="__main__":
    unittest.main()
