"""Local workspace snapshot store (stdlib only). Never synced to GitHub."""
import hashlib
import json
import os
import sqlite3
from pathlib import Path
from datetime import datetime, timezone

KEYS = frozenset((
    "rallybook.score-simulation.library.v1",
    "rallybook.score-simulation.actual.v1",
    "rallybook.score-simulation.accounts.v1",
    "rallybook.multi-period-template.library.v1",
    "rallybook.multi-period-review.history.v1",
    "rallybook.score-local.fixtures.v1",
))
MAX_BYTES = 16 * 1024 * 1024
def data_dir():
    base = Path(os.environ.get("LOCALAPPDATA") or Path.home() / ".local" / "share")
    return base / "RallybookScoreSimulation"

def encode(stores):
    if not isinstance(stores, dict) or set(stores) != KEYS:
        raise ValueError("Expected all six workspace collections")
    for key, value in stores.items():
        if value is not None:
            if not isinstance(value, str):
                raise ValueError("Collection must be JSON text or null")
            obj = json.loads(value)
            if key.endswith("fixtures.v1"):
                if not isinstance(obj, list) or len(obj) > 5000:
                    raise ValueError("Invalid match archive")
            elif not isinstance(obj, dict) or obj.get("version") != 1:
                raise ValueError("Invalid collection version")
    raw = json.dumps(stores, ensure_ascii=True, sort_keys=True, separators=(",", ":"))
    if len(raw.encode("utf-8")) > MAX_BYTES:
        raise ValueError("Workspace exceeds size limit")
    return raw
def digest(raw):
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()
class Conflict(ValueError):
    pass
class Store:
    def __init__(self, directory):
        self.directory = Path(directory)
        self.directory.mkdir(parents=True, exist_ok=True)
        self.path = self.directory / "score-simulation.sqlite3"
        with self.connect() as con:
            con.execute("CREATE TABLE IF NOT EXISTS snapshots (revision INTEGER PRIMARY KEY AUTOINCREMENT, saved_at TEXT NOT NULL, payload TEXT NOT NULL, sha256 TEXT NOT NULL)")
    def connect(self):
        return sqlite3.connect(self.path, timeout=10)
    def latest(self):
        with self.connect() as con:
            row = con.execute("SELECT revision,saved_at,payload,sha256 FROM snapshots ORDER BY revision DESC LIMIT 1").fetchone()
        if row is None:
            return {"revision":0, "stores":None}
        revision, saved_at, raw, checksum = row
        if digest(raw) != checksum:
            raise ValueError("Stored snapshot checksum mismatch")
        stores = json.loads(raw)
        encode(stores)
        return {"revision":revision, "savedAt":saved_at, "stores":stores, "sha256":checksum}
    def save(self, stores, expected):
        if type(expected) is not int or expected < 0:
            raise ValueError("Invalid expected revision")
        raw = encode(stores)
        checksum = digest(raw)
        saved = datetime.now(timezone.utc).isoformat()
        with self.connect() as con:
            con.execute("BEGIN IMMEDIATE")
            current = con.execute("SELECT COALESCE(MAX(revision),0) FROM snapshots").fetchone()[0]
            if current != expected:
                raise Conflict("Disk snapshot changed; inspect latest before saving")
            cur = con.execute("INSERT INTO snapshots(saved_at,payload,sha256) VALUES (?,?,?)",(saved,raw,checksum))
            revision = cur.lastrowid
            con.execute("DELETE FROM snapshots WHERE revision NOT IN (SELECT revision FROM snapshots ORDER BY revision DESC LIMIT 10)")
        return {"revision":revision,"savedAt":saved,"sha256":checksum}
