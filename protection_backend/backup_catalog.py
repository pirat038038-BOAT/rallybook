"""Private administrative backup catalog, separate from application data.
Keep both catalog and snapshots outside source checkout and web roots.
No public HTTP access. Digests are trusted only if catalog access is restricted.
"""
import os
import sqlite3
from pathlib import Path
from contextlib import closing
from datetime import datetime, timezone
from .backup import backup_database, backup_metadata, verify_backup_checksum

def utc_now():
    return datetime.now(timezone.utc).isoformat()

class BackupCatalog:
    def __init__(self, path):
        self.path=Path(path).resolve()
        if not self.path.parent.is_dir():
            raise ValueError("Private catalog directory required")
        fd=os.open(self.path,os.O_CREAT|os.O_RDWR,0o600)
        os.close(fd)
        if os.name=="posix" and self.path.stat().st_mode & 0o077:
            raise ValueError("Catalog permissions must be private")
        with self.connect() as db:
            db.execute("""CREATE TABLE IF NOT EXISTS backup_history (
                id INTEGER PRIMARY KEY,
                created_utc TEXT NOT NULL,
                kind TEXT NOT NULL CHECK(kind IN ('manual','daily','weekly','monthly','yearly')),
                name TEXT NOT NULL,
                size_bytes INTEGER,
                sha256 TEXT,
                status TEXT NOT NULL CHECK(status IN ('pending','success','failed')),
                verified_utc TEXT,
                verification TEXT CHECK(verification IN ('match','mismatch','unavailable'))
            )""")

    def connect(self):
        db=sqlite3.connect(self.path,timeout=10,isolation_level=None)
        db.row_factory=sqlite3.Row
        return closing(db)

    def create(self, source, destination, kind="manual"):
        source=Path(source).resolve()
        destination=Path(destination).resolve()
        if kind not in ("manual","daily","weekly","monthly","yearly"):
            raise ValueError("Invalid backup kind")
        if self.path in (source,destination):
            raise ValueError("Catalog must be separate")
        with self.connect() as db:
            entry=db.execute("INSERT INTO backup_history(created_utc,kind,name,status) VALUES (?,?,?,'pending')",
                (utc_now(),kind,destination.name)).lastrowid
        try:
            result=backup_database(source,destination)
            meta=backup_metadata(result)
            with self.connect() as db:
                db.execute("UPDATE backup_history SET size_bytes=?,sha256=?,status='success' WHERE id=?",
                    (meta["size_bytes"],meta["sha256"],entry))
        except Exception:
            with self.connect() as db:
                db.execute("UPDATE backup_history SET status='failed' WHERE id=?",(entry,))
            raise
        return entry

    def history(self, limit=100):
        if type(limit) is not int or not 1<=limit<=1000:
            raise ValueError("Invalid limit")
        with self.connect() as db:
            return [dict(row) for row in db.execute("SELECT * FROM backup_history ORDER BY id DESC LIMIT ?",(limit,))]

    def verify(self, entry, path):
        if type(entry) is not int or entry<1:
            raise ValueError("Invalid backup ID")
        with self.connect() as db:
            row=db.execute("SELECT name,sha256,status FROM backup_history WHERE id=?",(entry,)).fetchone()
        if not row or row["status"]!="success" or Path(path).name!=row["name"]:
            raise ValueError("Backup record does not match")
        try:
            result="match" if verify_backup_checksum(path,row["sha256"]) else "mismatch"
        except (OSError,ValueError):
            result="unavailable"
        with self.connect() as db:
            db.execute("UPDATE backup_history SET verified_utc=?,verification=? WHERE id=?",(utc_now(),result,entry))
        return result

    def monitoring_summary(self, stale_hours=24):
        """Admin-only aggregate; no file names, paths, digests or user records."""
        from datetime import timedelta
        if type(stale_hours) is not int or not 1<=stale_hours<=8760:
            raise ValueError("Invalid stale threshold")
        now=datetime.now(timezone.utc)
        cutoff=(now-timedelta(hours=stale_hours)).isoformat()
        with self.connect() as db:
            db.execute("BEGIN")
            counts={r["status"]:r["n"] for r in db.execute("SELECT status,COUNT(*) AS n FROM backup_history GROUP BY status")}
            checks={r["verification"]:r["n"] for r in db.execute("SELECT verification,COUNT(*) AS n FROM backup_history WHERE status='success' GROUP BY verification")}
            latest=db.execute("SELECT MAX(created_utc) FROM backup_history WHERE status='success'").fetchone()[0]
            verified=db.execute("SELECT MAX(verified_utc) FROM backup_history WHERE status='success'").fetchone()[0]
            pending=db.execute("SELECT COUNT(*) FROM backup_history WHERE status='pending' AND created_utc<=?",(cutoff,)).fetchone()[0]
            recorded_bytes=db.execute("SELECT COALESCE(SUM(size_bytes),0) FROM backup_history WHERE status='success'").fetchone()[0]
        success,failed=counts.get("success",0),counts.get("failed",0)
        age=None if latest is None else max(0,(now-datetime.fromisoformat(latest)).total_seconds())
        return {"as_of_utc":now.isoformat(),"total":sum(counts.values()),
                "success":success,"failed":failed,"pending":counts.get("pending",0),
                "stale_pending":pending,"stale_hours":stale_hours,
                "success_rate":None if success+failed==0 else 100*success/(success+failed),
                "last_success_started_utc":latest,"last_success_age_seconds":age,
                "last_verification_utc":verified,
                "verification":{**{k:checks.get(k,0) for k in ("match","mismatch","unavailable")},"unchecked":checks.get(None,0)},
                "recorded_success_bytes":recorded_bytes}
