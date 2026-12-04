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
