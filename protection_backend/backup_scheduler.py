"""One-shot offline scheduler; invoke periodically using a trusted host scheduler.

Only encrypted backups. All paths belong to a private administrator-controlled
directory. A persistent claim prevents duplicate runs across process restarts.
Interrupted claims require operator review; no automatic deletion or retry.
"""
from datetime import datetime, timezone, timedelta
from pathlib import Path
import os
from .backup_catalog import BackupCatalog
from .backup_keyring import BackupKeyring

THAILAND=timezone(timedelta(hours=7))

def due_slots(now):
    if not isinstance(now,datetime) or now.utcoffset() is None:
        raise ValueError("Timezone-aware datetime required")
    local=now.astimezone(THAILAND)
    day=local.date()
    slots=[]
    if local.hour>=2:
        slots.append(("daily",day.isoformat()))
    if local.hour>=3 and day.weekday()==0:
        slots.append(("weekly",day.isoformat()))
    if local.hour>=4 and day.day==1:
        slots.append(("monthly",day.isoformat()))
    if local.hour>=5 and day.month==1 and day.day==1:
        slots.append(("yearly",day.isoformat()))
    return slots

class BackupScheduler:
    def __init__(self,catalog,source,directory,keyring):
        if not isinstance(catalog,BackupCatalog) or not isinstance(keyring,BackupKeyring):
            raise ValueError("Catalog and encryption keyring required")
        self.catalog=catalog
        self.source=Path(source).resolve(strict=True)
        self.directory=Path(directory).resolve(strict=True)
        self.keyring=keyring
        if not self.source.is_file() or not self.directory.is_dir():
            raise ValueError("Invalid scheduler paths")
        if os.name=="posix" and self.directory.stat().st_mode & 0o077:
            raise ValueError("Private backup directory required")
        with catalog.connect() as db:
            db.execute("""CREATE TABLE IF NOT EXISTS backup_schedule_runs(
                kind TEXT NOT NULL, slot TEXT NOT NULL,
                status TEXT NOT NULL CHECK(status IN ('running','success','failed')),
                claimed_utc TEXT NOT NULL, finished_utc TEXT,
                backup_id INTEGER, PRIMARY KEY(kind,slot))""")

    def run_due(self,now=None):
        now=datetime.now(timezone.utc) if now is None else now
        results=[]
        for kind,slot in due_slots(now):
            with self.catalog.connect() as db:
                claim=db.execute("""INSERT INTO backup_schedule_runs(kind,slot,status,claimed_utc)
                    VALUES (?,?,'running',?) ON CONFLICT(kind,slot) DO NOTHING""",
                    (kind,slot,datetime.now(timezone.utc).isoformat())).rowcount
            if claim!=1:
                results.append({"kind":kind,"slot":slot,"status":"skipped"})
                continue
            entry=None
            status="failed"
            try:
                target=self.directory/(kind+"-"+slot+".enc")
                entry=self.catalog.create(self.source,target,kind,keyring=self.keyring)
                if self.catalog.verify(entry,target)=="match":
                    status="success"
            except Exception:
                # Do not expose paths, credentials, or exception contents.
                pass
            with self.catalog.connect() as db:
                db.execute("""UPDATE backup_schedule_runs SET status=?,finished_utc=?,backup_id=?
                    WHERE kind=? AND slot=? AND status='running'""",
                    (status,datetime.now(timezone.utc).isoformat(),entry,kind,slot))
            results.append({"kind":kind,"slot":slot,"status":status})
        return results
