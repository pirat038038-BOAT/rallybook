import gzip
import json
import tempfile
import unittest
from pathlib import Path
from basketball_observed_catalog import summarize

class ObservedCatalogTests(unittest.TestCase):
    def test_scope_conflicts_and_missing_days(self):
        a=dict(id="1",a="A",b="B",competition="League",country="TH",gender="women",start="2026-11-29T18:00:00Z",status="unconfirmed")
        b=dict(a,id="2",gender="men")
        c=dict(a,id="3")
        with tempfile.TemporaryDirectory() as tmp:
            folder=Path(tmp)
            with gzip.open(folder/"2026-11-30.json.gz","wt",encoding="utf-8") as f:
                json.dump({"matches":[a,a,b,c,dict(c,b="C"),dict(a,id="4",start="2026-11-29T12:00:00Z")]},f)
            data=summarize(folder,"2026-11-30","2026-12-01")
            self.assertEqual(data["files"],["2026-11-30"])
            self.assertEqual(data["invalid_rows"],1)
            self.assertEqual(data["conflicting_ids"],1)
            self.assertEqual(len(data["competitions"]),2)
            self.assertEqual(sum(r["matches"] for r in data["competitions"]),2)
            self.assertFalse(data["official"])
            self.assertEqual(data["competitions"][0]["teams"],["A","B"])
    def test_real_archive_if_present(self):
        folder=Path("dist/sports-daily/basketball")
        if not (folder/"2026-11-30.json.gz").exists():
            self.skipTest("archive not present")
        data=summarize(folder,"2026-11-30","2026-11-30")
        self.assertGreater(sum(r["matches"] for r in data["competitions"]),0)
        print("Observed competition groups:",len(data["competitions"]))
    def test_invalid_range(self):
        with self.assertRaises(ValueError):
            summarize(".","2026-12-01","2026-11-30")

if __name__=="__main__":
    unittest.main()
