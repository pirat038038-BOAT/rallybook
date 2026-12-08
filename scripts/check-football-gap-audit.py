import copy
import runpy
import unittest
from pathlib import Path

audit = runpy.run_path(str(Path(__file__).with_name("football-gap-audit.py")))["audit"]

def fixture(ident="espn-football-1", **changes):
    row = dict(id=ident, provider="ESPN", a="Alpha", b="Beta",
               competition="Test League", start="2026-12-08T12:00:00+00:00",
               date="2026-12-08", time="19:00", country="England",
               countryBasis="league", gender="men", discipline="teams", round="1")
    row.update(changes)
    return row

class AuditTests(unittest.TestCase):
    def test_counts_and_gaps(self):
        rows = [fixture(), fixture("scores-football-2", provider="Scores24", round=""),
                fixture(), fixture("espn-football-3", a="TBD"),
                fixture("espn-football-4", start="invalid"), {"id":"tennis-1"}, None]
        before = copy.deepcopy(rows)
        report = audit(rows)
        self.assertEqual(report["eligibleRows"], 2)
        self.assertEqual(report["duplicateRows"], 1)
        self.assertEqual(report["pendingRows"], 1)
        self.assertEqual(report["invalidRows"], 2)
        self.assertEqual(report["excludedRows"], 1)
        self.assertEqual(report["gaps"][0]["fields"], ["round"])
        self.assertEqual(rows, before)
    def test_empty_and_invalid_container(self):
        self.assertEqual(audit([])["eligibleRows"], 0)
        with self.assertRaises(ValueError):
            audit({})
    def test_wrong_timezone_display(self):
        report = audit([fixture(time="12:00", countryBasis="unknown")])
        self.assertEqual(report["gaps"][0]["fields"], ["time", "country"])

    def test_verified_type(self):
        fill=runpy.run_path(str(Path(__file__).with_name("football-daily-field-recovery.py")))["recover_verified_competition_type"]
        row=fixture("beta-football-1",provider="Betapilive",country="Germany",competition="Germany. Bundesliga",gender="",discipline="",source="https://example.org/fixture",checkedAt="2026-12-08T08:00:00+00:00")
        self.assertEqual(fill(row),2)
        self.assertEqual((row["gender"],row["discipline"]),("men","teams"))
        for change in ({"competition":"Unknown League"},{"a":"Alpha Women"},{"countryBasis":"venue"}):
            candidate=fixture("beta-football-2",provider="Betapilive",country="Germany",competition="Germany. Bundesliga",gender="",discipline="",source="https://example.org/fixture",checkedAt="2026-12-08T08:00:00+00:00")
            candidate.update(change)
            self.assertEqual(fill(candidate),1)
            self.assertEqual(candidate["gender"],"")
        self.assertEqual(fill(fixture(gender="",discipline="")),0)

if __name__ == "__main__":
    unittest.main()
