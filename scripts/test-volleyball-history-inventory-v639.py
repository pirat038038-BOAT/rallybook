"""V6.39 offline historical result validation."""
import sqlite3
import unittest
from volleyball_historical_results_v6 import migrate
from volleyball_source_integration_v2 import bind_reviewed_batch
from volleyball_history_inventory_v639 import build

NOW="2026-12-15T00:00:00Z"
class HistoryInventoryTest(unittest.TestCase):
    def setUp(self):
        c=self.conn=sqlite3.connect(":memory:")
        self.addCleanup(c.close)
        migrate(c)
        c.execute("INSERT INTO vb2_sources VALUES(1,'Synthetic','https://example.invalid','owned','Test')")
        c.execute("INSERT INTO vb2_competitions VALUES(1,'SuperLega','Italy','M','indoor','1')")
        c.execute("INSERT INTO vb2_seasons VALUES(1,1,'2026/27')")
        c.executemany("INSERT INTO vb2_teams VALUES(?,?,?,?,?,?)",[
            (1,"A","Italy","M","indoor","club"),(2,"B","Italy","M","indoor","club"),
            (3,"C","Italy","W","indoor","club")])
        c.executemany("INSERT INTO vb2_matches VALUES(?,1,1,?,?,?,?,?)",[
            (1,2,"2026-12-14T02:00:00Z","completed",3,0),
            (2,2,"2026-12-14T03:00:00Z","completed",1,1),
            (3,2,"2026-12-14T04:00:00Z","completed",1,3),
            (4,2,None,"completed",3,1),
            (5,2,"2026-12-16T00:00:00Z","completed",3,1),
            (6,3,"2026-12-14T05:00:00Z","completed",3,0)])
        c.executemany("INSERT INTO vb2_set_scores VALUES(?,?,?,?)",[(1,i,25,20) for i in range(1,4)]+[(3,1,25,10)])
        bind_reviewed_batch(c,1,[dict(entity_type=k,external_id=e,canonical_id=i,
            source_url="https://example.invalid/test",observed_at="2026-01-01T00:00:00Z")
            for k,e,i in [("competition","c",1),("season","s",1),("team","a",1),("team","b",2),("match","m",1),("match","n",3)]],
            reviewer="test",review_note="Synthetic only",reviewed_at="2026-01-02T00:00:00Z")
        c.executemany("INSERT INTO vb2_result_observations VALUES(?,?,?,?,?,?)",[
            (1,1,"2026-12-14T10:00:00Z","https://example.invalid/result",3,0),
            (1,3,"2026-12-14T10:00:00Z","https://example.invalid/result",3,1)])
        c.commit()
        c.execute("PRAGMA query_only=ON")
    def test_result_quality(self):
        before=self.conn.total_changes
        r=build(self.conn,NOW,start_day="2026-12-14",days=1,priority="A",country="Italy")
        self.assertEqual(r["targetCompetitions"],250)
        self.assertEqual(r["total"],3)
        self.assertEqual(r["gaps"],{"undatedCompleted":1,"futureCompleted":1,"scopeConflicts":1})
        rows={x["id"]:x for x in r["rows"]}
        self.assertEqual(rows[1]["resultA"],"W")
        self.assertEqual(rows[1]["resultB"],"L")
        self.assertEqual(rows[1]["pointsA"],75)
        self.assertEqual(rows[1]["set3"],"25:20")
        self.assertIsNone(rows[1]["set4"])
        self.assertEqual(rows[1]["evidenceState"],"reviewed_matching_result")
        self.assertIsNone(rows[2]["score"])
        self.assertEqual(rows[3]["resultB"],"W")
        self.assertIsNone(rows[3]["pointsA"])
        self.assertEqual(rows[3]["evidenceState"],"conflicting_observation")
        self.assertEqual(r["storedCoverage"]["finalScore"]["available"],2)
        self.assertEqual(r["storedCoverage"]["completeSetSequence"]["available"],1)
        self.assertEqual(r["storedCoverage"]["completeSetSequence"]["additionalTo90"],2)
        self.assertIsNone(r["verifiedSeasonCoveragePct"])
        self.assertEqual(self.conn.total_changes,before)
        self.assertEqual(build(self.conn,NOW,start_day="2026-12-14",days=1,page=2,page_size=1)["rows"][0]["id"],2)
    def test_invalid_and_missing(self):
        with self.assertRaises(ValueError):build(self.conn,NOW,days=0)
        with sqlite3.connect(":memory:") as c:
            self.assertEqual(build(c,NOW)["state"],"schema_missing")
    def test_web(self):
        from volleyball_web_center_v3 import render
        html=render(self.conn,"/history-inventory",{"start_day":"2026-12-14","days":"1","priority":"A","country":"Italy"})
        self.assertIn("250 League Historical Results",html)
        self.assertIn("25:20",html)
        self.assertIn("conflicting_observation",html)

if __name__=="__main__":unittest.main()
