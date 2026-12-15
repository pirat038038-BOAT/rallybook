"""V6.42 offline form inventory regression."""
import sqlite3
import unittest
from volleyball_historical_results_v6 import migrate
from volleyball_source_integration_v2 import bind_reviewed_batch
from volleyball_form_inventory_v642 import build
NOW="2026-12-15T00:00:00Z"
class FormInventoryTest(unittest.TestCase):
    def setUp(self):
        c=self.conn=sqlite3.connect(":memory:")
        self.addCleanup(c.close)
        migrate(c)
        c.execute("INSERT INTO vb2_sources VALUES(1,'Synthetic','https://example.invalid','owned','Test')")
        c.execute("INSERT INTO vb2_competitions VALUES(1,'SuperLega','Italy','M','indoor','1')")
        c.execute("INSERT INTO vb2_seasons VALUES(1,1,'2026/27')")
        c.executemany("INSERT INTO vb2_teams VALUES(?,?,?,?,?,?)",[(1,"A","Italy","M","indoor","club"),(2,"B","Italy","M","indoor","club")])
        c.executemany("INSERT INTO vb2_matches VALUES(?,1,?,?,?,'completed',?,?)",[
            (1,1,2,"2026-12-10T00:00:00Z",3,0),(2,2,1,"2026-12-11T00:00:00Z",3,1),
            (3,1,2,"2026-12-12T00:00:00Z",3,0)])
        bind_reviewed_batch(c,1,[dict(entity_type=k,external_id=e,canonical_id=i,source_url="https://example.invalid/test",observed_at="2026-01-01T00:00:00Z")
            for k,e,i in [("competition","c",1),("season","s",1),("team","a",1),("team","b",2),("match","m1",1),("match","m2",2),("match","m3",3)]],
            reviewer="test",review_note="Synthetic only",reviewed_at="2026-01-02T00:00:00Z")
        c.executemany("INSERT INTO vb2_result_observations VALUES(?,?,?,?,?,?)",[
            (1,1,"2026-12-10T12:00:00Z","https://example.invalid/result",3,0),
            (1,2,"2026-12-11T12:00:00Z","https://example.invalid/result",3,1),
            (1,3,"2026-12-15T00:00:00Z","https://example.invalid/result",3,0)])
        c.executemany("INSERT INTO vb6_set_score_observations VALUES(?,?,?,?,?,?,?)",[
            (1,1,"2026-12-10T12:00:00Z","https://example.invalid/result",i,25,20) for i in range(1,4)])
        c.commit()
        c.execute("PRAGMA query_only=ON")
    def test_windows(self):
        before=self.conn.total_changes
        r=build(self.conn,NOW,team_id=1,priority="A",country="Italy")
        self.assertEqual(r["targetCompetitions"],250)
        self.assertEqual(r["total"],1)
        self.assertEqual([x["window"] for x in r["rows"]],[5,10,15,20,25])
        row=r["rows"][0]
        self.assertEqual(row["played"],2)
        self.assertEqual(row["wins"],1)
        self.assertEqual(row["losses"],1)
        self.assertEqual(row["setsFor"],4)
        self.assertEqual(row["setsAgainst"],3)
        self.assertEqual(row["winRatePct"],50)
        self.assertEqual(row["averagePointsFor"],75)
        self.assertEqual(row["averagePointsAgainst"],60)
        self.assertEqual(row["pointsSample"],1)
        self.assertEqual(row["pointsSamplePct"],50)
        self.assertEqual(row["matchIds"],[2,1])
        self.assertEqual(row["formNewestFirst"],"L W")
        self.assertFalse(row["fullWindow"])
        self.assertEqual(row["missingToWindow"],3)
        self.assertEqual(r["memberships"][0]["missingResultEvidence"],1)
        self.assertIsNone(r["verifiedSeasonCoveragePct"])
        self.assertEqual(self.conn.total_changes,before)
        self.assertEqual(build(self.conn,NOW,team_id=1,side="away")["rows"][0]["wins"],0)
        self.assertEqual(build(self.conn,NOW,team_id=1,side="home")["rows"][0]["wins"],1)
        self.assertEqual(build(self.conn,NOW,gender="W")["total"],0)
    def test_pagination(self):
        self.assertEqual(build(self.conn,NOW,page=2,page_size=1)["rows"][0]["teamId"],2)
        with self.assertRaises(ValueError):build(self.conn,NOW,side="invalid")
        with sqlite3.connect(":memory:") as c:
            self.assertEqual(build(c,NOW)["state"],"schema_missing")
    def test_web(self):
        from volleyball_web_center_v3 import render
        from unittest.mock import patch
        from datetime import datetime
        with patch("volleyball_web_center_v3.datetime") as clock:
            clock.now.return_value=datetime.fromisoformat(NOW.replace("Z","+00:00"))
            html=render(self.conn,"/form-inventory",{"country":"Italy","team_id":"1","side":"overall"})
        self.assertIn("250 League Form Analysis",html)
        self.assertIn("averagePointsFor",html)
        self.assertIn("L W",html)
        self.assertIn("VB_ITA_M_01",html)
if __name__=="__main__":unittest.main()
