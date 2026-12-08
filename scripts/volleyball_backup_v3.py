"""V3.2: verified, non-destructive SQLite backups for Volleyball Database V2.

Run from a trusted local account. No automatic replacement of a live database.
Backup files may contain licensed data; keep the directory private.
"""
import argparse
from contextlib import closing
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import sqlite3
import tempfile
import uuid

REQUIRED={"vb2_matches","vb2_teams","vb2_people","vb2_sources","vb2_seasons"}

def _ro(path):
    return sqlite3.connect(Path(path).resolve().as_uri()+"?mode=ro",uri=True,timeout=10)

def _check(conn):
    integrity=conn.execute("PRAGMA integrity_check").fetchall()
    if integrity!=[("ok",)]:
        raise ValueError("SQLite integrity check failed")
    if conn.execute("PRAGMA foreign_key_check").fetchone() is not None:
        raise ValueError("SQLite foreign key check failed")
    tables={r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    if not REQUIRED<=tables:
        raise ValueError("Expected migrated Volleyball V2 database")
    return {t:conn.execute("SELECT count(*) FROM "+t).fetchone()[0] for t in sorted(REQUIRED)}

def _digest(path):
    h=hashlib.sha256()
    with open(path,"rb") as f:
        for block in iter(lambda:f.read(1024*1024),b""):
            h.update(block)
    return h.hexdigest()

def _sync(path):
    with open(path,"rb") as f:
        os.fsync(f.fileno())

def _temporary(folder):
    fd,name=tempfile.mkstemp(prefix=".vb2-",suffix=".tmp",dir=folder)
    os.close(fd)
    return Path(name)

def create_backup(database,folder):
    """Use SQLite online backup API, verify the copy, then publish metadata.
    Source is never written. Unique backup names prevent overwriting older copies.
    """
    database=Path(database).resolve()
    folder=Path(folder).resolve()
    if not database.is_file():
        raise ValueError("Existing database required")
    folder.mkdir(parents=True,exist_ok=True,mode=0o700)
    stamp=datetime.now(timezone.utc)
    base="volleyball-"+stamp.strftime("%Y%m%dT%H%M%S")+"-"+uuid.uuid4().hex
    target=folder/(base+".sqlite")
    manifest=folder/(base+".json")
    tmp=_temporary(folder)
    meta=None
    published=False
    try:
        with closing(_ro(database)) as src, closing(sqlite3.connect(tmp)) as dest:
            src.backup(dest)
            counts=_check(dest)
        _sync(tmp)
        report={"format":"rallybook-volleyball-backup-v1",
                "created_at":stamp.isoformat(),"file":target.name,
                "bytes":tmp.stat().st_size,"sha256":_digest(tmp),"counts":counts}
        meta=_temporary(folder)
        meta.write_text(json.dumps(report,indent=2)+"\n",encoding="utf-8")
        _sync(meta)
        # Exclusive hard links publish without replacing existing paths.
        os.link(tmp,target)
        published=True
        os.link(meta,manifest)
        return manifest
    except Exception:
        if published:
            target.unlink(missing_ok=True)
        raise
    finally:
        tmp.unlink(missing_ok=True)
        if meta is not None:
            meta.unlink(missing_ok=True)

def verify_backup(manifest):
    manifest=Path(manifest).resolve()
    report=json.loads(manifest.read_text(encoding="utf-8"))
    if report.get("format")!="rallybook-volleyball-backup-v1":
        raise ValueError("Unsupported manifest")
    name=report.get("file")
    if not isinstance(name,str) or Path(name).name!=name or name!=manifest.stem+".sqlite":
        raise ValueError("Invalid backup filename")
    path=manifest.parent/name
    if not path.is_file() or path.is_symlink() or path.stat().st_size!=report.get("bytes") or _digest(path)!=report.get("sha256"):
        raise ValueError("Backup checksum or size mismatch")
    with closing(_ro(path)) as db:
        counts=_check(db)
    if counts!=report.get("counts"):
        raise ValueError("Backup row count mismatch")
    return report

def restore_copy(manifest,destination):
    """Recover to a NEW file only, never overwrite live or existing data."""
    report=verify_backup(manifest)
    source=Path(manifest).resolve().parent/report["file"]
    dest=Path(destination).absolute()
    if dest.exists() or dest.is_symlink():
        raise FileExistsError("Restore destination must not exist")
    if not dest.parent.is_dir():
        raise ValueError("Existing destination directory required")
    tmp=_temporary(dest.parent)
    try:
        with open(source,"rb") as src, open(tmp,"wb") as out:
            for block in iter(lambda:src.read(1024*1024),b""):
                out.write(block)
        if _digest(tmp)!=report["sha256"]:
            raise ValueError("Restore copy checksum mismatch")
        with closing(_ro(tmp)) as db:
            _check(db)
        _sync(tmp)
        os.link(tmp,dest)
        return dest
    finally:
        tmp.unlink(missing_ok=True)

def main():
    p=argparse.ArgumentParser(description=__doc__)
    subs=p.add_subparsers(dest="action",required=True)
    b=subs.add_parser("backup")
    b.add_argument("database");b.add_argument("folder")
    v=subs.add_parser("verify")
    v.add_argument("manifest")
    r=subs.add_parser("restore-copy")
    r.add_argument("manifest");r.add_argument("destination")
    a=p.parse_args()
    if a.action=="backup":
        print(create_backup(a.database,a.folder))
    elif a.action=="verify":
        print(json.dumps(verify_backup(a.manifest),indent=2))
    else:
        print(restore_copy(a.manifest,a.destination))

if __name__=="__main__":
    main()
