"""Offline administrative SQLite backup. Never expose through public HTTP."""
import os
import sqlite3
from pathlib import Path
from contextlib import closing

def backup_database(source, destination):
    source=Path(source).resolve(strict=True)
    destination=Path(destination).resolve()
    if not source.is_file() or source==destination:
        raise ValueError("Invalid backup paths")
    if not destination.parent.is_dir():
        raise ValueError("Use an existing private backup directory")
    # Exclusive creation prevents overwriting an existing backup.
    fd=os.open(destination,os.O_CREAT|os.O_EXCL|os.O_WRONLY,0o600)
    os.close(fd)
    try:
        with closing(sqlite3.connect(source.as_uri()+"?mode=ro",uri=True,timeout=10)) as src:
            with closing(sqlite3.connect(destination,timeout=10)) as dst:
                src.backup(dst)
                if dst.execute("PRAGMA integrity_check").fetchall()!=[("ok",)]:
                    raise ValueError("Backup integrity check failed")
                if dst.execute("PRAGMA foreign_key_check").fetchall():
                    raise ValueError("Backup foreign key check failed")
        return destination
    except BaseException:
        destination.unlink(missing_ok=True)
        raise

REQUIRED_TABLES = frozenset(("protection_users","protection_cooldown","protection_assessments","protection_private_notes","protection_daily","protection_commitments"))

def restore_database(backup, destination):
    """Restore into a NEW private file only, never replace a running database."""
    backup=Path(backup).resolve(strict=True)
    destination=Path(destination).resolve()
    if backup==destination or not backup.is_file():
        raise ValueError("Invalid restore paths")
    # Copy and verify before exposing any candidate to application use.
    candidate=backup_database(backup,destination)
    try:
        with closing(sqlite3.connect(candidate.as_uri()+"?mode=ro",uri=True)) as db:
            tables={r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE type='table'")}
            if not REQUIRED_TABLES.issubset(tables):
                raise ValueError("Not a complete protection database")
            # Check expected columns; do not run migrations on an untrusted snapshot.
            expected={
                "protection_users":{"user_id"},
                "protection_cooldown":{"user_id","until_epoch"},
                "protection_assessments":{"id","user_id","created_epoch","urge","status"},
                "protection_private_notes":{"user_id","section","payload","revision","updated_epoch"},
                "protection_daily":{"user_id","day","payload","revision"},
                "protection_commitments":{"user_id","day","payload","revision"},
            }
            for table,columns in expected.items():
                actual={r[1] for r in db.execute("PRAGMA table_info("+table+")")}
                if not columns.issubset(actual):
                    raise ValueError("Incompatible protection database schema")
        return candidate
    except BaseException:
        candidate.unlink(missing_ok=True)
        raise
