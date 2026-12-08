import sqlite3
import unittest
from volleyball_refresh_v2 import migrate
from volleyball_quality_v2 import quality_report

NOW="2026-12-08T12:00:00Z"
class QualityTest(unittest.TestCase):
    def setUp(self):
        self.db=sqlite3.connect(":memory:")
        self.addCleanup(self.db.close)
        migrate(self.db)
        self.db.executescript("""
          INSERT INTO vb2_sources VALUES(1,'Fresh','https://example.invalid','owned','Test');
          INSERT INTO vb2_sources VALUES(2,'Stale','https://example.invalid','owned','Test');
          INSERT INTO vb2_sources VALUES(3,'Display','https://example.invalid','display_only','Test');
          INSERT INTO vb2_sources VALUES(4,'Never','https://example.invalid','licensed','Test');
          INSERT INTO vb2_refresh_health VALUES(1,'2026-12-08T11:00:00Z','2026-12-08T11:00:00Z',0,NULL,'success');
          INSERT INTO vb2_refresh_health VALUES(2,'2026-12-08T11:00:00Z','2026-12-08T08:00:00Z',1,NULL,'failed');
          INSERT INTO vb2_teams VALUES(1,'A','TH','W','indoor','club');
          INSERT INTO vb2_teams VALUES(2,'B','JP','W','indoor','club');
          INSERT INTO vb2_competitions VALUES(1,'League','TH','W','indoor','national');
          INSERT INTO vb2_seasons VALUES(1,1,'2026/27');
          INSERT INTO vb2_matches VALUES(1,1,1,2,'2026-12-08T09:00:00Z','completed',3,0);
          INSERT INTO vb2_matches VALUES(2,1,1,2,'2026-12-08T09:30:00Z','completed',3,0);
          INSERT INTO vb2_matches VALUES(3,1,1,2,NULL,'completed',2,0);
          INSERT INTO vb2_matches VALUES(4,1,1,2,'2026-12-09T09:00:00Z','scheduled',NULL,NULL);
          INSERT INTO vb2_set_scores VALUES(1,1,25,20);
          INSERT INTO vb2_set_scores VALUES(1,2,27,25);
          INSERT INTO vb2_set_scores VALUES(1,3,25,23);
          INSERT INTO vb2_set_scores VALUES(2,1,26,20);
          INSERT INTO vb2_set_scores VALUES(2,2,25,20);
          INSERT INTO vb2_set_scores VALUES(2,3,25,20);
        """)
    def test_metrics_and_issues(self):
        report=quality_report(self.db,NOW)
        t=report["totals"]
        self.assertEqual(t["matches"],4)
        self.assertEqual(t["date_completeness_percent"],75)
        self.assertEqual(t["regulation_result_percent"],66.67)
        self.assertEqual(t["complete_set_percent"],33.33)
        self.assertEqual(report["issue_count"],3)
        self.assertIsNone(report["global_coverage_percent"])
        self.assertEqual(report["groups"][0]["season"],"2026/27")
        self.assertEqual(self.db.execute("SELECT count(*) FROM vb2_matches").fetchone()[0],4)
    def test_source_health(self):
        r=quality_report(self.db,NOW)
        states={s["name"]:s["health_state"] for s in r["sources"]}
        self.assertEqual(states,{"Fresh":"fresh","Stale":"stale","Display":"display_only","Never":"never_successful"})
        with self.assertRaises(ValueError):
            quality_report(self.db,NOW,0)
    def test_empty(self):
        with sqlite3.connect(":memory:") as db:
            migrate(db)
            r=quality_report(db,NOW)
            self.assertIsNone(r["totals"]["complete_set_percent"])
            self.assertEqual(r["issue_count"],0)
if __name__=="__main__":
    unittest.main()
