"""Synthetic manifest tests; no real official schedule is asserted."""
import copy
import runpy
import unittest
from pathlib import Path
from volleyball_official_fixture_coverage_v662 import compare

base=runpy.run_path(str(Path(__file__).with_name("test-volleyball-native-adapter-v660.py")))
NOW=base["NOW"]

class OfficialFixtureTest(unittest.TestCase):
    def setUp(self):
        fixture=base["NativeAdapterTest"]("test_atomic_apply")
        fixture.setUp()
        self.addCleanup(fixture.doCleanups)
        self.conn=fixture.conn
        self.conn.execute("PRAGMA query_only=ON")
        r=fixture.row
        self.manifest=dict(schema=1,league_key="VB_ITA_M_01",season_id=1,source_id=1,
            competition_external_id="italy-superlega",season_external_id="native-season",
            season_start="2026-09-01T00:00:00Z",season_end="2027-06-01T00:00:00Z",
            official_fixture_total=2,review=dict(complete_full_season=True,reviewer="Synthetic tester",
                review_note="Synthetic complete schedule for unit test only",
                official_schedule_url="https://example.invalid/schedule",observed_at="2026-12-15T15:00:00Z",
                reviewed_at="2026-12-15T16:00:00Z"),
            fixtures=[dict(external_id=r["id"],home_external_id="1",away_external_id="2",
                start_utc=r["start"],status="completed",evidence_url=r["source"]),
                dict(external_id="missing-fixture",home_external_id="2",away_external_id="1",
                start_utc="2026-12-16T12:00:00Z",status="scheduled",evidence_url="https://example.invalid/fixture")])
    def test_coverage_and_status(self):
        before=copy.deepcopy(self.manifest)
        r=compare(self.conn,self.manifest,NOW)
        self.assertEqual(self.manifest,before)
        self.assertEqual(r["officialFixtureTotal"],2)
        self.assertEqual(r["matchedFixtures"],1)
        self.assertEqual(r["fixtureCoveragePct"],50)
        self.assertEqual(r["additionalMatchesTo90"],1)
        self.assertEqual(r["statusCoveragePct"],0)
        self.assertEqual(r["states"],{"matched":1,"unresolved_match_binding":1})
        self.assertFalse(r["targetMet"])
        self.assertEqual(self.conn.execute("SELECT status FROM vb2_matches").fetchone()[0],"scheduled")
    def test_incomplete_and_conflicts(self):
        for patch in ({"official_fixture_total":3},{"review":{**self.manifest["review"],"complete_full_season":False}},
                      {"review":{**self.manifest["review"],"reviewed_at":"2027-01-01T00:00:00Z"}},
                      {"fixtures":[self.manifest["fixtures"][0]]*2}):
            with self.assertRaises(ValueError):compare(self.conn,{**self.manifest,**patch},NOW)
        for patch,state in (({"home_external_id":"2","away_external_id":"1"},"team_orientation_conflict"),
                            ({"start_utc":"2026-12-15T13:00:00Z"},"kickoff_conflict_or_missing"),
                            ({"home_external_id":"unreviewed"},"unresolved_team_binding")):
            m=copy.deepcopy(self.manifest);m["fixtures"][0].update(patch)
            self.assertEqual(compare(self.conn,m,NOW)["rows"][0]["state"],state)
        with self.assertRaises(PermissionError):compare(self.conn,{**self.manifest,"season_external_id":"unreviewed"},NOW)
    def test_cancelled_in_denominator(self):
        m=copy.deepcopy(self.manifest);m["fixtures"][1]["status"]="cancelled"
        r=compare(self.conn,m,NOW)
        self.assertEqual(r["officialFixtureTotal"],2)
        self.assertEqual(r["fixtureCoveragePct"],50)

if __name__=="__main__":unittest.main()
