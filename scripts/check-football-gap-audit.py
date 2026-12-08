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

if __name__ == "__main__":
    unittest.main()
