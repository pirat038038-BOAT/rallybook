"""Regression for cached league points, separate from rank and match scores."""
import copy
from pathlib import Path
from runpy import run_path
import unittest
from volleyball_daily_recovery_v411 import cached_native_points_pair, recover_points_pair

HERE = Path(__file__).resolve().parent
RANK = run_path(str(HERE/"test-volleyball-current-rank-recovery-v671.py"))
NOW, KEY, DAY = (RANK[k] for k in ("NOW","KEY","DAY"))
fixture = RANK["fixture"]

def cache():
    tables = RANK["cache"]()
    for row in tables[KEY]["rows"]:
        row.update(points=0, unit="points", views={"overall":{"points":0}})
    return tables

class PointsTests(unittest.TestCase):
    def test_equal_zero_points_are_valid(self):
        row=fixture()
        tables=cache()
        original=copy.deepcopy(tables)
        pair,reason=cached_native_points_pair(row,tables,NOW)
        self.assertEqual(reason,"verified_cached_pair")
        self.assertEqual(recover_points_pair(row,pair,NOW),2)
        self.assertEqual([v["points"] for v in row["standings"]],[0,0])
        self.assertNotIn("rank",row["standings"][0])
        self.assertEqual(recover_points_pair(row,pair,NOW),0)
        self.assertEqual(tables,original)

    def test_reject_non_points_and_conflicting_totals(self):
        for patch in ({"points":None},{"points":True},{"points":-1},{"points":1.5},
                      {"unit":"season_record"},{"unit":"sets"},
                      {"views":{"overall":{"points":1}}},
                      {"views":{"overall":{"points":False}}},
                      {"views":{"overall":[]}},{"views":[]}):
            tables=cache()
            tables[KEY]["rows"][1].update(patch)
            self.assertIsNone(cached_native_points_pair(fixture(),tables,NOW)[0],patch)

    def test_missing_scope_and_season(self):
        for patch in ({"season":None},{"season":"2025/26"},{"gender":"men"},
                      {"sourceConflicts":True},{"provider":"Betapilive"},
                      {"kickoffConfirmed":False}):
            self.assertIsNone(cached_native_points_pair({**fixture(),**patch},cache(),NOW)[0],patch)
        tables=cache()
        tables[KEY]["rows"][1]["scope"]="Other group"
        self.assertIsNone(cached_native_points_pair(fixture(),tables,NOW)[0])

    def test_no_stale_or_post_kickoff_points(self):
        for stamp in ("2026-12-14T07:00Z","2026-12-16T10:00Z"):
            tables=cache()
            tables[KEY]["checkedAt"]=stamp
            for v in tables[KEY]["rows"]:v["checkedAt"]=stamp
            self.assertIsNone(cached_native_points_pair(fixture(),tables,NOW)[0])
        row={**fixture(),"start":"2026-12-16T06:00Z","status":"completed"}
        self.assertIsNone(cached_native_points_pair(row,cache(),NOW)[0])

    def test_conflicting_duplicate_and_existing_snapshot(self):
        tables=cache()
        tables[KEY]["rows"].append(dict(tables[KEY]["rows"][0],points=3,views={"overall":{"points":3}}))
        self.assertEqual(cached_native_points_pair(fixture(),tables,NOW)[1],"ambiguous_native_team_points")
        pair,_=cached_native_points_pair(fixture(),cache(),NOW)
        for patch in ({"points":4},{"checkedAt":"2026-12-16T06:00Z"}):
            row=fixture()
            row["standings"]=[dict(pair[0],**patch),None]
            original=copy.deepcopy(row)
            self.assertEqual(recover_points_pair(row,pair,NOW),0)
            self.assertEqual(row,original)

    def test_daily_driver_rank_and_points_same_snapshot(self):
        driver=run_path(str(HERE/"recover-volleyball-daily-v411.py"))
        row=fixture()
        docs={DAY:{"date":DAY,"sport":"volleyball","matches":[row]}}
        report,*_=driver["recovery"](docs,[],[],[DAY],NOW,context_tables=cache())
        self.assertEqual(report[DAY]["recovered"]["cachedNativeRankSides"],2)
        self.assertEqual(report[DAY]["recovered"]["cachedNativePointsSides"],2)
        self.assertEqual([(s["rank"],s["points"]) for s in row["standings"]],[(2,0),(4,0)])
        self.assertEqual(row["standings"][0]["checkedAt"],row["standings"][1]["checkedAt"])

if __name__=="__main__":
    unittest.main()
