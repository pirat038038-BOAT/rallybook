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
    def __init__(self, path, *, require_encryption=False):
        if type(require_encryption) is not bool:
            raise ValueError("Invalid encryption policy")
        self._require_encryption=require_encryption
        self.path=Path(path).resolve()
        if not self.path.parent.is_dir():
            raise ValueError("Private catalog directory required")
        fd=os.open(self.path,os.O_CREAT|os.O_RDWR,0o600)
        os.close(fd)
        if os.name=="posix" and self.path.stat().st_mode & 0o077:
            raise ValueError("Catalog permissions must be private")
        with self.connect() as db:
            db.execute("BEGIN IMMEDIATE")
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
            columns={r["name"] for r in db.execute("PRAGMA table_info(backup_history)")}
            if "key_id" not in columns:
                db.execute("ALTER TABLE backup_history ADD COLUMN key_id TEXT")
            db.execute("COMMIT")

    def connect(self):
        db=sqlite3.connect(self.path,timeout=10,isolation_level=None)
        db.row_factory=sqlite3.Row
        return closing(db)

    def create(self, source, destination, kind="manual", *, keyring=None):
        """Encryption-required deployments reject plaintext before creating files."""
        if self._require_encryption and keyring is None:
            raise ValueError("Encryption required by backup policy")
        if keyring is not None:
            from .backup_keyring import BackupKeyring
            if not isinstance(keyring,BackupKeyring):
                raise ValueError("Invalid backup keyring")
        key_id=None if keyring is None else keyring.active_id
        source=Path(source).resolve()
        destination=Path(destination).resolve()
        if kind not in ("manual","daily","weekly","monthly","yearly"):
            raise ValueError("Invalid backup kind")
        if self.path in (source,destination):
            raise ValueError("Catalog must be separate")
        with self.connect() as db:
            entry=db.execute("INSERT INTO backup_history(created_utc,kind,name,status,key_id) VALUES (?,?,?,'pending',?)",
                (utc_now(),kind,destination.name,key_id)).lastrowid
        try:
            if keyring is None:
                result=backup_database(source,destination)
            else:
                result,used_id=keyring.create(source,destination)
                if used_id!=key_id:
                    raise ValueError("Backup key identifier changed")
            meta=backup_metadata(result)
            with self.connect() as db:
                db.execute("UPDATE backup_history SET size_bytes=?,sha256=?,status='success' WHERE id=?",
                    (meta["size_bytes"],meta["sha256"],entry))
        except Exception:
            with self.connect() as db:
                db.execute("UPDATE backup_history SET status='failed' WHERE id=?",(entry,))
            raise
        return entry

    def restore_encrypted(self, entry, source, destination, keyring):
        """Offline restore using private catalog metadata and an authenticated key."""
        from .backup_keyring import BackupKeyring
        if type(entry) is not int or entry<1 or not isinstance(keyring,BackupKeyring):
            raise ValueError("Invalid restore request")
        source=Path(source).resolve(strict=True)
        destination=Path(destination).resolve()
        if self.path in (source,destination):
            raise ValueError("Catalog must be separate")
        with self.connect() as db:
            row=db.execute("SELECT name,sha256,status,key_id FROM backup_history WHERE id=?",(entry,)).fetchone()
        if not row or row["status"]!="success" or not row["key_id"] or source.name!=row["name"]:
            raise ValueError("Encrypted backup record does not match")
        if not verify_backup_checksum(source,row["sha256"]):
            raise ValueError("Backup checksum mismatch")
        candidate=keyring.restore(source,destination,row["key_id"])
        try:
            if not verify_backup_checksum(source,row["sha256"]):
                raise ValueError("Backup changed during restore")
            return candidate
        except BaseException:
            candidate.unlink(missing_ok=True)
            raise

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

    def monitoring_series(self, start, end, period="daily", kind="all"):
        """Aggregate by backup start date in UTC+7; include empty periods."""
        from datetime import date, timedelta
        if period not in ("daily","weekly","monthly","yearly"):
            raise ValueError("Invalid period")
        if kind not in ("all","manual","daily","weekly","monthly","yearly"):
            raise ValueError("Invalid backup kind")
        def parse(value):
            if not isinstance(value,str):
                raise ValueError("Invalid date")
            d=date.fromisoformat(value)
            if d.isoformat()!=value:
                raise ValueError("Invalid date format")
            return d
        a,b=parse(start),parse(end)
        if not 0<=(b-a).days<=366 or a.year<1970 or b.year>9998:
            raise ValueError("Invalid date range")
        def bucket(d):
            if period=="weekly":
                return d-timedelta(days=d.weekday())
            if period=="monthly":
                return d.replace(day=1)
            if period=="yearly":
                return d.replace(month=1,day=1)
            return d
        rows={}
        for offset in range((b-a).days+1):
            key=bucket(a+timedelta(days=offset)).isoformat()
            rows.setdefault(key,{"period":key,"success":0,"failed":0,"pending":0,"recorded_bytes":0})
        tz=timezone(timedelta(hours=7))
        lo=datetime.combine(a,datetime.min.time(),tzinfo=tz).astimezone(timezone.utc).isoformat()
        hi=datetime.combine(b+timedelta(days=1),datetime.min.time(),tzinfo=tz).astimezone(timezone.utc).isoformat()
        with self.connect() as db:
            for row in db.execute("""SELECT date(created_utc,'+7 hours') AS day,status,
                COUNT(*) AS n,COALESCE(SUM(size_bytes),0) AS bytes
                FROM backup_history WHERE created_utc>=? AND created_utc<?
                AND (?='all' OR kind=?) GROUP BY day,status""",(lo,hi,kind,kind)):
                key=bucket(date.fromisoformat(row["day"])).isoformat()
                item=rows[key]
                item[row["status"]]+=row["n"]
                if row["status"]=="success":
                    item["recorded_bytes"]+=row["bytes"]
        for item in rows.values():
            n=item["success"]+item["failed"]
            item["total"]=n+item["pending"]
            item["success_rate"]=100*item["success"]/n if n else None
        return {"start":start,"end":end,"period":period,"kind":kind,
                "timezone":"Asia/Bangkok","records":list(rows.values())}
