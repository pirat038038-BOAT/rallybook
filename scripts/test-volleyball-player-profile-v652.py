"""V6.52 reviewed player season profile regression."""
import sqlite3
import unittest
from datetime import datetime
from unittest.mock import patch
from volleyball_player_stats_v6 import migrate
from volleyball_player_directory_v6 import migrate as profiles
from volleyball_source_integration_v2 import bind_reviewed_batch
from volleyball_player_profile_v652 import build,svg
NOW="2026-12-15T00:00:00Z"
URL="https://example.invalid/player"
class PlayerProfileTest(unittest.TestCase):
    def setUp(self):
        c=self.conn=sqlite3.connect(":memory:")
        self.addCleanup(c.close)
        migrate(c);profiles(c)
        c.execute("INSERT INTO vb2_sources VALUES(1,'Synthetic','https://example.invalid','owned','Test')")
        c.execute("INSERT INTO vb2_competitions VALUES(1,'SuperLega','Italy','M','indoor','1')")
        c.executemany("INSERT INTO vb2_seasons VALUES(?,1,?)",[(1,"2026/27"),(2,"2025/26")])
        c.executemany("INSERT INTO vb2_teams VALUES(?,?,?,?,?,?)",[(1,"A","Italy","M","indoor","club"),(2,"B","Italy","M","indoor","club")])
        c.executemany("INSERT INTO vb2_matches VALUES(?,?,?,?,?,?,?,?)",[(1,1,1,2,"2026-12-10T00:00:00Z","completed",3,0),(2,1,2,1,"2026-12-11T00:00:00Z","completed",3,1),(3,2,1,2,"2025-12-10T00:00:00Z","completed",3,0)])
        c.executemany("INSERT INTO vb2_people VALUES(?,?,'player',NULL,NULL)",[(1,"P1"),(2,"Roster only"),(3,"Unreviewed")])
        bind_reviewed_batch(c,1,[dict(entity_type=k,external_id=e,canonical_id=i,source_url=URL,observed_at="2025-01-01T00:00:00Z") for k,e,i in
            [("competition","c",1),("season","s",1),("season","old",2),("team","a",1),("team","b",2),("match","m1",1),("match","m2",2),("match","m3",3),("person","p1",1),("person","p2",2)]],reviewer="test",review_note="Synthetic only",reviewed_at="2025-01-02T00:00:00Z")
        c.executemany("INSERT INTO vb2_rosters(season_id,team_id,person_id,source_id,observed_at) VALUES(1,1,?,1,'2026-12-01T00:00:00Z')",[(1,),(2,),(3,)])
        c.executemany("INSERT INTO vb2_player_match_stats(match_id,person_id,team_id,source_id,evidence_url,observed_at,total_points) VALUES(?,1,1,1,?,?,?)",[(1,URL,"2026-12-10T12:00:00Z",12),(2,URL,"2026-12-11T12:00:00Z",None),(3,URL,"2025-12-10T12:00:00Z",90)])
        c.execute("UPDATE vb2_player_match_stats SET sets_played=3 WHERE match_id=2")
        c.execute("INSERT INTO vb6_player_profiles(person_id,source_id,observed_at,evidence_url,birth_date,height_cm) VALUES(1,1,'2026-12-01T00:00:00Z',?,'2000-12-20',190)",(URL,))
        c.commit();c.execute("PRAGMA query_only=ON")
    def report(self,**kw):
        return build(self.conn,NOW,league_key="VB_ITA_M_01",season_id=1,team_id=1,**kw)
    def test_profile(self):
        before=self.conn.total_changes
        r=self.report(person_id=1,source_id=1)
        self.assertEqual(r["targetCompetitions"],250)
        self.assertEqual(len(r["directory"]),2)
        self.assertEqual(r["profiles"][0]["age"],25)
        self.assertEqual(r["profiles"][0]["heightCm"],190)
        self.assertEqual(r["historyTotal"],2)
        self.assertEqual(len(r["forms"]),18)
        f=next(v for v in r["forms"] if v["window"]==5 and v["side"]=="overall")
        self.assertEqual(f["pointsAverage"],12)
        self.assertEqual(f["pointsSample"],1)
        self.assertEqual(svg(r["graph"]).count("<circle "),1)
        self.assertEqual(self.report(person_id=2,source_id=1)["historyTotal"],0)
        self.assertEqual(self.report(person_id=1)["historyTotal"],0)
        with self.assertRaises(ValueError):self.report(person_id=3)
        self.assertEqual(self.conn.total_changes,before)
    def test_web(self):
        from volleyball_web_center_v3 import render
        with patch("volleyball_web_center_v3.datetime") as clock:
            clock.now.return_value=datetime.fromisoformat(NOW.replace("Z","+00:00"))
            html=render(self.conn,"/player-profile",{"league_key":"VB_ITA_M_01","season_id":"1","team_id":"1","person_id":"1","source_id":"1"})
        self.assertIn("250 League Player Profile",html)
        self.assertIn("Player points history",html)
        self.assertIn("P1",html)
        self.assertNotIn("Unreviewed",html)
if __name__=="__main__":unittest.main()
