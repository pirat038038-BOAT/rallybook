import os
import sqlite3
import tempfile
import unittest
from pathlib import Path
from protection_backend.store import ProtectionStore
from protection_backend.backup import backup_database, restore_database, backup_metadata, verify_backup_checksum, restore_verified_database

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

    def test_checksum_known_vector(self):
        self.target.write_bytes(b"abc")
        meta=backup_metadata(self.target)
        self.assertEqual(meta["sha256"],"ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad")
        self.assertEqual(meta["size_bytes"],3)
        self.assertEqual(meta["name"],self.target.name)
        self.assertTrue(verify_backup_checksum(self.target,meta["sha256"].upper()))

    def test_checksum_detects_changed_backup(self):
        backup_database(self.source,self.target)
        digest=backup_metadata(self.target)["sha256"]
        self.assertTrue(verify_backup_checksum(self.target,digest))
        with self.target.open("ab") as stream:
            stream.write(b"changed")
        self.assertFalse(verify_backup_checksum(self.target,digest))

    def test_checksum_invalid_digest(self):
        self.target.write_bytes(b"example")
        for invalid in (None,"","g"*64,"a"*63,123):
            with self.assertRaises(ValueError):
                verify_backup_checksum(self.target,invalid)

    def test_checksum_large_file(self):
        import hashlib
        data=b"12345678"*300000
        self.target.write_bytes(data)
        self.assertEqual(backup_metadata(self.target)["sha256"],hashlib.sha256(data).hexdigest())

    def test_verified_restore_success(self):
        self.store.write_notes("a","journal","verified snapshot",0)
        backup_database(self.source,self.target)
        digest=backup_metadata(self.target)["sha256"]
        restored=self.root/"verified.sqlite3"
        self.assertEqual(restore_verified_database(self.target,restored,digest),restored)
        self.assertEqual(ProtectionStore(restored).read_notes("a","journal")["text"],"verified snapshot")
        self.assertTrue(verify_backup_checksum(self.target,digest))

    def test_verified_restore_rejects_modified_backup(self):
        backup_database(self.source,self.target)
        digest=backup_metadata(self.target)["sha256"]
        with self.target.open("ab") as stream:
            stream.write(b"changed")
        restored=self.root/"verified.sqlite3"
        with self.assertRaisesRegex(ValueError,"checksum mismatch"):
            restore_verified_database(self.target,restored,digest)
        self.assertFalse(restored.exists())

    def test_verified_restore_detects_post_copy_mismatch(self):
        from unittest.mock import patch
        backup_database(self.source,self.target)
        digest=backup_metadata(self.target)["sha256"]
        restored=self.root/"verified.sqlite3"
        with patch("protection_backend.backup.verify_backup_checksum",side_effect=[True,False]):
            with self.assertRaisesRegex(ValueError,"changed during restore"):
                restore_verified_database(self.target,restored,digest)
        self.assertFalse(restored.exists())
        self.assertTrue(self.target.exists())

    def test_verified_restore_never_overwrites_live_database(self):
        backup_database(self.source,self.target)
        digest=backup_metadata(self.target)["sha256"]
        before=self.source.read_bytes()
        with self.assertRaises(FileExistsError):
            restore_verified_database(self.target,self.source,digest)
        self.assertEqual(self.source.read_bytes(),before)

if __name__=="__main__":
    unittest.main()
