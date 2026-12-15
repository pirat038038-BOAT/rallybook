"""V6.58 test evidence denominators, missing schemas and non-paginated counts."""
import sqlite3
import unittest
from datetime import datetime
from unittest.mock import patch
from volleyball_official_standings_v6 import migrate
from volleyball_historical_results_v6 import migrate as results
from volleyball_source_integration_v2 import bind_reviewed_batch
from volleyball_coverage_dashboard_v658 import build,metric
NOW="2026-12-15T04:00:00Z"
URL="https://example.invalid/result"
class CoverageTest(unittest.TestCase):
    def setUp(self):
        c=self.conn=sqlite3.connect(":memory:")
        self.addCleanup(c.close)
        migrate(c);results(c)
        c.execute("INSERT INTO vb2_sources VALUES(1,'Synthetic','https://example.invalid','owned','Test')")
        c.execute("INSERT INTO vb2_competitions VALUES(1,'SuperLega','Italy','M','indoor','1')")
        c.execute("INSERT INTO vb2_seasons VALUES(1,1,'2026/27')")
        c.executemany("INSERT INTO vb2_teams VALUES(?,?,?,?,?,?)",[(1,"A","Italy","M","indoor","club"),(2,"B","Italy","M","indoor","club")])
        c.executemany("INSERT INTO vb2_matches VALUES(?,1,1,2,?,'completed',3,0)",[(1,"2026-12-14T00:00:00Z"),(2,"2026-12-15T00:00:00Z")])
        bind_reviewed_batch(c,1,[dict(entity_type=k,external_id=e,canonical_id=i,source_url=URL,observed_at="2026-01-01T00:00:00Z") for k,e,i in [("competition","c",1),("season","s",1),("team","a",1),("team","b",2),("match","m1",1),("match","m2",2)]],reviewer="test",review_note="Synthetic only",reviewed_at="2026-01-02T00:00:00Z")
        c.execute("INSERT INTO vb2_result_observations VALUES(1,1,'2026-12-14T12:00:00Z',?,3,0)",(URL,))
        c.execute("INSERT INTO vb6_standing_snapshots VALUES(1,1,1,'overall','regular','all','2026-12-13T00:00:00Z','2026-12-13T01:00:00Z',?)",(URL,))
        c.executemany("INSERT INTO vb6_standing_entries VALUES(?,?,?,?,?,?,?,?,?)",[(1,1,8,4,2,2,8,8,6),(1,2,3,4,3,1,10,5,9)])
        c.commit();c.execute("PRAGMA query_only=ON")
    def test_counts(self):
        before=self.conn.total_changes
        r=build(self.conn,NOW,league_key="VB_ITA_M_01")
        self.assertEqual(r["targetModuleCells"],5000)
        self.assertEqual(r["selectedModuleCells"],20)
        row=r["rows"][0]
        self.assertEqual(row["reviewedSeasons"],1)
        self.assertEqual(row["dailyMatches"],1)
        m={v["metric"]:v for v in row["metrics"]}
        self.assertEqual(m["Reviewed final results"]["available"],1)
        self.assertEqual(m["Reviewed final results"]["applicableStored"],2)
        self.assertEqual(m["Reviewed final results"]["additionalTo90"],1)
        self.assertEqual(m["Pre-match rank pairs"]["percent"],100)
        self.assertEqual(m["Daily priceA"]["state"],"source_not_selected")
        self.assertEqual(m["Player stats presence"]["state"],"schema_missing")
        self.assertIsNone(r["verifiedSeasonCoveragePct"])
        self.assertEqual(self.conn.total_changes,before)
    def test_all(self):
        r=build(self.conn,NOW,page_size=1)
        self.assertEqual(r["total"],250)
        self.assertEqual(r["selectedModuleCells"],5000)
        self.assertEqual(r["leaguesWithStoredFixtures"],1)
        self.assertEqual(r["leaguesWithReviewedSeasons"],1)
        self.assertEqual(len(r["rows"]),1)
        self.assertIsNone(metric("empty",0,0,"test")["percent"])
    def test_web(self):
        from volleyball_web_center_v3 import render
        with patch("volleyball_web_center_v3.datetime") as clock:
            clock.now.return_value=datetime.fromisoformat(NOW.replace("Z","+00:00"))
            html=render(self.conn,"/coverage-dashboard",{"league_key":"VB_ITA_M_01"})
        self.assertIn("250 League Coverage Dashboard",html)
        self.assertIn("Reviewed final results",html)
        self.assertIn("Recovery priority queue",html)
if __name__=="__main__":unittest.main()
