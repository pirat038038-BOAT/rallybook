import importlib.util
from pathlib import Path
import sqlite3
import unittest
from unittest.mock import patch, MagicMock

spec = importlib.util.spec_from_file_location("vb2", Path(__file__).with_name("volleybox_database_v2.py"))
vb = importlib.util.module_from_spec(spec)
spec.loader.exec_module(vb)

class DatabaseTest(unittest.TestCase):
    def test_additive_and_repeatable(self):
        with sqlite3.connect(":memory:") as db:
            db.execute("CREATE TABLE existing (value TEXT)")
            db.execute("INSERT INTO existing VALUES ('keep')")
            db.commit()
            vb.initialize(db)
            vb.initialize(db)
            self.assertEqual(db.execute("SELECT value FROM existing").fetchone(), ("keep",))
            self.assertEqual(db.execute("PRAGMA foreign_keys").fetchone(), (1,))
            self.assertEqual(db.execute("SELECT count(*) FROM vb2_matches").fetchone(), (0,))
            with self.assertRaises(sqlite3.IntegrityError):
                db.execute("INSERT INTO vb2_set_scores VALUES (999, 1, 25, 20)")

class TransferTest(unittest.TestCase):
    @patch.object(vb, "urlopen")
    def test_preview_validates_and_caches(self, opener):
        response = opener.return_value.__enter__.return_value
        response.status = 200
        response.headers.get_content_type.return_value = "application/json"
        response.read.return_value = b'[{"synthetic":true}]'
        p = vb.TransferPreview()
        self.assertEqual(p.fetch("W", 5, (42,)), [{"synthetic": True}])
        self.assertEqual(p.fetch("W", 5, (42,)), [{"synthetic": True}])
        opener.assert_called_once()
        self.assertIn("gender=W", opener.call_args.args[0].full_url)
        self.assertIn("leagues=42", opener.call_args.args[0].full_url)
        with self.assertRaises(ValueError):
            p.fetch("W", 21)
        with self.assertRaises(ValueError):
            p.fetch("X")

    @patch.object(vb, "urlopen")
    def test_rejects_html(self, opener):
        response = opener.return_value.__enter__.return_value
        response.status = 200
        response.headers.get_content_type.return_value = "text/html"
        with self.assertRaises(ValueError):
            vb.TransferPreview().fetch("M")

if __name__ == "__main__":
    unittest.main()
