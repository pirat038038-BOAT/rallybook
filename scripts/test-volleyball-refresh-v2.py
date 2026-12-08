import sqlite3
import unittest
from volleyball_refresh_v2 import migrate, refresh
from volleyball_source_integration_v2 import bind_reviewed_batch

NOW="2026-12-08T12:00:00Z"
def result(external="m1",home=3,away=1):
    return dict(external_id=external,home_external_id="h",away_external_id="a",
        home_sets=home,away_sets=away,observed_at="2026-12-08T11:00:00Z",
        evidence_url="https://example.invalid/result")
class RefreshTest(unittest.TestCase):
    def setUp(self):
        self.db=sqlite3.connect(":memory:")
        self.addCleanup(self.db.close)
        migrate(self.db)
        migrate(self.db)
        self.db.executescript("""
          INSERT INTO vb2_sources VALUES(1,'Primary','https://example.invalid','owned','Test');
          INSERT INTO vb2_sources VALUES(2,'Backup','https://example.invalid','licensed','Test');
          INSERT INTO vb2_sources VALUES(3,'Display','https://example.invalid','display_only','No storage');
          INSERT INTO vb2_teams VALUES(1,'Home','TH','W','indoor','club');
          INSERT INTO vb2_teams VALUES(2,'Away','JP','W','indoor','club');
          INSERT INTO vb2_competitions VALUES(1,'League','TH','W','indoor','national');
          INSERT INTO vb2_seasons VALUES(1,1,'2026/27');
          INSERT INTO vb2_matches VALUES(1,1,1,2,'2026-12-08T09:00:00Z','scheduled',NULL,NULL);
          INSERT INTO vb2_matches VALUES(2,1,1,2,'2026-12-08T09:30:00Z','completed',3,2);
          INSERT INTO vb2_matches VALUES(3,1,1,2,'2026-12-08T10:00:00Z','scheduled',NULL,NULL);
          INSERT INTO vb2_set_scores VALUES(2,1,25,20);
        """)
        for sid in (1,2):
            rows=[dict(entity_type=k,external_id=e,canonical_id=i,
                source_url="https://example.invalid/identity",observed_at="2026-12-07T00:00:00Z")
                for k,e,i in (("match","m1",1),("match","m2",2),("team","h",1),("team","a",2))]
            bind_reviewed_batch(self.db,sid,rows,reviewer="Test",review_note="Synthetic identities",reviewed_at=NOW)
    def test_failover_preserves_prior_rows(self):
        def forbidden():
            self.fail("Unauthorized source must not be called")
        x=refresh(self.db,[(3,forbidden),(1,lambda:[]),(2,lambda:[result()])],NOW)
        self.assertEqual(x["source_id"],2)
        self.assertEqual([r["outcome"] for r in x["attempts"]],["not_authorized","failed","success"])
        self.assertEqual(self.db.execute("SELECT status,home_sets,away_sets FROM vb2_matches WHERE id=1").fetchone(),("completed",3,1))
        self.assertEqual(self.db.execute("SELECT status FROM vb2_matches WHERE id=3").fetchone()[0],"scheduled")
        self.assertEqual(self.db.execute("SELECT count(*) FROM vb2_set_scores").fetchone()[0],1)
        x=refresh(self.db,[(1,forbidden),(2,lambda:[result()])],"2026-12-08T12:05:00Z")
        self.assertEqual(x["attempts"][0]["outcome"],"cooldown")
        self.assertEqual(x["attempts"][1]["retained"],1)
    def test_conflict_rolls_back_whole_batch(self):
        x=refresh(self.db,[(1,lambda:[result(),result("m2",1,3)])],NOW)
        self.assertEqual(x["outcome"],"no_update")
        self.assertEqual(self.db.execute("SELECT status FROM vb2_matches WHERE id=1").fetchone()[0],"scheduled")
        self.assertEqual(self.db.execute("SELECT home_sets,away_sets FROM vb2_matches WHERE id=2").fetchone(),(3,2))
        self.assertEqual(self.db.execute("SELECT count(*) FROM vb2_result_observations").fetchone()[0],0)
        x=refresh(self.db,[(1,lambda:[result()])],"2026-12-08T12:16:00Z")
        self.assertEqual(x["outcome"],"success")
        self.assertEqual(self.db.execute("SELECT consecutive_failures FROM vb2_refresh_health WHERE source_id=1").fetchone()[0],0)
    def test_unreviewed_and_reversed_orientation(self):
        x=refresh(self.db,[(1,lambda:[result("unknown")]),(2,lambda:[{**result(),"home_external_id":"a","away_external_id":"h"}])],NOW)
        self.assertEqual(x["outcome"],"no_update")
        self.assertEqual(self.db.execute("SELECT count(*) FROM vb2_result_observations").fetchone()[0],0)
    def test_scope_conflict_no_result_written(self):
        self.db.execute("UPDATE vb2_teams SET gender='M' WHERE id=2")
        self.db.commit()
        x=refresh(self.db,[(1,lambda:[result()])],NOW)
        self.assertEqual(x["outcome"],"no_update")
        self.assertEqual(self.db.execute("SELECT status FROM vb2_matches WHERE id=1").fetchone()[0],"scheduled")
        self.assertEqual(self.db.execute("SELECT count(*) FROM vb2_result_observations").fetchone()[0],0)
        self.db.execute("UPDATE vb2_teams SET gender='W',discipline='beach' WHERE id=2")
        self.db.commit()
        x=refresh(self.db,[(2,lambda:[result()])],NOW)
        self.assertEqual(x["outcome"],"no_update")
        self.assertEqual(self.db.execute("SELECT count(*) FROM vb2_result_observations").fetchone()[0],0)

    def test_oversized_generator_bounded(self):
        consumed=[]
        def fetch():
            for n in range(6000):
                consumed.append(n)
                yield result()
        x=refresh(self.db,[(1,fetch)],NOW)
        self.assertEqual(x["outcome"],"no_update")
        self.assertEqual(len(consumed),5001)
        self.assertEqual(self.db.execute("SELECT count(*) FROM vb2_result_observations").fetchone()[0],0)

if __name__=="__main__":
    unittest.main()
