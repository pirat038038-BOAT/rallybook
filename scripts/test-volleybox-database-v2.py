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

    @patch.object(vb, "urlopen")
    def test_access_denial_stops_repeated_requests(self, opener):
        for code in (301, 403, 429):
            opener.reset_mock()
            opener.side_effect = vb.HTTPError(vb.SOURCE, code, "blocked", None, None)
            p = vb.TransferPreview()
            with self.assertRaises(vb.HTTPError):
                p.fetch("M")
            with self.assertRaisesRegex(ValueError, "temporarily deferred"):
                p.fetch("W")
            opener.assert_called_once()

    def test_no_redirect(self):
        self.assertIsNone(vb.NoRedirect().redirect_request(None, None, 302, "", {}, "https://example.com"))

    def test_retry_after(self):
        self.assertEqual(vb.access_cooldown(None), 300)
        self.assertEqual(vb.access_cooldown({"Retry-After":"30"}), 300)
        self.assertEqual(vb.access_cooldown({"Retry-After":"900"}), 900)
        self.assertEqual(vb.access_cooldown({"Retry-After":"Thu, 01 Jan 1970 00:15:00 GMT"}, 0), 900)
        self.assertEqual(vb.access_cooldown({"Retry-After":"invalid"}), 300)

    @patch.object(vb.time, "monotonic", return_value=100)
    @patch.object(vb, "urlopen")
    def test_health_after_rate_limit(self, opener, clock):
        p = vb.TransferPreview()
        self.assertEqual(p.health()["status"], "available_to_try")
        opener.side_effect = vb.HTTPError(vb.SOURCE, 429, "blocked", {"Retry-After":"900"}, None)
        with self.assertRaises(vb.HTTPError):
            p.fetch("W")
        self.assertEqual(p.health()["retryAfterSeconds"], 900)
        self.assertEqual(p.health()["lastAccessErrorCode"], 429)
        clock.return_value = 1001
        self.assertEqual(p.health()["status"], "available_to_try")

if __name__ == "__main__":
    unittest.main()
