"""V6.37 team inventory synthetic regression tests."""
import sqlite3
import unittest
from volleyball_source_integration_v2 import migrate,bind_reviewed_batch
from volleyball_team_inventory_v637 import build

NOW="2026-12-15T00:00:00Z"
class TeamInventoryTest(unittest.TestCase):
    def setUp(self):
        self.conn=sqlite3.connect(":memory:")
        self.addCleanup(self.conn.close)
        c=self.conn
        migrate(c)
        c.executemany("INSERT INTO vb2_sources VALUES(?,?,?,?,?)",[(1,"Synthetic","https://example.invalid","owned","Test"),(2,"Display","https://example.invalid","display_only","Test")])
        c.execute("INSERT INTO vb2_competitions VALUES(1,'SuperLega','Italy','M','indoor','1')")
        c.execute("INSERT INTO vb2_seasons VALUES(1,1,'2026/27')")
        c.executemany("INSERT INTO vb2_teams VALUES(?,?,?,?,?,?)",[
            (1,"A","Italy","M","indoor","club"),(2,"B","Italy","M","indoor","club"),
            (3,"C","Italy","W","indoor","club"),(4,"D","France","M","indoor","club"),
            (5,"B","Italy","M","indoor","club"),(6,"E","Italy","M","indoor","club")])
        c.executemany("INSERT INTO vb2_matches VALUES(?,1,?,?,?,?,NULL,NULL)",[
            (1,1,2,"2026-12-16T00:00:00Z","scheduled"),(2,3,1,"2026-12-14T00:00:00Z","completed")])
        c.execute("INSERT INTO vb2_people VALUES(1,'Player','player',NULL,NULL)")
        c.executemany("INSERT INTO vb2_rosters VALUES(1,?,1,?,?)",[
            (4,1,"2026-12-01T00:00:00Z"),(6,2,"2026-12-01T00:00:00Z")])
        bind_reviewed_batch(c,1,[dict(entity_type=k,external_id=e,canonical_id=i,
            source_url="https://example.invalid/test",observed_at="2026-01-01T00:00:00Z")
            for k,e,i in [("competition","c",1),("season","s",1),("team","a",1),("team","b",2),("team","d",4)]],
            reviewer="test",review_note="Synthetic only",reviewed_at="2026-01-02T00:00:00Z")
        c.commit()
        c.execute("PRAGMA query_only=ON")
    def test_membership_scope(self):
        before=self.conn.total_changes
        r=build(self.conn,NOW)
        self.assertEqual(r["targetCompetitions"],250)
        self.assertEqual(r["distinctStoredTeamIds"],4)
        self.assertEqual(r["reviewedTeamSeasonMemberships"],2)
        league=next(x for x in r["rows"] if x["key"]=="VB_ITA_M_01")
        s=league["seasons"][0]
        t={x["teamId"]:x for x in s["teams"]}
        self.assertEqual(t[1]["state"],"reviewed_common_source")
        self.assertEqual(t[1]["homeFixtures"],1)
        self.assertEqual(t[1]["awayFixtures"],1)
        self.assertEqual(t[2]["state"],"duplicate_identity_review")
        self.assertEqual(t[3]["state"],"scope_conflict")
        self.assertEqual(t[4]["membershipBasis"],"roster")
        self.assertEqual(t[4]["state"],"reviewed_common_source")
        self.assertNotIn(6,t)
        self.assertIsNone(r["verifiedTeamCoveragePct"])
        self.assertEqual(self.conn.total_changes,before)
    def test_missing_schema(self):
        with sqlite3.connect(":memory:") as c:
            self.assertEqual(build(c,NOW)["state"],"schema_missing")
    def test_web_filter(self):
        from volleyball_web_center_v3 import render
        html=render(self.conn,"/team-inventory",{"priority":"A","country":"Italy","gender":"M","season":"2026/27"})
        self.assertIn("250 League Team Inventory",html)
        self.assertIn("VB_ITA_M_01",html)
        self.assertIn("duplicate_identity_review",html)
        self.assertNotIn("VB_ITA_W_01",html)
        self.assertNotIn("VB_ITA_M_02",html)
if __name__=="__main__":unittest.main()
