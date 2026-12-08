import copy
import runpy
import unittest
from pathlib import Path

preview = runpy.run_path(str(Path(__file__).with_name("football-recovery-preview.py")))["preview"]

def fixture(provider="ESPN", **changes):
    row = dict(id=provider.lower()+"-football-1", provider=provider,
               a="Alpha", b="Beta", competition="Test League",
               start="2026-12-08T12:00:00+00:00", date="2026-12-08",
               time="19:00", country="England", countryBasis="league",
               gender="men", discipline="teams", round="1",
               source="https://example.org/fixture",
               checkedAt="2026-12-08T08:00:00+00:00")
    row.update(changes)
    return row

class PreviewTests(unittest.TestCase):
    def test_recovery_and_immutability(self):
        rows = [fixture(round=""), fixture("Scores24")]
        before = copy.deepcopy(rows)
        result = preview(rows)
        self.assertEqual(result["recoverableFields"], 1)
        self.assertEqual(result["changes"][0]["field"], "round")
        self.assertEqual(result["changes"][0]["evidence"]["provider"], "Scores24")
        self.assertEqual(result["apiRequests"], 0)
        self.assertEqual(rows, before)

    def test_conflicting_sources(self):
        result = preview([fixture(round=""), fixture("Scores24"), fixture("AiScore", round="2")])
        self.assertEqual(result["recoverableFields"], 0)

    def test_duplicate_donor_excluded(self):
        donor = fixture("Scores24")
        self.assertEqual(preview([fixture(round=""), donor, donor])["recoverableFields"], 0)

    def test_no_independent_evidence(self):
        donor = fixture("Scores24", fieldEvidence={"round":{"provider":"AiScore"}})
        self.assertEqual(preview([fixture(round=""), donor])["recoverableFields"], 0)

    def test_wrong_fixture(self):
        self.assertEqual(preview([fixture(round=""), fixture("Scores24", b="Gamma")])["recoverableFields"], 0)

    def test_empty_input(self):
        self.assertEqual(preview([])["recoverableFields"], 0)

    def test_reversed_teams_and_placeholder_donor(self):
        for donor in (fixture("Scores24",a="Beta",b="Alpha"),fixture("Scores24",round="TBD"),fixture("Scores24",round="ไม่ระบุ")):
            self.assertEqual(preview([fixture(round=""),donor])["recoverableFields"],0)

    def test_reviewed_league_type_preview(self):
        row=fixture("Betapilive",country="Germany",competition="Germany. Bundesliga",gender="",discipline="")
        before=copy.deepcopy(row)
        report=preview([row])
        self.assertEqual({c["field"] for c in report["changes"]},{"gender","discipline"})
        self.assertEqual(row,before)
        row["a"]="Alpha Women"
        self.assertEqual({c["field"] for c in preview([row])["changes"]},{"discipline"})

    def test_production_recovery_rejects_duplicate_source_rows(self):
        recover=runpy.run_path(str(Path(__file__).with_name("football-daily-field-recovery.py")))["recover"]
        target=fixture(round="")
        donor=fixture("Scores24")
        self.assertEqual(recover([target,donor,copy.deepcopy(donor)]),{})
        self.assertEqual(target["round"],"")

if __name__ == "__main__":
    unittest.main()
