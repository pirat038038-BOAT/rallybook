import sqlite3
import unittest
from volleyball_ranking_center_v2 import migrate, import_snapshot, leaderboard, history, list_series

URL="https://example.invalid/ranking"
def entry(entity,rank,points=None):
    return {"entity_id":entity,"rank":rank,"points":points}

class RankingTest(unittest.TestCase):
    def setUp(self):
        self.db=sqlite3.connect(":memory:")
        self.addCleanup(self.db.close)
        migrate(self.db)
        migrate(self.db)
        self.db.executescript("""
          INSERT INTO vb2_sources VALUES(1,'Synthetic','https://example.invalid','owned','Synthetic fixture only');
          INSERT INTO vb2_sources VALUES(2,'Display','https://example.invalid','display_only','No retention');
          INSERT INTO vb2_teams VALUES(1,'A','TH','W','indoor','national');
          INSERT INTO vb2_teams VALUES(2,'B','JP','W','indoor','national');
          INSERT INTO vb2_teams VALUES(3,'C','TH','M','indoor','national');
          INSERT INTO vb2_people VALUES(1,'Player','player','TH','Setter');
          INSERT INTO vb2_people VALUES(2,'Coach','coach','TH',NULL);
          INSERT INTO vb2_rank_series VALUES(1,1,'women-national','Women national','team','W','indoor','national');
          INSERT INTO vb2_rank_series VALUES(2,2,'display-only','Display only','team','W','indoor','national');
          INSERT INTO vb2_rank_series VALUES(3,1,'women-player','Women player','player','W','indoor','none');
        """)
    def put(self,day,entries,series=1):
        return import_snapshot(self.db,series,day,URL,entries)
    def test_history_and_rank_change(self):
        self.put("2026-11-01",[entry(1,2,80),entry(2,1,90)])
        self.put("2026-11-08",[entry(1,1,100),entry(2,2,90)])
        self.put("2026-12-01",[entry(2,1,95)])
        b=leaderboard(self.db,1,"2026-11-30",page_size=1)
        self.assertEqual(b["total"],2)
        self.assertEqual(b["rows"][0]["rank_change"],1)
        self.assertEqual(b["previous_as_of"],"2026-11-01")
        self.assertEqual(leaderboard(self.db,1)["snapshot"]["as_of"],"2026-12-01")
        self.assertEqual([r["rank"] for r in history(self.db,1,1,"monthly")],[1,None])
        self.assertEqual(len(history(self.db,1,1,"weekly")),3)
        self.assertEqual(list_series(self.db)[0]["title"],"Display only")
    def test_guarded_import_and_retry(self):
        rows=[entry(1,1,20)]
        first=self.put("2026-12-01",rows)
        self.assertEqual(first,self.put("2026-12-01",rows))
        with self.assertRaises(ValueError):
            self.put("2026-12-01",[entry(1,2,20)])
        with self.assertRaises(PermissionError):
            self.put("2026-12-02",rows,2)
        for bad in ([entry(1,1),entry(1,2)],[entry(3,1)],[entry(1,0)],[entry(1,1,float("nan"))],[]):
            with self.assertRaises(ValueError):
                self.put("2026-12-02",bad)
        self.assertEqual(self.db.execute("SELECT count(*) FROM vb2_rank_snapshots").fetchone()[0],1)
        self.assertEqual(leaderboard(self.db,1)["rows"][0]["rank"],1)
    def test_player_scope_and_missing(self):
        self.put("2026-12-01",[entry(1,5)],3)
        with self.assertRaises(ValueError):
            self.put("2026-12-02",[entry(2,1)],3)
        self.assertEqual(leaderboard(self.db,3)["rows"][0]["name"],"Player")
        self.assertIsNone(leaderboard(self.db,3,"2025-01-01")["snapshot"])
        with self.assertRaises(ValueError):
            history(self.db,3,1,date_from="2026-12-02",date_to="2026-12-01")

if __name__=="__main__":
    unittest.main()
