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

    def test_monitoring_empty(self):
        s=self.catalog.monitoring_summary()
        self.assertEqual(s["total"],0)
        self.assertIsNone(s["success_rate"])
        self.assertIsNone(s["last_success_age_seconds"])
        self.assertEqual(s["recorded_success_bytes"],0)

    def test_monitoring_counts_and_privacy(self):
        entry=self.catalog.create(self.source,self.target)
        self.catalog.verify(entry,self.target)
        with self.assertRaises(FileExistsError):
            self.catalog.create(self.source,self.target)
        s=self.catalog.monitoring_summary()
        self.assertEqual((s["total"],s["success"],s["failed"]),(2,1,1))
        self.assertEqual(s["success_rate"],50)
        self.assertEqual(s["verification"]["match"],1)
        self.assertEqual(s["recorded_success_bytes"],self.target.stat().st_size)
        self.assertIsNotNone(s["last_verification_utc"])
        self.assertGreaterEqual(s["last_success_age_seconds"],0)
        import json
        self.assertNotIn(self.target.name,json.dumps(s))
        self.assertNotIn(self.catalog.history()[1]["sha256"],json.dumps(s))

    def test_stale_pending_is_read_only(self):
        from datetime import datetime,timezone,timedelta
        now=datetime.now(timezone.utc)
        with self.catalog.connect() as db:
            for age in (2,48):
                db.execute("INSERT INTO backup_history(created_utc,kind,name,status) VALUES (?,?,?,'pending')",((now-timedelta(hours=age)).isoformat(),"daily",str(age)))
        s=self.catalog.monitoring_summary(24)
        self.assertEqual(s["pending"],2)
        self.assertEqual(s["stale_pending"],1)
        self.assertIsNone(s["success_rate"])
        self.assertTrue(all(r["status"]=="pending" for r in self.catalog.history()))

    def test_monitoring_threshold_validation(self):
        for value in (0,8761,True,1.5):
            with self.assertRaises(ValueError):
                self.catalog.monitoring_summary(value)

    def seed_series(self):
        with self.catalog.connect() as db:
            db.executemany("INSERT INTO backup_history(created_utc,kind,name,status,size_bytes) VALUES (?,?,?,?,?)",[
                ("2026-11-30T16:59:59+00:00","daily","outside","success",999),
                ("2026-11-30T17:00:00+00:00","daily","a","success",100),
                ("2026-12-01T05:00:00+00:00","daily","b","failed",None),
                ("2026-12-01T17:00:00+00:00","manual","c","pending",None),
                ("2026-12-03T17:00:00+00:00","daily","outside-end","success",999)])

    def test_series_daily_bangkok_boundaries(self):
        self.seed_series()
        rows=self.catalog.monitoring_series("2026-12-01","2026-12-03")["records"]
        self.assertEqual([r["period"] for r in rows],["2026-12-01","2026-12-02","2026-12-03"])
        self.assertEqual([r["total"] for r in rows],[2,1,0])
        self.assertEqual([r["success_rate"] for r in rows],[50,None,None])
        self.assertEqual(sum(r["recorded_bytes"] for r in rows),100)

    def test_series_periods_and_filter(self):
        self.seed_series()
        for period,label in (("weekly","2026-11-30"),("monthly","2026-12-01"),("yearly","2026-01-01")):
            rows=self.catalog.monitoring_series("2026-12-01","2026-12-03",period,"daily")["records"]
            self.assertEqual(len(rows),1)
            self.assertEqual(rows[0]["period"],label)
            self.assertEqual(rows[0]["total"],2)
            self.assertEqual(rows[0]["pending"],0)

    def test_series_year_boundary(self):
        rows=self.catalog.monitoring_series("2026-12-31","2027-01-01","yearly")["records"]
        self.assertEqual([r["period"] for r in rows],["2026-01-01","2027-01-01"])

    def test_series_invalid_requests(self):
        for args in (("2026-02-30","2026-03-01"),("2026-12-02","2026-12-01"),("2025-01-01","2026-12-01"),("20261201","2026-12-01"),("2026-12-01","2026-12-01","hourly"),("2026-12-01","2026-12-01","daily","invalid")):
            with self.assertRaises(ValueError):
                self.catalog.monitoring_series(*args)

    def test_encrypted_catalog_roundtrip(self):
        from cryptography.fernet import Fernet
        from protection_backend.backup_keyring import BackupKeyring
        ring=BackupKeyring({"old":Fernet.generate_key(),"new":Fernet.generate_key()},"old")
        self.store.write_notes("example","journal","snapshot",0)
        entry=self.catalog.create(self.source,self.target,"daily",keyring=ring)
        row=self.catalog.history()[0]
        self.assertEqual(row["key_id"],"old")
        self.assertEqual(row["status"],"success")
        self.assertEqual(row["size_bytes"],self.target.stat().st_size)
        self.assertEqual(self.catalog.verify(entry,self.target),"match")
        self.assertNotIn(b"SQLite format 3",self.target.read_bytes())
        dest=self.root/"restored.sqlite3"
        BackupCatalog(self.catalog_path).restore_encrypted(entry,self.target,dest,ring.with_active("new"))
        self.assertEqual(ProtectionStore(dest).read_notes("example","journal")["text"],"snapshot")
        self.assertNotIn("key_id",self.catalog.monitoring_summary())

    def test_encrypted_catalog_tamper_and_wrong_key(self):
        from cryptography.fernet import Fernet,InvalidToken
        from protection_backend.backup_keyring import BackupKeyring
        ring=BackupKeyring({"old":Fernet.generate_key()},"old")
        entry=self.catalog.create(self.source,self.target,keyring=ring)
        dest=self.root/"restored.sqlite3"
        wrong=BackupKeyring({"old":Fernet.generate_key()},"old")
        with self.assertRaises(InvalidToken):
            self.catalog.restore_encrypted(entry,self.target,dest,wrong)
        self.assertFalse(dest.exists())
        with self.target.open("ab") as stream:
            stream.write(b"changed")
        with self.assertRaisesRegex(ValueError,"checksum mismatch"):
            self.catalog.restore_encrypted(entry,self.target,dest,ring)
        self.assertFalse(dest.exists())

    def test_encrypted_catalog_failed_creation(self):
        from cryptography.fernet import Fernet
        from protection_backend.backup_keyring import BackupKeyring
        ring=BackupKeyring({"old":Fernet.generate_key()},"old")
        self.target.write_bytes(b"existing")
        with self.assertRaises(FileExistsError):
            self.catalog.create(self.source,self.target,keyring=ring)
        row=self.catalog.history()[0]
        self.assertEqual((row["status"],row["key_id"]),("failed","old"))
        self.assertEqual(self.target.read_bytes(),b"existing")

    def test_legacy_schema_migration(self):
        import sqlite3
        entry=self.catalog.create(self.source,self.target)
        before=self.catalog.history()[0]
        with sqlite3.connect(self.catalog_path) as db:
            db.execute("ALTER TABLE backup_history DROP COLUMN key_id")
        migrated=BackupCatalog(self.catalog_path)
        self.assertEqual(migrated.history()[0],before)
        self.assertIsNone(migrated.history()[0]["key_id"])
        self.assertEqual(migrated.verify(entry,self.target),"match")
        self.assertEqual(BackupCatalog(self.catalog_path).history()[0]["id"],entry)

    def test_mandatory_encryption_rejects_plaintext(self):
        strict=BackupCatalog(self.catalog_path,require_encryption=True)
        with self.assertRaisesRegex(ValueError,"Encryption required"):
            strict.create(self.source,self.target)
        self.assertFalse(self.target.exists())
        self.assertEqual(strict.history(),[])

    def test_mandatory_encryption_accepts_keyring(self):
        from cryptography.fernet import Fernet
        from protection_backend.backup_keyring import BackupKeyring
        strict=BackupCatalog(self.catalog_path,require_encryption=True)
        ring=BackupKeyring({"active":Fernet.generate_key()},"active")
        entry=strict.create(self.source,self.target,"daily",keyring=ring)
        self.assertEqual(strict.history()[0]["key_id"],"active")
        self.assertEqual(strict.verify(entry,self.target),"match")
        strict.restore_encrypted(entry,self.target,self.root/"restored.sqlite3",ring)

    def test_invalid_encryption_policy(self):
        for value in (None,1,"true","false"):
            with self.assertRaises(ValueError):
                BackupCatalog(self.catalog_path,require_encryption=value)

if __name__=="__main__":
    unittest.main()
