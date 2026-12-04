import os
import sqlite3
import tempfile
import unittest
from pathlib import Path
from protection_backend.store import ProtectionStore
from protection_backend.backup import backup_database, restore_database

class BackupTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name)
        self.source=self.root/"source.sqlite3"
        self.target=self.root/"backup.sqlite3"
        self.store=ProtectionStore(self.source)

    def test_snapshot_data_and_isolation(self):
        self.store.write_notes("a","journal","private example",0)
        end=self.store.pause("a",24)
        self.assertEqual(backup_database(self.source,self.target),self.target)
        self.store.write_notes("a","journal","new value",1)
        copy=ProtectionStore(self.target)
        self.assertEqual(copy.read_notes("a","journal")["text"],"private example")
        self.assertEqual(copy.read_notes("b","journal")["text"],"")
        self.assertEqual(copy.status("a")["until_epoch"],end)

    def test_existing_backup_not_overwritten(self):
        self.target.write_bytes(b"existing")
        with self.assertRaises(FileExistsError):
            backup_database(self.source,self.target)
        self.assertEqual(self.target.read_bytes(),b"existing")

    def test_same_path_rejected(self):
        with self.assertRaises(ValueError):
            backup_database(self.source,self.source)
        self.assertTrue(self.source.exists())

    def test_corrupt_source_cleanup(self):
        bad=self.root/"bad.sqlite3"
        bad.write_bytes(b"not a database")
        with self.assertRaises(sqlite3.DatabaseError):
            backup_database(bad,self.target)
        self.assertFalse(self.target.exists())

    def test_missing_source(self):
        with self.assertRaises(FileNotFoundError):
            backup_database(self.root/"missing.sqlite3",self.target)
        self.assertFalse(self.target.exists())

    @unittest.skipUnless(os.name=="posix","POSIX permission test")
    def test_private_permissions(self):
        backup_database(self.source,self.target)
        self.assertEqual(self.target.stat().st_mode & 0o777,0o600)

    def test_restore_all_tables(self):
        self.store.assess("a",["no"]*6,9)
        self.store.write_notes("a","journal","snapshot",0)
        self.store.save_daily("a",{"date":"2026-01-01","urge":2,"saved":100,"note":"","free":"yes","money":"yes","control":"yes","triggers":"yes","activity":"yes","review":"yes"},0)
        self.store.save_commitment("a",{"date":"2026-01-01","done":[True]*6,"note":""},0)
        backup_database(self.source,self.target)
        self.store.write_notes("a","journal","new live value",1)
        restored=self.root/"restored.sqlite3"
        self.assertEqual(restore_database(self.target,restored),restored)
        from contextlib import closing
        from protection_backend.backup import REQUIRED_TABLES
        with closing(sqlite3.connect(self.target)) as a, closing(sqlite3.connect(restored)) as b:
            for table in REQUIRED_TABLES:
                self.assertEqual(a.execute("SELECT * FROM "+table+" ORDER BY rowid").fetchall(),b.execute("SELECT * FROM "+table+" ORDER BY rowid").fetchall(),table)
        self.assertEqual(self.store.read_notes("a","journal")["text"],"new live value")

    def test_restore_rejects_existing_live_database(self):
        backup_database(self.source,self.target)
        before=self.source.read_bytes()
        with self.assertRaises(FileExistsError):
            restore_database(self.target,self.source)
        self.assertEqual(self.source.read_bytes(),before)

    def test_restore_rejects_unrelated_database(self):
        unrelated=self.root/"unrelated.sqlite3"
        with sqlite3.connect(unrelated) as db:
            db.execute("CREATE TABLE unrelated (id INTEGER)")
        with self.assertRaises(ValueError):
            restore_database(unrelated,self.target)
        self.assertFalse(self.target.exists())

    def test_restore_rejects_missing_column(self):
        backup_database(self.source,self.target)
        with sqlite3.connect(self.target) as db:
            db.execute("ALTER TABLE protection_commitments RENAME COLUMN payload TO wrong_payload")
        restored=self.root/"restored.sqlite3"
        with self.assertRaises(ValueError):
            restore_database(self.target,restored)
        self.assertFalse(restored.exists())
        self.assertTrue(self.target.exists())

if __name__=="__main__":
    unittest.main()
