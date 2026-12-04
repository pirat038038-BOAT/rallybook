import os
import tempfile
import unittest
from pathlib import Path
from protection_backend.store import ProtectionStore
from protection_backend.backup_catalog import BackupCatalog

class CatalogTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name)
        self.source=self.root/"source.sqlite3"
        self.store=ProtectionStore(self.source)
        self.catalog_path=self.root/"catalog.sqlite3"
        self.catalog=BackupCatalog(self.catalog_path)
        self.target=self.root/"backup.sqlite3"

    def test_history_persists(self):
        entry=self.catalog.create(self.source,self.target,"daily")
        rows=BackupCatalog(self.catalog_path).history()
        self.assertEqual(len(rows),1)
        row=rows[0]
        self.assertEqual((row["id"],row["kind"],row["status"]),(entry,"daily","success"))
        self.assertEqual(row["size_bytes"],self.target.stat().st_size)
        self.assertEqual(len(row["sha256"]),64)
        self.assertIsNone(row["verification"])

    def test_failed_backup_logged_without_overwrite(self):
        self.target.write_bytes(b"existing")
        with self.assertRaises(FileExistsError):
            self.catalog.create(self.source,self.target)
        self.assertEqual(self.catalog.history()[0]["status"],"failed")
        self.assertEqual(self.target.read_bytes(),b"existing")

    def test_verification_states(self):
        entry=self.catalog.create(self.source,self.target)
        self.assertEqual(self.catalog.verify(entry,self.target),"match")
        with self.target.open("ab") as stream:
            stream.write(b"changed")
        self.assertEqual(self.catalog.verify(entry,self.target),"mismatch")
        self.assertEqual(self.catalog.history()[0]["verification"],"mismatch")
        self.target.unlink()
        self.assertEqual(self.catalog.verify(entry,self.target),"unavailable")
        row=self.catalog.history()[0]
        self.assertEqual(row["verification"],"unavailable")
        self.assertIsNotNone(row["verified_utc"])

    def test_invalid_requests(self):
        with self.assertRaises(ValueError):
            self.catalog.create(self.source,self.target,"invalid")
        with self.assertRaises(ValueError):
            self.catalog.create(self.source,self.catalog_path)
        with self.assertRaises(ValueError):
            self.catalog.create(self.catalog_path,self.target)
        for limit in (0,1001,True):
            with self.assertRaises(ValueError):
                self.catalog.history(limit)
        self.assertEqual(self.catalog.history(),[])
        entry=self.catalog.create(self.source,self.target)
        with self.assertRaises(ValueError):
            self.catalog.verify(entry,self.root/"wrong.sqlite3")

    def test_history_order_and_limit(self):
        first=self.catalog.create(self.source,self.target)
        second=self.catalog.create(self.source,self.root/"second.sqlite3","weekly")
        self.assertEqual([r["id"] for r in self.catalog.history()],[second,first])
        self.assertEqual([r["id"] for r in self.catalog.history(1)],[second])

    @unittest.skipUnless(os.name=="posix","POSIX permission test")
    def test_catalog_permissions(self):
        self.assertEqual(self.catalog_path.stat().st_mode & 0o777,0o600)
        self.catalog_path.chmod(0o644)
        with self.assertRaises(ValueError):
            BackupCatalog(self.catalog_path)
        self.catalog_path.chmod(0o600)

if __name__=="__main__":
    unittest.main()
