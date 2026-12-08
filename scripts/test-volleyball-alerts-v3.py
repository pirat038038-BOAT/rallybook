import sqlite3
import unittest
from volleyball_alerts_v3 import migrate,evaluate,alerts

class AlertTest(unittest.TestCase):
    def setUp(self):
        self.db=sqlite3.connect(":memory:")
        self.addCleanup(self.db.close)
        migrate(self.db)
        migrate(self.db)
        self.db.executescript("""
          INSERT INTO vb2_sources VALUES(1,'Primary','https://example.invalid','owned','Synthetic');
          INSERT INTO vb2_sources VALUES(2,'Display','https://example.invalid','display_only','Synthetic');
          INSERT INTO vb2_teams VALUES(1,'A','TH','W','indoor','club');
          INSERT INTO vb2_teams VALUES(2,'B','JP','W','indoor','club');
          INSERT INTO vb2_competitions VALUES(1,'League','TH','W','indoor','national');
          INSERT INTO vb2_seasons VALUES(1,1,'2026/27');
          INSERT INTO vb2_matches VALUES(1,1,1,2,'2026-12-08T08:00:00Z','completed',3,0);
          INSERT INTO vb2_matches VALUES(2,1,1,2,'2026-12-09T08:00:00Z','scheduled',NULL,NULL);
        """)
    def run_at(self,hour,**kw):
        return evaluate(self.db,f"2026-12-08T{hour:02d}:00:00Z",**kw)
    def test_lifecycle(self):
        self.assertEqual(self.run_at(10,backup_state="failed")["active"],3)
        self.assertEqual(self.run_at(11)["new_or_reopened"],0)
        a={r["alert_key"]:r for r in alerts(self.db)["rows"]}
        self.assertEqual(a["source:1"]["occurrences"],2)
        self.assertEqual(a["backup"]["occurrences"],1)
        self.db.executescript("""
          INSERT INTO vb2_refresh_health VALUES(1,'2026-12-08T11:30:00Z','2026-12-08T11:30:00Z',0,NULL,'success');
          INSERT INTO vb2_set_scores VALUES(1,1,25,20);
          INSERT INTO vb2_set_scores VALUES(1,2,25,20);
          INSERT INTO vb2_set_scores VALUES(1,3,25,20);
        """)
        self.assertEqual(self.run_at(12,backup_state="verified")["resolved"],3)
        self.assertEqual(alerts(self.db)["total"],0)
        self.assertEqual(alerts(self.db,False)["total"],3)
        self.assertEqual(self.run_at(15)["new_or_reopened"],1)
    def test_drop_baseline_and_clock(self):
        self.run_at(10)
        self.db.execute("DELETE FROM vb2_matches WHERE id=2")
        self.db.commit()
        self.run_at(11)
        self.run_at(12)
        a={r["alert_key"]:r for r in alerts(self.db)["rows"]}
        self.assertEqual(a["match_drop"]["occurrences"],2)
        with self.assertRaises(ValueError):
            self.run_at(12)
        self.assertEqual(self.db.execute("SELECT count(*) FROM vb2_alert_runs").fetchone()[0],3)
        self.db.execute("INSERT INTO vb2_matches VALUES(2,1,1,2,'2026-12-09T08:00:00Z','scheduled',NULL,NULL)")
        self.db.commit()
        self.run_at(13)
        self.assertNotIn("match_drop",{r["alert_key"] for r in alerts(self.db)["rows"]})
    def test_thresholds(self):
        with self.assertRaises(ValueError):
            self.run_at(10,drop_percent=0)
        with self.assertRaises(ValueError):
            self.run_at(10,backup_state="unknown")
        self.assertEqual(self.run_at(10,minimum_set_percent=0)["active"],1)
if __name__=="__main__":
    unittest.main()
