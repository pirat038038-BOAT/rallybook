"""Schedule persistence adapter, independent of HTTP and authentication.
Caller must obtain owner_id from a verified server-side session, never request JSON.
No database is created until ScheduleStore is instantiated with a private path.
"""
import json
import sqlite3
from contextlib import closing
from pathlib import Path

SCHEMA = """
CREATE TABLE IF NOT EXISTS schedule_workspace (
 owner_id TEXT PRIMARY KEY NOT NULL,
 revision INTEGER NOT NULL CHECK(revision >= 1),
 payload TEXT NOT NULL,
 updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
"""
MAX_BYTES = 20_000_000

class ConflictError(Exception):
    """Expected revision differs from stored revision."""

def validate_payload(payload):
    if not isinstance(payload, dict) or type(payload.get("version")) is not int or not 14 <= payload["version"] <= 15:
        raise ValueError("Unsupported schedule backup version")
    limits = {"tasks": 20000, "columns": 50, "history": 5000, "templates": 100,
              "audit": 5000, "scenarios": 30, "goals": 200, "goalHistory": 5000,
              "notifications": 2000}
    for key, limit in limits.items():
        rows = payload.get(key)
        if not isinstance(rows, list) or len(rows) > limit or not all(isinstance(x, dict) for x in rows):
            raise ValueError("Invalid collection: " + key)
    if not isinstance(payload.get("notifySettings"), dict):
        raise ValueError("Invalid notification settings")
    for key in ("tasks", "columns", "templates", "scenarios", "goals"):
        ids = [x.get("id") for x in payload[key]]
        if any(not isinstance(x, str) or not x or len(x) > 200 for x in ids) or len(set(ids)) != len(ids):
            raise ValueError("Invalid IDs: " + key)
    encoded = json.dumps(payload, ensure_ascii=False, allow_nan=False, separators=(",", ":"))
    if len(encoded.encode("utf-8")) > MAX_BYTES:
        raise ValueError("Payload too large")
    return encoded

class ScheduleStore:
    def __init__(self, path):
        self.path = Path(path).resolve()
        if not self.path.parent.is_dir():
            raise ValueError("Private data directory must already exist")
        with closing(self._connect()) as db, db:
            db.execute(SCHEMA)

    def _connect(self):
        return sqlite3.connect(self.path, timeout=10)

    @staticmethod
    def _owner(owner_id):
        if not isinstance(owner_id, str) or not owner_id.strip() or len(owner_id) > 200:
            raise ValueError("Verified owner ID required")
        return owner_id

    def load(self, owner_id):
        owner_id = self._owner(owner_id)
        with closing(self._connect()) as db:
            row = db.execute("SELECT revision,payload,updated_at FROM schedule_workspace WHERE owner_id=?", (owner_id,)).fetchone()
        return {"revision": row[0], "payload": json.loads(row[1]), "updated_at": row[2]} if row else {"revision": 0, "payload": None, "updated_at": None}

    def save(self, owner_id, payload, expected_revision):
        owner_id = self._owner(owner_id)
        if type(expected_revision) is not int or expected_revision < 0:
            raise ValueError("Expected revision required")
        encoded = validate_payload(payload)
        with closing(self._connect()) as db, db:
            db.execute("BEGIN IMMEDIATE")
            row = db.execute("SELECT revision FROM schedule_workspace WHERE owner_id=?", (owner_id,)).fetchone()
            current = row[0] if row else 0
            if current != expected_revision:
                raise ConflictError("Reload before saving")
            revision = current + 1
            db.execute("""INSERT INTO schedule_workspace(owner_id,revision,payload)
                VALUES(?,?,?) ON CONFLICT(owner_id) DO UPDATE SET revision=excluded.revision,
                payload=excluded.payload,updated_at=CURRENT_TIMESTAMP""", (owner_id, revision, encoded))
        return revision
