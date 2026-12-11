import tempfile
import unittest
import sqlite3
from workspace_db import Store, KEYS, Conflict
class WorkspaceTest(unittest.TestCase):
    def test_revision_and_integrity(self):
        with tempfile.TemporaryDirectory() as d:
            s=Store(d)
            empty=dict.fromkeys(KEYS)
            self.assertEqual(s.latest()["revision"],0)
            first=s.save(empty,0)
            self.assertEqual(Store(d).latest()["stores"],empty)
            with self.assertRaises(Conflict): s.save(empty,0)
            with self.assertRaises(ValueError): s.save({"other":None},1)
            for i in range(1,12): s.save(empty,i)
            with sqlite3.connect(s.path) as con:
                self.assertEqual(con.execute("SELECT COUNT(*) FROM snapshots").fetchone()[0],10)
                con.execute("UPDATE snapshots SET sha256='bad' WHERE revision=12")
            with self.assertRaises(ValueError): s.latest()
if __name__=="__main__":
    unittest.main()
