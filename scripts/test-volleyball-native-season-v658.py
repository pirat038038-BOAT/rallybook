import copy
import runpy
import unittest
from pathlib import Path
from volleyball_native_season_review_v658 import build,season_evidence

fixture_module=runpy.run_path(str(Path(__file__).with_name("test-volleyball-provider-discovery-v656.py")))
NOW=fixture_module["NOW"]
fixture=fixture_module["fixture"]
boards=fixture_module["boards"]

def row(mid="123",season="2026/27"):
    r=fixture(mid)
    r["standings"]=[dict(provider="Scores24",source="https://scores24.live/en/volleyball/l-italy-superlega/standings",
        season=season,gender="men",scope="Regular Season",checkedAt="2026-12-15T07:30:00+00:00",
        basis="latest_verified_table",teamId=tid,volleyballStanding=True) for tid in ("1","2")]
    return r

class NativeSeasonTest(unittest.TestCase):
    def test_explicit_season_only(self):
        data=boards([row(),row("124","2026/2027")])
        before=copy.deepcopy(data)
        report=build(data,NOW)
        self.assertEqual(data,before)
        self.assertEqual(report["leaguesWithSeasonLabelLeads"],1)
        s=report["rows"][0]["seasons"][0]
        self.assertEqual(s["seasonYears"],[2026,2027])
        self.assertEqual(s["distinctFixtureIds"],2)
        self.assertIsNone(s["providerSeasonId"])
        self.assertEqual(s["seasonLabels"],["2026/2027","2026/27"])
    def test_reject_disagreements(self):
        for patch in ({"season":"2025/26"},{"teamId":"9"},{"scope":"Pool B"},{"basis":"retained_pre_kickoff_native_rank"},
                      {"checkedAt":"2026-12-15T09:00:00Z"},{"gender":"women"}):
            r=row();r["standings"][0].update(patch)
            self.assertIsNone(season_evidence(r,"italy-superlega",NOW),patch)
        r=row();r["season"]="2025/26"
        self.assertIsNone(season_evidence(r,"italy-superlega",NOW))
        self.assertEqual(build(boards([fixture()]),NOW)["rows"][0]["state"],"season_evidence_missing")
    def test_multiple_labels_and_conflicting_scope(self):
        result=build(boards([row(),row("124","2025/26")]),NOW)
        self.assertEqual(result["rows"][0]["state"],"multiple_season_labels_review")
        self.assertEqual(len(result["rows"][0]["seasons"]),2)
        conflict=row("124");conflict["country"]="Russia"
        conflict["competition"]="Superliga";conflict["sourceContexts"][0]["leagueName"]="Superliga"
        self.assertEqual(build(boards([row(),conflict]),NOW)["nativeCandidateScopes"],0)
if __name__=="__main__":unittest.main()
