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

    def review_interrupted(self, *, stale_hours=24, now=None):
        """Read-only list of stale claims; never assume a running process is dead."""
        if type(stale_hours) is not int or not 1<=stale_hours<=8760:
            raise ValueError("Invalid stale threshold")
        now=datetime.now(timezone.utc) if now is None else now
        if not isinstance(now,datetime) or now.utcoffset() is None:
            raise ValueError("Timezone-aware datetime required")
        cutoff=(now.astimezone(timezone.utc)-timedelta(hours=stale_hours)).isoformat()
        with self.catalog.connect() as db:
            rows=db.execute("""SELECT kind,slot,claimed_utc FROM backup_schedule_runs
                WHERE status='running' AND claimed_utc<=?
                ORDER BY claimed_utc,kind,slot LIMIT 1000""",(cutoff,)).fetchall()
        return [dict(row) for row in rows]

    def plan_actual(self, start, end, *, now=None):
        """Read-only schedule report; missing past slots are not silently retried."""
        from datetime import date
        def parse(value):
            if not isinstance(value,str):
                raise ValueError("Invalid date")
            day=date.fromisoformat(value)
            if day.isoformat()!=value:
                raise ValueError("Invalid date")
            return day
        first,last=parse(start),parse(end)
        if not 0<=(last-first).days<=366:
            raise ValueError("Invalid date range")
        now=datetime.now(timezone.utc) if now is None else now
        if not isinstance(now,datetime) or now.utcoffset() is None:
            raise ValueError("Timezone-aware datetime required")
        now=now.astimezone(THAILAND)
        with self.catalog.connect() as db:
            actual={(row["kind"],row["slot"]):dict(row) for row in db.execute(
                """SELECT kind,slot,status,claimed_utc,finished_utc
                FROM backup_schedule_runs WHERE slot BETWEEN ? AND ?""",(start,end))}
        records=[]
        for offset in range((last-first).days+1):
            day=first+timedelta(days=offset)
            for kind,slot in due_slots(datetime.combine(day,datetime.max.time(),tzinfo=THAILAND)):
                hour={"daily":2,"weekly":3,"monthly":4,"yearly":5}[kind]
                planned=datetime.combine(day,datetime.min.time(),tzinfo=THAILAND).replace(hour=hour)
                row=actual.get((kind,slot))
                status=row["status"] if row else ("upcoming" if planned>now else "due" if day==now.date() else "missed")
                records.append({"kind":kind,"slot":slot,"planned_at":planned.isoformat(),
                    "status":status,"claimed_utc":row["claimed_utc"] if row else None,
                    "finished_utc":row["finished_utc"] if row else None})
        return {"start":start,"end":end,"timezone":"Asia/Bangkok","records":records,
                "counts":{status:sum(r["status"]==status for r in records)
                    for status in ("upcoming","due","missed","running","success","failed")}}
