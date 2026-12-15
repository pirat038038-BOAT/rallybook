import copy
import runpy
import unittest
from pathlib import Path
from volleyball_cached_season_review_v659 import build,cache_pair

fixture_module=runpy.run_path(str(Path(__file__).with_name("test-volleyball-native-season-v658.py")))
NOW=fixture_module["NOW"]
row=fixture_module["row"]
boards=fixture_module["boards"]
KEY="Scores24|volleyball|italy-superlega"
SLUG="italy-superlega"
def cache(r):
    return {"tables":{KEY:dict(provider="Scores24",sport="volleyball",leagueName="SuperLega",
        source=r["standings"][0]["source"],checkedAt=r["standings"][0]["checkedAt"],rows=copy.deepcopy(r["standings"]))}}

class CacheSeasonTest(unittest.TestCase):
    def test_cached_pair_only(self):
        r=row();state=cache(r);r.pop("standings")
        snapshots=boards([r]);before=copy.deepcopy((snapshots,state))
        result=build(snapshots,state,NOW)
        self.assertEqual((snapshots,state),before)
        self.assertEqual(result["leaguesWithConsistentSeasonLeads"],1)
        self.assertEqual(result["evidenceOrigins"],{"exact_native_cached_table":1})
        self.assertIsNone(result["rows"][0]["seasons"][0]["providerSeasonId"])
    def test_conflict_and_missing(self):
        r=row();state=cache(r)
        for entry in state["tables"][KEY]["rows"]:entry["season"]="2025/26"
        result=build(boards([r]),state,NOW)
        self.assertEqual(result["rows"][0]["state"],"conflict_review")
        self.assertEqual(result["leaguesWithConsistentSeasonLeads"],0)
        r.pop("standings")
        self.assertEqual(build(boards([r]),{"tables":{}},NOW)["rows"][0]["reasons"],{"missing_cached_table":1})
    def test_scope_checks(self):
        r=row();state=cache(r)
        for patch in ({"leagueName":"Serie A2"},{"gender":"women"},{"checkedAt":"2026-12-15T09:00:00Z"},{"source":"https://example.invalid"}):
            wrong=copy.deepcopy(state);wrong["tables"][KEY].update(patch)
            self.assertIsNone(cache_pair(r,SLUG,wrong,NOW)[0])
        wrong=copy.deepcopy(state);wrong["tables"][KEY]["rows"].append({**r["standings"][0],"scope":"Other"})
        self.assertEqual(cache_pair(r,SLUG,wrong,NOW)[1],"ambiguous_cached_team")
        wrong=copy.deepcopy(state);wrong["tables"][KEY]["rows"].pop()
        self.assertEqual(cache_pair(r,SLUG,wrong,NOW)[1],"missing_exact_team")
if __name__=="__main__":unittest.main()
