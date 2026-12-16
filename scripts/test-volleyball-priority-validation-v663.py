import runpy
import unittest
from pathlib import Path
from volleyball_priority_validation_v663 import build

base=runpy.run_path(str(Path(__file__).with_name("test-volleyball-official-fixture-v662.py")))
NOW=base["NOW"]
KEY="VB_ITA_M_01"

class PriorityValidationTest(unittest.TestCase):
    def report(self):
        return {"sourceGeneratedAt":NOW,
            "leagueSourceReview":{"reviewQueue":[{"key":KEY,"providers":["Scores24"]}]},
            "nativeProviderDiscovery":{"reviewQueue":[{"key":KEY,"nativeCandidateIds":["italy-superlega"]}]},
            "cachedSeasonReview":{"rows":[{"key":KEY,"state":"season_label_review","seasons":[{"seasonYears":[2026,2027]}]}]}}
    def test_report_only(self):
        r=build(self.report(),NOW)
        self.assertEqual(r["targetLeagues"],33)
        self.assertTrue(r["reportFresh"])
        self.assertEqual(r["leaguesWithNativeIdLeads"],1)
        self.assertEqual(r["productionValidatedLeagues"],0)
        italy=next(x for x in r["rows"] if x["key"]==KEY)
        self.assertIsNone(italy["officialFixtureCoveragePct"])
        self.assertEqual(italy["nextAction"],"inspect_existing_canonical_database")
        self.assertFalse(italy["productionValidated"])
    def test_stale(self):
        r=build(self.report(),"2026-12-16T18:00:00Z")
        self.assertFalse(r["reportFresh"])
        self.assertEqual(r["nextActionCounts"],{"refresh_retained_report":33})
    def test_verified_fixture_manifest_not_production(self):
        fixture=base["OfficialFixtureTest"]("test_coverage_and_status")
        fixture.setUp()
        self.addCleanup(fixture.doCleanups)
        r=build(self.report(),NOW,conn=fixture.conn,manifests=[fixture.manifest])
        italy=next(x for x in r["rows"] if x["key"]==KEY)
        self.assertEqual(r["leaguesWithOfficialComparison"],1)
        self.assertEqual(italy["officialFixtureCoveragePct"],50)
        self.assertEqual(italy["additionalFixturesTo90"],1)
        self.assertIn("reconcile_official_fixture_gaps",italy["blockers"])
        self.assertFalse(italy["productionValidated"])
        self.assertEqual(r["productionValidatedLeagues"],0)
        with self.assertRaises(ValueError):
            build(self.report(),NOW,conn=fixture.conn,manifests=[fixture.manifest,fixture.manifest])
if __name__=="__main__":unittest.main()
