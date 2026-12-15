"""Synthetic V6.40 standings inventory regression."""
import sqlite3
import unittest
from volleyball_official_standings_v6 import migrate
from volleyball_source_integration_v2 import bind_reviewed_batch
from volleyball_standings_inventory_v640 import build

NOW="2026-12-15T00:00:00Z"
class StandingsInventoryTest(unittest.TestCase):
    def setUp(self):
        c=self.conn=sqlite3.connect(":memory:")
        self.addCleanup(c.close)
        migrate(c)
        c.executemany("INSERT INTO vb2_sources VALUES(?,?,?,?,?)",[(1,"Approved","https://example.invalid","owned","Test"),(2,"Restricted","https://example.invalid","display_only","Test")])
        c.execute("INSERT INTO vb2_competitions VALUES(1,'SuperLega','Italy','M','indoor','1')")
        c.execute("INSERT INTO vb2_seasons VALUES(1,1,'2026/27')")
        c.executemany("INSERT INTO vb2_teams VALUES(?,?,?,?,?,?)",[(1,"A","Italy","M","indoor","club"),(2,"B","Italy","M","indoor","club"),(3,"C","Italy","W","indoor","club")])
        bind_reviewed_batch(c,1,[dict(entity_type=k,external_id=e,canonical_id=i,source_url="https://example.invalid/test",observed_at="2026-01-01T00:00:00Z")
            for k,e,i in [("competition","c",1),("season","s",1),("team","a",1),("team","b",2),("team","c",3)]],reviewer="test",review_note="Synthetic only",reviewed_at="2026-01-02T00:00:00Z")
        for snap,source,scope,phase,day in [(1,1,"overall","regular","01"),(2,1,"overall","regular","10"),(3,1,"overall","regular","20"),(4,1,"home","regular","10"),(5,2,"overall","regular","10"),(6,1,"away","regular","10")]:
            dt="2026-12-"+day+"T00:00:00Z"
            c.execute("INSERT INTO vb6_standing_snapshots VALUES(?,1,?,?,?,'all',?,?,?)",(snap,source,scope,phase,dt,dt,"https://example.invalid/table"))
        for snap,a,b in [(1,2,1),(2,1,2),(3,2,1),(4,1,2),(5,1,2)]:
            c.executemany("INSERT INTO vb6_standing_entries VALUES(?,?,?,?,?,?,?,?,?)",[(snap,1,a,4,3,1,10,5,9),(snap,2,b,4,1,3,5,10,3)])
        c.execute("INSERT INTO vb6_standing_entries VALUES(6,3,1,0,0,0,NULL,NULL,NULL)")
        c.commit()
        c.execute("PRAGMA query_only=ON")
    def test_tables(self):
        before=self.conn.total_changes
        r=build(self.conn,NOW,priority="A",country="Italy")
        self.assertEqual(r["targetCompetitions"],250)
        self.assertEqual(r["tableCount"],3)
        self.assertEqual(r["reviewedTableCount"],2)
        self.assertEqual(r["total"],4)
        self.assertEqual(r["gaps"]["futureSnapshots"],1)
        self.assertEqual(r["gaps"]["unreviewedSourceSnapshots"],1)
        self.assertEqual(r["gaps"]["invalidLatestTables"],1)
        overall=[x for x in r["rows"] if x["scope"]=="overall"]
        self.assertEqual(overall[0]["teamId"],1)
        self.assertEqual(overall[0]["previousRank"],2)
        self.assertEqual(overall[0]["rankChange"],1)
        self.assertEqual(overall[0]["winRatePct"],75)
        self.assertEqual(len(build(self.conn,NOW,scope="home")["rows"]),2)
        self.assertEqual(build(self.conn,NOW,scope="away")["total"],0)
        self.assertIsNone(r["verifiedSeasonCoveragePct"])
        self.assertEqual(self.conn.total_changes,before)
    def test_web(self):
        from volleyball_web_center_v3 import render
        from unittest.mock import patch
        from datetime import datetime
        with patch("volleyball_web_center_v3.datetime") as clock:
            clock.now.return_value=datetime.fromisoformat(NOW.replace("Z","+00:00"))
            html=render(self.conn,"/standings-inventory",{"country":"Italy","scope":"overall"})
        self.assertIn("250 League Standings",html)
        self.assertIn("rankChange",html)
        self.assertIn("VB_ITA_M_01",html)
        self.assertNotIn("Restricted",html)
    def test_missing(self):
        with sqlite3.connect(":memory:") as c:self.assertEqual(build(c,NOW)["state"],"schema_missing")
        with self.assertRaises(ValueError):build(self.conn,NOW,scope="invalid")
if __name__=="__main__":unittest.main()
