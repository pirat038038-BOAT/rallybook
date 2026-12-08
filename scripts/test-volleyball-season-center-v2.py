import sqlite3
import unittest
from volleybox_database_v2 import initialize
from volleyball_season_center_v2 import competition_profile, season_center, season_matches

class SeasonTest(unittest.TestCase):
    def setUp(self):
        self.db=sqlite3.connect(":memory:")
        self.addCleanup(self.db.close)
        initialize(self.db)
        self.db.executescript("""
          INSERT INTO vb2_teams VALUES(1,'A','TH','W','indoor','club');
          INSERT INTO vb2_teams VALUES(2,'B','JP','W','indoor','club');
          INSERT INTO vb2_teams VALUES(3,'C','TH','M','indoor','club');
          INSERT INTO vb2_competitions VALUES(1,'Test League','TH','W','indoor','national');
          INSERT INTO vb2_seasons VALUES(1,1,'2026/27');
          INSERT INTO vb2_seasons VALUES(2,1,'2025/26');
          INSERT INTO vb2_matches VALUES(1,1,1,2,'2026-12-07T18:00:00Z','completed',3,1);
          INSERT INTO vb2_matches VALUES(2,1,2,1,'2026-12-08T10:00:00Z','completed',3,2);
          INSERT INTO vb2_matches VALUES(3,1,1,2,'2026-12-09T10:00:00Z','scheduled',NULL,NULL);
          INSERT INTO vb2_matches VALUES(4,1,1,2,NULL,'completed',2,0);
          INSERT INTO vb2_matches VALUES(5,1,1,3,'2026-12-10T10:00:00Z','completed',3,0);
          INSERT INTO vb2_set_scores VALUES(1,1,25,20);
        """)
    def test_competition(self):
        p=competition_profile(self.db,1)
        self.assertEqual([s["matches"] for s in p["seasons"]],[5,0])
        self.assertIsNone(p["champions_verified"])
        self.assertIsNone(competition_profile(self.db,999))
    def test_observed_results(self):
        s=season_center(self.db,1)
        self.assertEqual((s["classified_completed"],s["unclassified_completed"],s["undated_matches"]),(2,2,1))
        self.assertEqual(s["participant_count"],3)
        a=s["observed_team_results"][0]
        self.assertEqual((a["played"],a["wins"],a["losses"],a["sets_for"],a["sets_against"]),(2,1,1,5,4))
        self.assertEqual(a["win_rate_percent"],50)
        self.assertIsNone(s["official_standings"])
        self.assertIsNone(s["champion"])
        self.assertEqual(s["daily_counts_bangkok"][0],{"date":"2026-12-08","matches":2,"completed":2})
        self.assertEqual(season_center(self.db,2)["participant_count"],0)
    def test_bangkok_filter(self):
        p=season_matches(self.db,1,"2026-12-08","2026-12-08","completed",page_size=1)
        self.assertEqual(p["total"],2)
        self.assertEqual(p["rows"][0]["id"],1)
        self.assertEqual(p["rows"][0]["sets"][0]["home_points"],25)
        self.assertEqual(season_matches(self.db,1,"2026-12-08","2026-12-08",page=2,page_size=1)["rows"][0]["id"],2)
        with self.assertRaises(ValueError):
            season_matches(self.db,1,"2026-12-09","2026-12-08")
        with self.assertRaises(ValueError):
            season_matches(self.db,1,status="bad")

if __name__=="__main__":
    unittest.main()
