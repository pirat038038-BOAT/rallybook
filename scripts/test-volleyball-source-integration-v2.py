import sqlite3
import unittest
from volleyball_source_integration_v2 import migrate,bind_reviewed_batch,resolve,source_inventory

def record(external,canonical=1,kind="team"):
    return {"entity_type":kind,"external_id":external,"canonical_id":canonical,
            "source_url":"https://example.invalid/record","observed_at":"2026-12-07T00:00:00Z"}

class IntegrationTest(unittest.TestCase):
    def setUp(self):
        self.db=sqlite3.connect(":memory:")
        self.addCleanup(self.db.close)
        migrate(self.db)
        migrate(self.db)
        self.db.executescript("""
          INSERT INTO vb2_sources VALUES(1,'A','https://example.invalid','owned','Test only');
          INSERT INTO vb2_sources VALUES(2,'B','https://example.invalid','licensed','Test only');
          INSERT INTO vb2_sources VALUES(3,'C','https://example.invalid','display_only','No retention');
          INSERT INTO vb2_teams VALUES(1,'Same name','TH','W','indoor','club');
          INSERT INTO vb2_teams VALUES(2,'Same name','TH','M','indoor','club');
        """)
    def bind(self,source,records):
        return bind_reviewed_batch(self.db,source,records,reviewer="Test reviewer",
            review_note="Synthetic identity",reviewed_at="2026-12-08T00:00:00Z")
    def test_multiple_sources_and_retry(self):
        self.assertEqual(self.bind(1,[record("abc")]),{"reviewed":1,"unchanged":0})
        self.assertEqual(self.bind(1,[record("abc")]),{"reviewed":0,"unchanged":1})
        self.bind(2,[record("xyz")])
        self.assertEqual(resolve(self.db,1,"team","abc"),1)
        self.assertEqual(resolve(self.db,2,"team","xyz"),1)
        self.assertIsNone(resolve(self.db,1,"team","xyz"))
        self.assertEqual(source_inventory(self.db)[0]["reviewed_bindings"],1)
        self.assertEqual(source_inventory(self.db)[2]["bindings"],0)
    def test_atomic_conflict(self):
        self.bind(1,[record("abc")])
        with self.assertRaises(ValueError):
            self.bind(1,[record("new"),record("abc",2)])
        self.assertIsNone(resolve(self.db,1,"team","new"))
        self.assertEqual(resolve(self.db,1,"team","abc"),1)
    def test_rights_and_validation(self):
        with self.assertRaises(PermissionError):
            self.bind(3,[record("x")])
        for rows in ([record("x",99)],[record("x"),record("x")],[record("x",1,"other")]):
            with self.assertRaises(ValueError):
                self.bind(1,rows)
        self.bind(1,[record("x")])
        self.db.execute("UPDATE vb2_sources SET import_permission='display_only' WHERE id=1")
        with self.assertRaises(PermissionError):
            resolve(self.db,1,"team","x")
    def test_unreviewed_legacy_not_resolved(self):
        self.db.execute("INSERT INTO vb2_source_records VALUES(1,'team','legacy',1,'https://example.invalid/record','2026-12-07T00:00:00Z')")
        self.assertIsNone(resolve(self.db,1,"team","legacy"))
        self.bind(1,[record("legacy")])
        self.assertEqual(resolve(self.db,1,"team","legacy"),1)

if __name__=="__main__":
    unittest.main()
