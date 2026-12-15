"""V6.51 exact league/season profile regression."""
import sqlite3
import unittest
from datetime import datetime
from unittest.mock import patch
from volleyball_official_standings_v6 import migrate
from volleyball_historical_results_v6 import migrate as results
from volleyball_source_integration_v2 import bind_reviewed_batch
from volleyball_team_profile_v651 import build
NOW="2026-12-15T00:00:00Z"
URL="https://example.invalid/team"
class TeamProfileTest(unittest.TestCase):
    def setUp(self):
        c=self.conn=sqlite3.connect(":memory:")
        self.addCleanup(c.close)
        migrate(c);results(c)
        c.execute("INSERT INTO vb2_sources VALUES(1,'Synthetic','https://example.invalid','owned','Test')")
        c.execute("INSERT INTO vb2_competitions VALUES(1,'SuperLega','Italy','M','indoor','1')")
        c.executemany("INSERT INTO vb2_seasons VALUES(?,1,?)",[(1,"2026/27"),(2,"2025/26")])
        c.executemany("INSERT INTO vb2_teams VALUES(?,?,?,?,?,?)",[(1,"A","Italy","M","indoor","club"),(2,"B","Italy","M","indoor","club")])
        c.executemany("INSERT INTO vb2_matches VALUES(?,?,?,?,?,?,?,?)",[
            (1,1,1,2,"2026-12-10T00:00:00Z","completed",3,0),
            (2,1,2,1,"2026-12-20T00:00:00Z","scheduled",None,None),
            (3,2,1,2,"2025-12-10T00:00:00Z","completed",0,3)])
        c.executemany("INSERT INTO vb2_people VALUES(?,?,'player',NULL,NULL)",[(1,"P1"),(2,"Unreviewed"),(3,"Future")])
        bind_reviewed_batch(c,1,[dict(entity_type=k,external_id=e,canonical_id=i,source_url=URL,observed_at="2025-01-01T00:00:00Z")
            for k,e,i in [("competition","c",1),("season","s",1),("season","old",2),("team","a",1),("team","b",2),("match","m1",1),("match","m2",2),("match","m3",3),("person","p1",1),("person","p3",3)]],
            reviewer="test",review_note="Synthetic only",reviewed_at="2025-01-02T00:00:00Z")
        c.executemany("INSERT INTO vb2_result_observations VALUES(?,?,?,?,?,?)",[(1,1,"2026-12-10T12:00:00Z",URL,3,0),(1,3,"2025-12-10T12:00:00Z",URL,0,3)])
        c.executemany("INSERT INTO vb2_rosters(season_id,team_id,person_id,source_id,observed_at) VALUES(1,1,?,1,?)",[(1,"2026-12-01T00:00:00Z"),(2,"2026-12-01T00:00:00Z"),(3,"2026-12-20T00:00:00Z")])
        c.execute("INSERT INTO vb6_standing_snapshots VALUES(1,1,1,'overall','regular','all','2026-12-02T00:00:00Z','2026-12-02T01:00:00Z',?)",(URL,))
        c.executemany("INSERT INTO vb6_standing_entries VALUES(?,?,?,?,?,?,?,?,?)",[(1,1,8,4,2,2,8,8,6),(1,2,3,4,3,1,10,5,9)])
        c.commit()
        c.execute("PRAGMA query_only=ON")
    def test_profile(self):
        before=self.conn.total_changes
        r=build(self.conn,NOW,league_key="VB_ITA_M_01",season_id=1,team_id=1)
        self.assertEqual(r["targetCompetitions"],250)
        self.assertEqual(r["eligibleMatches"],1)
        self.assertEqual(r["history"][0]["result"],"W")
        self.assertEqual(r["upcoming"][0]["id"],2)
        self.assertEqual(len(r["form"]),18)
        self.assertEqual(r["standings"][0]["rank"],8)
        self.assertEqual(len(r["standings"]),1)
        self.assertEqual(r["reviewedRosterPlayers"],1)
        self.assertEqual(r["roster"][0]["player"],"P1")
        self.assertEqual(r["gaps"]["rejectedRosterRows"],2)
        self.assertEqual(build(self.conn,NOW,league_key="VB_ITA_M_01",season_id=1,team_id=1,side="away")["historyTotal"],0)
        self.assertIsNone(r["verifiedSeasonCoveragePct"])
        self.assertEqual(self.conn.total_changes,before)
    def test_scope(self):
        with self.assertRaises(ValueError):build(self.conn,NOW,league_key="VB_ITA_W_01",season_id=1,team_id=1)
        with self.assertRaises(ValueError):build(self.conn,NOW,league_key="VB_ITA_M_01",season_id=1,team_id=99)
    def test_web(self):
        from volleyball_web_center_v3 import render
        with patch("volleyball_web_center_v3.datetime") as clock:
            clock.now.return_value=datetime.fromisoformat(NOW.replace("Z","+00:00"))
            html=render(self.conn,"/team-profile",{"league_key":"VB_ITA_M_01","season_id":"1","team_id":"1"})
        self.assertIn("250 League Team Profile",html)
        self.assertIn("Reviewed roster observations",html)
        self.assertIn("P1",html)
        self.assertNotIn("Unreviewed",html)
        self.assertIn("/ranking-graph?",html)
        self.assertIn("/team-comparison?",html)
if __name__=="__main__":unittest.main()
