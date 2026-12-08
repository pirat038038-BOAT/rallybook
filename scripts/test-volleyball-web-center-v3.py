import sqlite3
import unittest
from volleyball_refresh_v2 import migrate
from volleyball_ranking_center_v2 import migrate as migrate_rank
from volleyball_player_statistics_v2 import migrate as migrate_stats
from volleyball_web_center_v3 import render

class WebCenterTest(unittest.TestCase):
    def setUp(self):
        self.db=sqlite3.connect(":memory:")
        self.addCleanup(self.db.close)
        migrate(self.db)
        migrate_rank(self.db)
        migrate_stats(self.db)
        self.db.executescript("""
          INSERT INTO vb2_teams VALUES(1,'<script>alert(1)</script>','TH','W','indoor','club');
          INSERT INTO vb2_teams VALUES(2,'Team B','JP','W','indoor','club');
          INSERT INTO vb2_people VALUES(1,'Player A','player','TH','Setter');
          INSERT INTO vb2_competitions VALUES(1,'League','TH','W','indoor','national');
          INSERT INTO vb2_seasons VALUES(1,1,'2026/27');
          INSERT INTO vb2_matches VALUES(1,1,1,2,'2026-12-08T09:00:00Z','completed',3,0);
        """)
        self.db.execute("PRAGMA query_only=ON")
    def test_all_views(self):
        self.assertIn("V3.0",render(self.db,"/",{}))
        for entity in ("teams","people","competitions","seasons","matches","transfers","rankings","ranking-center","quality"):
            with self.subTest(entity=entity):
                self.assertIn("<!doctype html>",render(self.db,"/browse",{"entity":entity}))
    def test_escape_and_filter(self):
        h=render(self.db,"/browse",{"entity":"teams","q":"<script>"})
        self.assertIn("&lt;script&gt;",h)
        self.assertNotIn("<script>",h)
        self.assertIn("1 records",h)
        self.assertNotIn("Team B",h)
        with self.assertRaises(ValueError):
            render(self.db,"/browse",{"entity":"matches","team_id":"1 OR 1=1"})
    def test_details(self):
        for kind in ("team","player","competition","season","match"):
            self.assertIn("<!doctype html>",render(self.db,"/detail",{"kind":kind,"id":"1"}))
        self.assertIsNone(render(self.db,"/detail",{"kind":"match","id":"999"}))
        self.assertIsNone(render(self.db,"/not-found",{}))

if __name__=="__main__":
    unittest.main()
