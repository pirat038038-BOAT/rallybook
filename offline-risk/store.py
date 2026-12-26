"""Local versioned snapshots, transactional writes and a metadata-only activity log."""
from contextlib import closing
from pathlib import Path
import datetime as dt
import json
import os
import shutil
import sqlite3
import subprocess

ROOT = Path(__file__).resolve().parent
NAMES = ("portfolio", "fx", "ledger", "risks")
MAX = 16 * 1024 * 1024


class Conflict(Exception):
    pass


def local_dir():
    base = Path(os.environ.get("LOCALAPPDATA") or Path.home()/".local"/"share")
    return Path(os.environ.get("RALLYBOOK_STUDIO_DATA") or base/"Rallybook"/"FinancialRiskStudio65")


def unique_pairs(pairs):
    row = {}
    for key, value in pairs:
        if key in row or key in ("__proto__", "constructor", "prototype"):
            raise ValueError("Invalid JSON key")
        row[key] = value
    return row


def parse(body):
    return json.loads(body.decode("utf-8"), object_pairs_hook=unique_pairs)


def encode(data):
    return json.dumps(data, ensure_ascii=False, separators=(",", ":"), allow_nan=False).encode()


def node_runtime():
    if os.name == "nt":
        for path in (ROOT/"runtime"/"node.exe", ROOT.parents[2]/"runtime"/"node.exe"):
            if path.is_file():
                return str(path)
    return shutil.which("node")


def validate(name, data):
    if name not in NAMES or not isinstance(data, dict) or type(data.get("version")) is not int or data["version"] != 1:
        raise ValueError("Unknown register")
    raw = encode(data)
    if len(raw) > MAX:
        raise ValueError("Size limit")
    runtime = node_runtime()
    if not runtime:
        raise OSError("Node.js 22+ required")
    checked = subprocess.run([runtime, str(ROOT/"validate.cjs"), name], input=raw, timeout=10,
                             stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                             env={k:v for k,v in os.environ.items() if not k.upper().startswith("NODE_")})
    if checked.returncode != 0:
        raise ValueError("Invalid register")
    return raw.decode()


class Store:
    def __init__(self, folder):
        folder = Path(folder).resolve()
        if folder == ROOT.parent or ROOT.parent in folder.parents:
            raise ValueError("Keep data outside the app directory")
        folder.mkdir(mode=0o700, parents=True, exist_ok=True)
        self.file = folder/"studio65.sqlite3"
        if self.file.is_symlink():
            raise ValueError("Unexpected symbolic link")
        with closing(self.connect()) as db, db:
            db.execute("BEGIN IMMEDIATE")
            version = db.execute("PRAGMA user_version").fetchone()[0]
            if version == 0:
                if db.execute("SELECT 1 FROM sqlite_master LIMIT 1").fetchone():
                    raise ValueError("Existing database has an unknown schema")
                db.execute("""CREATE TABLE snapshots (
                    name TEXT NOT NULL, revision INTEGER NOT NULL, updated TEXT NOT NULL,
                    payload TEXT NOT NULL, PRIMARY KEY(name,revision))""")
                db.execute("""CREATE TABLE log (
                    id INTEGER PRIMARY KEY, name TEXT NOT NULL, revision INTEGER NOT NULL,
                    updated TEXT NOT NULL, bytes INTEGER NOT NULL)""")
                db.execute("PRAGMA user_version=1")
                db.execute("PRAGMA application_id=1380079157")
            elif version != 1 or db.execute("PRAGMA application_id").fetchone()[0] != 1380079157:
                raise ValueError("Unknown schema. Original database left untouched")
            if db.execute("PRAGMA quick_check").fetchone()[0] != "ok":
                raise ValueError("Storage integrity check failed")

    def connect(self):
        db = sqlite3.connect(self.file,timeout=5)
        db.row_factory = sqlite3.Row
        return db

    def read(self, name, previous=False):
        with closing(self.connect()) as db:
            rows = db.execute("SELECT * FROM snapshots WHERE name=? ORDER BY revision DESC LIMIT 2", (name,)).fetchall()
        if previous and len(rows)<2:
            raise LookupError("No previous revision")
        if not rows:
            return dict(revision=0, data=None, updated=None, previous=False)
        row = rows[int(previous)]
        return dict(revision=row["revision"], data=json.loads(row["payload"]), updated=row["updated"],
                    previous=len(rows)>1 and not previous)

    def write(self, name, request):
        if not isinstance(request,dict) or set(request) != {"revision","data"} or type(request["revision"]) is not int:
            raise ValueError("Invalid envelope")
        expected = request["revision"]
        text = validate(name, request["data"])
        with closing(self.connect()) as db, db:
            db.execute("BEGIN IMMEDIATE")
            revision = db.execute("SELECT COALESCE(MAX(revision),0) FROM snapshots WHERE name=?", (name,)).fetchone()[0]
            if expected != revision:
                raise Conflict()
            now = dt.datetime.now(dt.timezone.utc).isoformat(timespec="milliseconds")
            args = (name, revision+1, now)
            db.execute("INSERT INTO snapshots VALUES (?,?,?,?)", (*args,text))
            db.execute("INSERT INTO log(name,revision,updated,bytes) VALUES(?,?,?,?)", (*args,len(text.encode())))
            # Retain the latest two snapshots per register, including the pre-import copy.
            db.execute("DELETE FROM snapshots WHERE name=? AND revision<?", (name,revision))
        return dict(revision=revision+1, updated=now, previous=revision>0, data=request["data"])

    def audit(self):
        with closing(self.connect()) as db:
            return [dict(row) for row in db.execute("SELECT name,revision,updated,bytes FROM log ORDER BY id DESC LIMIT 20")]

    def backup(self, target):
        with closing(self.connect()) as db, closing(sqlite3.connect(target)) as dest:
            db.backup(dest)
            if dest.execute("PRAGMA integrity_check").fetchone()[0] != "ok":
                raise ValueError("Invalid backup")
        return target.read_bytes()
