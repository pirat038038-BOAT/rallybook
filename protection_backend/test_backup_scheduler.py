import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import patch
from cryptography.fernet import Fernet
from protection_backend.store import ProtectionStore
from protection_backend.backup_catalog import BackupCatalog
from protection_backend.backup_keyring import BackupKeyring
from protection_backend.backup_scheduler import BackupScheduler, due_slots

class SchedulerTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name)
        self.source=self.root/"live.sqlite3"
        self.store=ProtectionStore(self.source)
        self.catalog=BackupCatalog(self.root/"catalog.sqlite3",require_encryption=True)
        self.directory=self.root/"snapshots"
        self.directory.mkdir(mode=0o700)
        self.ring=BackupKeyring({"active":Fernet.generate_key()},"active")
        self.scheduler=BackupScheduler(self.catalog,self.source,self.directory,self.ring)

    def at(self,value):
        return datetime.fromisoformat(value)

    def test_bangkok_schedule_boundaries(self):
        self.assertEqual(due_slots(self.at("2026-12-06T18:59:59+00:00")),[])
        self.assertEqual(due_slots(self.at("2026-12-06T19:00:00+00:00")),[("daily","2026-12-07")])
        self.assertEqual(due_slots(self.at("2026-12-06T20:00:00+00:00")),[("daily","2026-12-07"),("weekly","2026-12-07")])
        self.assertEqual([k for k,_ in due_slots(self.at("2027-01-01T04:00:00+07:00"))],["daily","monthly"])
        self.assertEqual([k for k,_ in due_slots(self.at("2027-01-01T05:00:00+07:00"))],["daily","monthly","yearly"])
        with self.assertRaises(ValueError):
            due_slots(datetime(2027,1,1))

    def test_encrypted_success_and_restart(self):
        now=self.at("2027-01-01T05:00:00+07:00")
        self.store.write_notes("example","journal","synthetic",0)
        results=self.scheduler.run_due(now)
        self.assertEqual([r["status"] for r in results],["success"]*3)
        rows=self.catalog.history()
        self.assertEqual(len(rows),3)
        for row in rows:
            self.assertEqual(row["key_id"],"active")
            self.assertEqual(row["verification"],"match")
            self.assertNotIn(b"SQLite format 3",(self.directory/row["name"]).read_bytes())
        new=BackupScheduler(self.catalog,self.source,self.directory,self.ring)
        self.assertEqual([r["status"] for r in new.run_due(now)],["skipped"]*3)
        self.assertEqual(len(self.catalog.history()),3)
        row=rows[0]
        dest=self.root/"restored.sqlite3"
        self.catalog.restore_encrypted(row["id"],self.directory/row["name"],dest,self.ring)
        self.assertEqual(ProtectionStore(dest).read_notes("example","journal")["text"],"synthetic")

    def test_existing_file_failure_no_retry(self):
        now=self.at("2026-12-05T02:00:00+07:00")
        target=self.directory/"daily-2026-12-05.enc"
        target.write_bytes(b"existing")
        self.assertEqual(self.scheduler.run_due(now)[0]["status"],"failed")
        self.assertEqual(target.read_bytes(),b"existing")
        self.assertEqual(self.scheduler.run_due(now)[0]["status"],"skipped")
        self.assertEqual(self.catalog.history()[0]["status"],"failed")

    def test_checksum_failure(self):
        now=self.at("2026-12-05T02:00:00+07:00")
        with patch.object(self.catalog,"verify",return_value="mismatch"):
            self.assertEqual(self.scheduler.run_due(now)[0]["status"],"failed")
        with self.catalog.connect() as db:
            row=db.execute("SELECT * FROM backup_schedule_runs").fetchone()
            self.assertEqual(row["status"],"failed")
            self.assertIsNotNone(row["backup_id"])
            self.assertIsNotNone(row["finished_utc"])

    def test_interrupted_claim_not_repeated(self):
        now=self.at("2026-12-05T02:00:00+07:00")
        with self.catalog.connect() as db:
            db.execute("INSERT INTO backup_schedule_runs(kind,slot,status,claimed_utc) VALUES (?,?,?,?)",("daily","2026-12-05","running",now.astimezone(timezone.utc).isoformat()))
        self.assertEqual(self.scheduler.run_due(now)[0]["status"],"skipped")
        self.assertEqual(self.catalog.history(),[])
        self.assertEqual(list(self.directory.iterdir()),[])
