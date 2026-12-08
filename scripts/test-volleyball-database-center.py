import sqlite3
import unittest
from volleyball_database_center import search, match_detail, inventory
from volleybox_database_v2 import initialize

class CenterTest(unittest.TestCase):
    def setUp(self):
        self.db = sqlite3.connect(":memory:")
        self.addCleanup(self.db.close)
        initialize(self.db)
        self.db.executescript("""
          INSERT INTO vb2_teams VALUES(1,'ทีมหนึ่ง','TH','W','indoor','club');
          INSERT INTO vb2_teams VALUES(2,'Équipe B','FR','W','indoor','club');
          INSERT INTO vb2_teams VALUES(3,'Team 100%','TH','M','indoor','club');
          INSERT INTO vb2_competitions VALUES(1,'Test League','TH','W','indoor','national');
          INSERT INTO vb2_seasons VALUES(1,1,'2026/27');
          INSERT INTO vb2_matches VALUES(1,1,1,2,'2026-12-08T10:00:00Z','completed',3,0);
          INSERT INTO vb2_set_scores VALUES(1,3,25,19);
          INSERT INTO vb2_set_scores VALUES(1,1,25,20);
          INSERT INTO vb2_set_scores VALUES(1,2,25,22);
        """)
    def test_unicode_and_literal_search(self):
        self.assertEqual(search(self.db,"teams","équipe")["total"],1)
        self.assertEqual(search(self.db,"teams","ทีม")["total"],1)
        self.assertEqual(search(self.db,"teams","%")["total"],1)
        self.assertEqual(search(self.db,"teams","' OR 1=1 --")["total"],0)
    def test_filter_and_pagination(self):
        first=search(self.db,"teams",filters={"gender":"W"},page_size=1)
        second=search(self.db,"teams",filters={"gender":"W"},page_size=1,page=2)
        self.assertEqual(first["total"],2)
        self.assertNotEqual(first["rows"][0]["id"],second["rows"][0]["id"])
        self.assertEqual(search(self.db,"matches",filters={"team_id":2,"date_from":"2026-12-08","date_to":"2026-12-08","status":"completed"})["total"],1)
        self.assertEqual(search(self.db,"matches",filters={"date_to":"2026-12-07"})["total"],0)
        with self.assertRaises(ValueError):
            search(self.db,"matches",filters={"date_from":"2026-12-09","date_to":"2026-12-08"})
        with self.assertRaises(ValueError):
            search(self.db,"teams",filters={"bad_sql":"x"})
    def test_detail_and_inventory(self):
        self.assertEqual([x["set_no"] for x in match_detail(self.db,1)["sets"]],[1,2,3])
        self.assertIsNone(match_detail(self.db,2))
        data=inventory(self.db)
        self.assertEqual(data["completed_matches"],1)
        self.assertEqual(data["completed_with_any_set_scores"],1)
        self.assertIsNone(data["coverage_percent"])
    def test_all_views(self):
        for entity in ("teams","people","competitions","seasons","matches","transfers","rankings"):
            with self.subTest(entity=entity):
                self.assertIn("rows",search(self.db,entity))

if __name__ == "__main__":
    unittest.main()
