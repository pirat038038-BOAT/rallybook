import sqlite3
import unittest
from volleyball_player_statistics_v2 import migrate, import_appearance, player_statistics

class StatisticsTest(unittest.TestCase):
    def setUp(self):
        self.db=sqlite3.connect(":memory:")
        self.addCleanup(self.db.close)
        migrate(self.db)
        migrate(self.db)
        self.db.executescript("""
          INSERT INTO vb2_sources VALUES(1,'Test','https://example.invalid','owned','Synthetic only');
          INSERT INTO vb2_sources VALUES(2,'Display','https://example.invalid','display_only','No retention');
          INSERT INTO vb2_people VALUES(1,'Player','player','TH','Setter');
          INSERT INTO vb2_people VALUES(2,'Coach','coach','TH',NULL);
          INSERT INTO vb2_teams VALUES(1,'A','TH','W','indoor','club');
          INSERT INTO vb2_teams VALUES(2,'B','JP','W','indoor','club');
          INSERT INTO vb2_teams VALUES(3,'C','TH','W','indoor','club');
          INSERT INTO vb2_competitions VALUES(1,'Test League','TH','W','indoor','national');
          INSERT INTO vb2_seasons VALUES(1,1,'2026/27');
          INSERT INTO vb2_matches VALUES(1,1,1,2,'2026-12-07T10:00:00Z','completed',3,1);
          INSERT INTO vb2_matches VALUES(2,1,1,2,'2026-12-08T10:00:00Z','completed',3,2);
          INSERT INTO vb2_matches VALUES(3,1,1,2,'2026-12-09T10:00:00Z','scheduled',NULL,NULL);
        """)
    def put(self,match_id=1,metrics=None,**changes):
        args=dict(match_id=match_id,person_id=1,team_id=1,source_id=1,
                  evidence_url="https://example.invalid/stats",observed_at="2026-12-10T00:00:00Z",
                  appearance_confirmed=True,metrics=metrics if metrics is not None else {})
        args.update(changes)
        return import_appearance(self.db,**args)
    def test_partial_metrics_and_paired_denominators(self):
        self.put(metrics=dict(sets_played=4,total_points=15,attack_points=10,block_points=3,
                             serve_aces=2,attack_errors=2,attack_attempts=20,
                             reception_positive=8,reception_attempts=10))
        self.put(2,dict(sets_played=5,attack_attempts=30))
        s=player_statistics(self.db,1,1,1)
        self.assertEqual(s["observed_appearances"],2)
        self.assertEqual(s["metrics"]["total_points"],{"sum":15,"observed_matches":1})
        self.assertEqual(s["points_per_set"],3.75)
        self.assertEqual(s["attack_efficiency"],{"percent":40.0,"paired_matches":1,"attempts":20})
        self.assertEqual(s["positive_reception_rate"]["percent"],80)
        self.assertIsNone(s["coverage_percent"])
        self.assertIsNone(player_statistics(self.db,1,2)["points_per_set"])
    def test_import_guards(self):
        self.put(metrics={"total_points":0})
        self.put(metrics={"total_points":0})
        for changes in (dict(appearance_confirmed=False),dict(team_id=3),dict(person_id=2),
                        dict(match_id=3),dict(metrics={"sets_played":5}),
                        dict(metrics={"attack_points":5,"attack_attempts":4}),
                        dict(metrics={"reception_positive":2,"reception_attempts":1}),
                        dict(metrics={"total_points":2})):
            with self.assertRaises(ValueError):
                self.put(**changes)
        with self.assertRaises(PermissionError):
            self.put(source_id=2)
        s=player_statistics(self.db,1,1)
        self.assertEqual(s["observed_appearances"],1)
        self.assertEqual(s["metrics"]["total_points"]["sum"],0)
        self.assertIsNone(s["metrics"]["attack_points"]["sum"])

if __name__=="__main__":
    unittest.main()
