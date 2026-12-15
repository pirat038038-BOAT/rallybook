"""V6.43 comparison regression using synthetic local records."""
import sqlite3
import unittest
from volleyball_historical_results_v6 import migrate
from volleyball_source_integration_v2 import bind_reviewed_batch
from volleyball_team_comparison_v643 import compare
NOW="2026-12-15T00:00:00Z"

class ComparisonTest(unittest.TestCase):
    def setUp(self):
        c=self.conn=sqlite3.connect(":memory:")
        self.addCleanup(c.close)
        migrate(c)
        c.execute("INSERT INTO vb2_sources VALUES(1,'Synthetic','https://example.invalid','owned','Test')")
        c.execute("INSERT INTO vb2_competitions VALUES(1,'SuperLega','Italy','M','indoor','1')")
        c.execute("INSERT INTO vb2_seasons VALUES(1,1,'2026/27')")
        c.executemany("INSERT INTO vb2_teams VALUES(?,?,?,?,?,?)",[(i,name,"Italy","M","indoor","club") for i,name in [(1,"A"),(2,"B"),(3,"C")]])
        c.executemany("INSERT INTO vb2_matches VALUES(?,1,?,?,?,'completed',?,?)",[
            (1,1,2,"2026-12-10T00:00:00Z",3,0),(2,2,1,"2026-12-11T00:00:00Z",3,1),
            (3,1,3,"2026-12-12T00:00:00Z",3,2),(4,2,3,"2026-12-13T00:00:00Z",0,3)])
        bind_reviewed_batch(c,1,[dict(entity_type=k,external_id=e,canonical_id=i,
            source_url="https://example.invalid/test",observed_at="2026-01-01T00:00:00Z")
            for k,e,i in [("competition","c",1),("season","s",1),("team","a",1),("team","b",2),("team","c3",3),("match","m1",1),("match","m2",2),("match","m3",3),("match","m4",4)]],
            reviewer="test",review_note="Synthetic only",reviewed_at="2026-01-02T00:00:00Z")
        c.executemany("INSERT INTO vb2_result_observations VALUES(?,?,?,?,?,?)",[
            (1,1,"2026-12-10T12:00:00Z","https://example.invalid/result",3,0),
            (1,2,"2026-12-11T12:00:00Z","https://example.invalid/result",3,1),
            (1,3,"2026-12-12T12:00:00Z","https://example.invalid/result",3,2),
            (1,4,"2026-12-15T00:00:00Z","https://example.invalid/result",0,3)])
        c.executemany("INSERT INTO vb6_set_score_observations VALUES(?,?,?,?,?,?,?)",[
            (1,1,"2026-12-10T12:00:00Z","https://example.invalid/result",i,25,20) for i in range(1,4)])
        c.commit()
        c.execute("PRAGMA query_only=ON")

    def test_comparison(self):
        before=self.conn.total_changes
        r=compare(self.conn,NOW,1,1,2)
        self.assertEqual(r["targetCompetitions"],250)
        self.assertEqual(len(r["rows"]),36)
        by={(x["mode"],x["sideA"],x["window"]):x for x in r["rows"]}
        f=by[("form","overall",5)]
        self.assertEqual(f["teamA"]["matchIds"],[3,2,1])
        self.assertEqual(f["teamB"]["matchIds"],[2,1])
        self.assertEqual(f["teamA"]["wins"],2)
        self.assertEqual(f["teamA"]["averagePointsFor"],75)
        h=by[("h2h","overall",5)]
        self.assertEqual(h["teamA"]["matchIds"],[2,1])
        self.assertEqual(h["teamA"]["matchIds"],h["teamB"]["matchIds"])
        self.assertEqual(h["teamA"]["wins"],h["teamB"]["losses"])
        home=by[("h2h","home",5)]
        self.assertEqual(home["sideB"],"away")
        self.assertEqual(home["teamA"]["matchIds"],[1])
        self.assertEqual(home["teamB"]["averagePointsFor"],60)
        self.assertEqual(by[("h2h","away","all")]["teamA"]["matchIds"],[2])
        self.assertIsNone(r["verifiedSeasonCoveragePct"])
        self.assertEqual(self.conn.total_changes,before)

    def test_invalid(self):
        for args in [(1,1,1),(1,1,99),(99,1,2)]:
            with self.assertRaises(ValueError):compare(self.conn,NOW,*args)
        with sqlite3.connect(":memory:") as c:
            self.assertEqual(compare(c,NOW,1,1,2)["state"],"schema_missing")

    def test_web(self):
        from volleyball_web_center_v3 import render
        from unittest.mock import patch
        from datetime import datetime
        with patch("volleyball_web_center_v3.datetime") as clock:
            clock.now.return_value=datetime.fromisoformat(NOW.replace("Z","+00:00"))
            html=render(self.conn,"/team-comparison",{"season_id":"1","team_a":"1","team_b":"2"})
        self.assertIn("250 League Team Comparison",html)
        self.assertIn("Head-to-head",html)
        self.assertIn("VB_ITA_M_01",html)
        self.assertIn("Recent meetings",html)

if __name__=="__main__":unittest.main()
