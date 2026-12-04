import os
import sqlite3
import tempfile
import unittest
from pathlib import Path
from protection_backend.store import ProtectionStore
from protection_backend.backup import backup_database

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

if __name__=="__main__":
    unittest.main()
