"""Offline regression: exact Scores24 cached rank recovery."""
import copy
from datetime import datetime, timezone
from pathlib import Path
from runpy import run_path
import unittest
from volleyball_daily_recovery_v411 import cached_native_rank_pair, recover_rank_pair

NOW=datetime(2026,12,16,9,tzinfo=timezone.utc)
KEY="Scores24|volleyball|example"
URL="https://scores24.live/en/volleyball/l-example/standings"
MATCH="https://scores24.live/en/volleyball/m-example-match"
DAY="2026-12-16"

def fixture():
    return dict(id="scores24-volleyball-123",provider="Scores24",country="Italy",countryBasis="league",
                competition="Example League",gender="women",discipline="teams",season="2026/27",
                a="Alpha",b="Beta",aId="10",bId="20",date=DAY,start="2026-12-16T12:00Z",
                status="scheduled",source=MATCH,checkedAt="2026-12-16T08:00Z",
                sourceContexts=[dict(provider="Scores24",providerMatchId="123",leagueSlug="example",
                    tableKey=KEY,leagueName="Example League",source=MATCH,
                    sourceTeamIds=["10","20"],teamIds=["10","20"])])

def cache():
    stamp="2026-12-16T07:00Z"
    a=dict(provider="Scores24",source=URL,gender="women",season="2026/27",scope="League",
           checkedAt=stamp,basis="latest_verified_table",volleyballStanding=True,teamId="10",rank=2)
    return {KEY:dict(provider="Scores24",sport="volleyball",source=URL,leagueName="Example League",
                     gender=None,checkedAt=stamp,rows=[a,dict(a,teamId="20",rank=4)])}

class RankTests(unittest.TestCase):
    def test_exact_pair_and_idempotence(self):
        row=fixture()
        tables=cache()
        before=copy.deepcopy(tables)
        pair,reason=cached_native_rank_pair(row,tables,NOW)
        self.assertEqual(reason,"verified_cached_pair")
        self.assertEqual(recover_rank_pair(row,pair,NOW),2)
        self.assertEqual([v["rank"] for v in row["standings"]],[2,4])
        self.assertEqual(row["standings"][0]["checkedAt"],tables[KEY]["checkedAt"])
        self.assertNotIn("points",row["standings"][0])
        self.assertEqual(recover_rank_pair(row,pair,NOW),0)
        self.assertEqual(tables,before)

    def test_missing_season_and_scope(self):
        for patch in ({"season":None},{"season":"2025/26"},{"gender":"men"},
                      {"countryBasis":"unknown"},{"sourceConflicts":True},
                      {"kickoffConfirmed":False},{"aId":"99"},{"date":"2026-12-17"},
                      {"provider":"Betapilive"}):
            row={**fixture(),**patch}
            self.assertIsNone(cached_native_rank_pair(row,cache(),NOW)[0],patch)

    def test_stale_future_and_post_kickoff(self):
        for stamp in ("2026-12-14T07:00Z","2026-12-16T10:00Z","2026-12-16T12:00Z"):
            tables=cache()
            tables[KEY]["checkedAt"]=stamp
            for s in tables[KEY]["rows"]:s["checkedAt"]=stamp
            self.assertIsNone(cached_native_rank_pair(fixture(),tables,NOW)[0])
        row={**fixture(),"start":"2026-12-16T06:00Z","status":"completed"}
        self.assertIsNone(cached_native_rank_pair(row,cache(),NOW)[0])

    def test_ambiguous_rank_or_group(self):
        for patch in ({"rank":True},{"rank":2},{"scope":"Other"},{"season":"2025/26"},
                      {"volleyballStanding":False},{"teamId":"30"},{"source":"https://example.com"}):
            tables=cache()
            tables[KEY]["rows"][1].update(patch)
            self.assertIsNone(cached_native_rank_pair(fixture(),tables,NOW)[0],patch)
        tables=cache()
        tables[KEY]["rows"].append(dict(tables[KEY]["rows"][0],rank=5))
        self.assertEqual(cached_native_rank_pair(fixture(),tables,NOW)[1],"ambiguous_native_team_rank")

    def test_existing_conflicting_rank_not_overwritten(self):
        row=fixture()
        pair,_=cached_native_rank_pair(row,cache(),NOW)
        row["standings"]=[dict(pair[0],rank=7),None]
        original=copy.deepcopy(row)
        self.assertEqual(recover_rank_pair(row,pair,NOW),0)
        self.assertEqual(row,original)

    def test_daily_recovery_driver(self):
        driver=run_path(str(Path(__file__).with_name("recover-volleyball-daily-v411.py")))
        row=fixture()
        docs={DAY:{"date":DAY,"sport":"volleyball","matches":[row]}}
        report,*_=driver["recovery"](docs,[],[],[DAY],NOW,context_tables=cache())
        self.assertEqual(report[DAY]["recovered"]["cachedNativeRankSides"],2)
        self.assertEqual([s["rank"] for s in row["standings"]],[2,4])

if __name__=="__main__":
    unittest.main()
