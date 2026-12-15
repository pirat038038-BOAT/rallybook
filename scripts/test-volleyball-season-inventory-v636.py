"""V6.36 synthetic season readiness and temporal checks."""
import sqlite3
import unittest
from volleyball_source_integration_v2 import migrate,bind_reviewed_batch
from volleyball_season_inventory_v636 import build

NOW="2026-12-15T00:00:00Z"

class SeasonInventoryTest(unittest.TestCase):
    def setUp(self):
        self.conn=sqlite3.connect(":memory:")
        self.addCleanup(self.conn.close)
        c=self.conn
        migrate(c)
        c.executemany("INSERT INTO vb2_sources VALUES(?,?,?,?,?)",[
            (1,"Synthetic A","https://example.invalid","owned","Test"),
            (2,"Synthetic B","https://example.invalid","owned","Test")])
        c.execute("INSERT INTO vb2_competitions VALUES(1,'SuperLega','Italy','M','indoor','1')")
        c.executemany("INSERT INTO vb2_seasons VALUES(?,1,?)",[(1,"2026/27"),(2,"2025/26"),(3,"2027/28")])
        c.executemany("INSERT INTO vb2_teams VALUES(?,?,'Italy','M','indoor','club')",[(1,"A"),(2,"B")])
        c.executemany("INSERT INTO vb2_matches VALUES(?,1,1,2,?,?,NULL,NULL)",[
            (1,"2026-12-16T00:00:00Z","scheduled"),
            (2,"2026-12-14T00:00:00Z","completed"),
            (3,None,"scheduled"),(4,"2026-12-13T00:00:00Z","scheduled"),
            (5,"2026-12-17T00:00:00Z","completed")])
        def bind(source,kind,external,cid,reviewed="2026-01-02T00:00:00Z"):
            bind_reviewed_batch(c,source,[dict(entity_type=kind,external_id=external,canonical_id=cid,
                source_url="https://example.invalid/test",observed_at="2026-01-01T00:00:00Z")],
                reviewer="test",review_note="Synthetic only",reviewed_at=reviewed)
        bind(1,"competition","c",1)
        bind(1,"season","s1",1)
        bind(2,"season","s2",2)
        bind(1,"season","s3",3,"2027-01-01T00:00:00Z")
        c.commit()
        c.execute("PRAGMA query_only=ON")

    def test_inventory(self):
        before=self.conn.total_changes
        r=build(self.conn,NOW)
        self.assertEqual(r["targetCompetitions"],250)
        self.assertEqual(r["leaguesWithStoredSeasons"],1)
        self.assertEqual(r["storedSeasons"],3)
        self.assertEqual(r["seasonsWithReviewedCommonSource"],1)
        self.assertEqual(r["storedFixtures"],5)
        self.assertEqual(r["upcomingStored"],1)
        self.assertEqual(r["completedDated"],1)
        league=next(x for x in r["rows"] if x["key"]=="VB_ITA_M_01")
        seasons={s["seasonId"]:s for s in league["seasons"]}
        self.assertEqual(seasons[1]["state"],"reviewed_source_available")
        self.assertEqual(seasons[1]["missingOrInvalidDate"],1)
        self.assertEqual(seasons[1]["pastScheduled"],1)
        self.assertEqual(seasons[1]["futureCompletedConflict"],1)
        self.assertEqual(seasons[2]["reviewedCommonSourceCount"],0)
        self.assertEqual(seasons[3]["reviewedCommonSourceCount"],0)
        self.assertIsNone(seasons[1]["verifiedCoveragePct"])
        self.assertIsNone(r["verifiedSeasonCoveragePct"])
        self.assertEqual(self.conn.total_changes,before)

    def test_missing_schema(self):
        with sqlite3.connect(":memory:") as c:
            self.assertEqual(build(c,NOW)["state"],"schema_missing")

    def test_web_filters(self):
        from volleyball_web_center_v3 import render
        html=render(self.conn,"/season-inventory",{"priority":"A","country":"Italy","gender":"M","season":"2026/27"})
        self.assertIn("250 League Season Inventory",html)
        self.assertIn("2026/27",html)
        self.assertIn("VB_ITA_M_01",html)
        self.assertNotIn("VB_ITA_W_01",html)
        self.assertNotIn("VB_ITA_M_02",html)

if __name__=="__main__":unittest.main()
