"""V6.38 offline fixture inventory regression."""
import sqlite3
import unittest
from volleyball_source_integration_v2 import migrate,bind_reviewed_batch
from volleyball_upcoming_inventory_v638 import build
NOW="2026-12-15T00:00:00Z"

class UpcomingInventoryTest(unittest.TestCase):
    def setUp(self):
        c=self.conn=sqlite3.connect(":memory:")
        self.addCleanup(c.close)
        migrate(c)
        c.execute("INSERT INTO vb2_sources VALUES(1,'Synthetic','https://example.invalid','owned','Test')")
        c.execute("INSERT INTO vb2_competitions VALUES(1,'SuperLega','Italy','M','indoor','1')")
        c.execute("INSERT INTO vb2_seasons VALUES(1,1,'2026/27')")
        c.executemany("INSERT INTO vb2_teams VALUES(?,?,?,?,?,?)",[
            (1,"A","Italy","M","indoor","club"),(2,"B","Italy","M","indoor","club"),(3,"C","Italy","W","indoor","club")])
        c.executemany("INSERT INTO vb2_matches VALUES(?,1,1,?,?,?,NULL,NULL)",[
            (1,2,"2026-12-15T02:00:00Z","scheduled"),
            (2,2,"2026-12-15T16:59:00Z","scheduled"),
            (3,2,"2026-12-15T17:00:00Z","scheduled"),
            (4,2,None,"scheduled"),
            (5,2,"2026-12-14T23:59:00Z","scheduled"),
            (6,3,"2026-12-15T03:00:00Z","scheduled"),
            (7,2,"2026-12-15T04:00:00Z","postponed"),
            (8,2,"2026-12-15T05:00:00Z","completed")])
        bind_reviewed_batch(c,1,[dict(entity_type=k,external_id=e,canonical_id=i,
            source_url="https://example.invalid/test",observed_at="2026-01-01T00:00:00Z")
            for k,e,i in [("competition","c",1),("season","s",1),("team","a",1),("team","b",2),("match","m",1)]],
            reviewer="test",review_note="Synthetic only",reviewed_at="2026-01-02T00:00:00Z")
        c.commit()
        c.execute("PRAGMA query_only=ON")

    def test_window_and_gaps(self):
        before=self.conn.total_changes
        r=build(self.conn,NOW,days=1,priority="A",country="Italy",gender="M",page_size=1)
        self.assertEqual(r["targetCompetitions"],250)
        self.assertEqual(r["total"],2)
        self.assertEqual(r["reviewedIdentityFixtures"],1)
        self.assertEqual(r["rows"][0]["id"],1)
        self.assertEqual(r["rows"][0]["time"],"09:00")
        self.assertEqual(r["groups"][0]["lastTime"],"23:59")
        self.assertEqual(r["gaps"],{"undatedOpenFixtures":1,"pastScheduled":1,"postponedOrUnknownInWindow":1,"scopeConflictsInWindow":1})
        self.assertIsNone(r["verifiedScheduleCoveragePct"])
        self.assertFalse(r["rows"][0]["officialScheduleVerified"])
        self.assertEqual(self.conn.total_changes,before)
        r=build(self.conn,NOW,days=1,page=2,page_size=1)
        self.assertEqual(r["rows"][0]["id"],2)
        self.assertEqual(r["rows"][0]["identityState"],"identity_review_required")
        self.assertEqual(build(self.conn,NOW,start_day="2026-12-16",days=1)["rows"][0]["id"],3)
        self.assertEqual(build(self.conn,NOW,days=1,team_id=3)["total"],0)
        self.assertEqual(build(self.conn,NOW,days=1,gender="W")["total"],0)

    def test_invalid(self):
        with self.assertRaises(ValueError):build(self.conn,NOW,days=367)
        with self.assertRaises(ValueError):build(self.conn,NOW,page=0)
        with sqlite3.connect(":memory:") as c:
            self.assertEqual(build(c,NOW)["state"],"schema_missing")

    def test_web(self):
        from volleyball_web_center_v3 import render
        from unittest.mock import patch
        from datetime import datetime
        with patch("volleyball_web_center_v3.datetime") as clock:
            clock.now.return_value=datetime.fromisoformat(NOW.replace("Z","+00:00"))
            html=render(self.conn,"/upcoming-inventory",{"start_day":"2026-12-15","days":"1","country":"Italy","gender":"M"})
        self.assertIn("250 League Upcoming Fixtures",html)
        self.assertIn("VB_ITA_M_01",html)
        self.assertIn("23:59",html)
        self.assertIn("identity_review_required",html)

if __name__=="__main__":unittest.main()
