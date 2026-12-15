"""Synthetic V6.44 coverage regression."""
import sqlite3
import unittest
from volleyball_player_stats_v6 import migrate as players
from volleyball_team_stats_v6 import migrate as teams
from volleyball_lineups_v6 import migrate as lineups
from volleyball_source_integration_v2 import bind_reviewed_batch
from volleyball_stats_inventory_v644 import build
NOW="2026-12-15T00:00:00Z"
SEEN="2026-12-12T12:00:00Z"
URL="https://example.invalid/stats"
class StatsInventoryTest(unittest.TestCase):
    def setUp(self):
        c=self.conn=sqlite3.connect(":memory:")
        self.addCleanup(c.close)
        players(c);teams(c);lineups(c)
        c.execute("INSERT INTO vb2_sources VALUES(1,'Synthetic','https://example.invalid','owned','Test')")
        c.execute("INSERT INTO vb2_competitions VALUES(1,'SuperLega','Italy','M','indoor','1')")
        c.execute("INSERT INTO vb2_seasons VALUES(1,1,'2026/27')")
        c.executemany("INSERT INTO vb2_teams VALUES(?,?,?,?,?,?)",[(1,"A","Italy","M","indoor","club"),(2,"B","Italy","M","indoor","club")])
        c.executemany("INSERT INTO vb2_matches VALUES(?,1,1,2,'2026-12-12T00:00:00Z','completed',3,0)",[(1,),(2,)])
        c.executemany("INSERT INTO vb2_people VALUES(?,?,'player',NULL,NULL)",[(i,"P"+str(i)) for i in range(1,14)])
        bindings=[("competition","c",1),("season","s",1),("team","a",1),("team","b",2),("match","m",1),("match","m2",2)]
        bindings += [("person","p"+str(i),i) for i in range(1,13)]
        bind_reviewed_batch(c,1,[dict(entity_type=k,external_id=e,canonical_id=i,source_url=URL,observed_at="2026-01-01T00:00:00Z") for k,e,i in bindings],
            reviewer="test",review_note="Synthetic only",reviewed_at="2026-01-02T00:00:00Z")
        c.executemany("INSERT INTO vb2_player_match_stats(match_id,person_id,team_id,source_id,evidence_url,observed_at,total_points) VALUES(1,?,1,1,?,?,10)",[(1,URL,SEEN),(13,URL,SEEN)])
        c.executemany("INSERT INTO vb6_team_stats(match_id,team_id,source_id,set_no,observed_at,evidence_url,total_points) VALUES(1,?,1,?,?,?,25)",[(1,0,SEEN,URL),(2,0,SEEN,URL),(1,1,SEEN,URL)])
        for tid in (1,2):
            snap=c.execute("INSERT INTO vb6_lineup_snapshots(match_id,team_id,source_id,set_no,observed_at,evidence_url) VALUES(1,?,1,1,?,?)",(tid,SEEN,URL)).lastrowid
            c.executemany("INSERT INTO vb6_lineup_players VALUES(?,?,'starter',?,NULL)",[(snap,(tid-1)*6+i,i) for i in range(1,7)])
        c.commit()
        c.execute("PRAGMA query_only=ON")
    def test_coverage(self):
        before=self.conn.total_changes
        r=build(self.conn,NOW,country="Italy")
        self.assertEqual(r["targetCompetitions"],250)
        self.assertEqual(r["storedMatches"],2)
        self.assertEqual(r["coverage"]["playerStats"]["percent"],50)
        self.assertEqual(r["coverage"]["pairedMatchTeamStats"]["available"],1)
        self.assertEqual(r["coverage"]["pairedSetTeamStats"]["available"],0)
        self.assertEqual(r["coverage"]["pairedLineups"]["available"],1)
        self.assertEqual(r["coverage"]["allSetLineups"]["available"],0)
        self.assertEqual(r["gaps"]["rejectedPlayerRows"],1)
        d=build(self.conn,NOW,match_id=1)["details"][0]
        self.assertEqual(len(d["players"]),1)
        self.assertEqual(d["players"][0]["total_points"],10)
        self.assertEqual(len(d["lineups"]),2)
        self.assertEqual(build(self.conn,NOW,source_id=99)["coverage"]["playerStats"]["available"],0)
        self.assertIsNone(r["verifiedSeasonCoveragePct"])
        self.assertEqual(self.conn.total_changes,before)
    def test_web(self):
        from volleyball_web_center_v3 import render
        from unittest.mock import patch
        from datetime import datetime
        with patch("volleyball_web_center_v3.datetime") as clock:
            clock.now.return_value=datetime.fromisoformat(NOW.replace("Z","+00:00"))
            html=render(self.conn,"/stats-inventory",{"match_id":"1"})
        self.assertIn("250 League Statistics &amp; Lineups",html)
        self.assertIn("pairedMatchTeamStats",html)
        self.assertIn("Player statistics",html)
        self.assertIn("P1",html)
    def test_missing(self):
        with sqlite3.connect(":memory:") as c:self.assertEqual(build(c,NOW)["state"],"schema_missing")
if __name__=="__main__":unittest.main()
