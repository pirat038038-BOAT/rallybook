import sqlite3
import unittest
from volleybox_database_v2 import initialize
from volleyball_profiles_v2 import player_profile, team_profile, team_results_summary

class ProfileTest(unittest.TestCase):
    def setUp(self):
        self.db=sqlite3.connect(":memory:")
        self.addCleanup(self.db.close)
        initialize(self.db)
        self.db.executescript("""
          INSERT INTO vb2_sources VALUES(1,'Synthetic','https://example.invalid','owned','Test only');
          INSERT INTO vb2_people VALUES(1,'Player One','player','TH','Setter');
          INSERT INTO vb2_people VALUES(2,'Coach Two','coach','TH',NULL);
          INSERT INTO vb2_teams VALUES(1,'Club A','TH','W','indoor','club');
          INSERT INTO vb2_teams VALUES(2,'Club B','JP','W','indoor','club');
          INSERT INTO vb2_competitions VALUES(1,'League','TH','W','indoor','national');
          INSERT INTO vb2_seasons VALUES(1,1,'2025/26');
          INSERT INTO vb2_seasons VALUES(2,1,'2026/27');
          INSERT INTO vb2_rosters VALUES(1,2,1,1,'2025-11-01');
          INSERT INTO vb2_rosters VALUES(2,1,1,1,'2026-11-01');
          INSERT INTO vb2_rosters VALUES(2,1,2,1,'2026-11-01');
          INSERT INTO vb2_transfers VALUES(1,1,2,1,'2026/27','2026-10-01','reported');
          INSERT INTO vb2_matches VALUES(1,2,1,2,'2026-12-08T10:00:00Z','completed',3,1);
          INSERT INTO vb2_matches VALUES(2,2,2,1,'2026-12-07T10:00:00Z','completed',3,2);
          INSERT INTO vb2_matches VALUES(3,2,1,2,'2026-12-06T10:00:00Z','completed',2,0);
          INSERT INTO vb2_matches VALUES(4,2,1,2,'2026-12-09T10:00:00Z','scheduled',NULL,NULL);
          INSERT INTO vb2_matches VALUES(5,1,1,2,'2026-01-08T10:00:00Z','completed',3,0);
          INSERT INTO vb2_rankings VALUES(1,1,1,'test','2026-12-01',4,100);
        """)
    def test_player_roster_not_appearance(self):
        p=player_profile(self.db,1,page_size=1)
        self.assertEqual(p["roster_history"]["total"],2)
        self.assertEqual(p["roster_history"]["rows"][0]["team"],"Club A")
        self.assertEqual(p["transfer_history"]["rows"][0]["status"],"reported")
        self.assertIsNone(p["individual_match_statistics"])
        self.assertFalse(p["appearance_evidence_available"])
        self.assertIsNone(player_profile(self.db,2))
        self.assertIsNone(player_profile(self.db,999))
    def test_team_profile(self):
        p=team_profile(self.db,1,season="2026/27")
        self.assertEqual(p["roster_history"]["total"],2)
        self.assertEqual(p["match_history"]["total"],4)
        self.assertEqual(p["ranking_history_all_seasons"]["rows"][0]["rank"],4)
        self.assertIsNone(team_profile(self.db,999))
    def test_summary(self):
        s=team_results_summary(self.db,1,"2026/27")
        self.assertEqual((s["completed"],s["classified"],s["wins"],s["losses"],s["unclassified"]),(3,2,1,1,1))
        self.assertEqual(s["win_rate_percent"],50)
        self.assertEqual(team_results_summary(self.db,2,"2026/27")["wins"],1)
        self.assertEqual(team_results_summary(self.db,1)["wins"],2)
        self.assertIsNone(team_results_summary(self.db,1,"2020/21")["win_rate_percent"])
    def test_validation(self):
        for invalid in (0,-1,True,"1"):
            with self.assertRaises(ValueError):
                player_profile(self.db,invalid)
        with self.assertRaises(ValueError):
            team_profile(self.db,1,page_size=201)

if __name__=="__main__":
    unittest.main()
