"""Private protection storage foundation. Not an HTTP service."""
import sqlite3
import time
from pathlib import Path

SCHEMA = """
CREATE TABLE IF NOT EXISTS protection_users (
    user_id TEXT PRIMARY KEY
);
CREATE TABLE IF NOT EXISTS protection_cooldown (
    user_id TEXT PRIMARY KEY REFERENCES protection_users(user_id),
    until_epoch INTEGER NOT NULL CHECK(until_epoch >= 0)
);
CREATE TABLE IF NOT EXISTS protection_assessments (
    id INTEGER PRIMARY KEY,
    user_id TEXT NOT NULL REFERENCES protection_users(user_id),
    created_epoch INTEGER NOT NULL,
    urge INTEGER NOT NULL CHECK(urge BETWEEN 0 AND 10),
    status TEXT NOT NULL CHECK(status IN ('stop','pause','review'))
);
CREATE INDEX IF NOT EXISTS protection_assessments_user_time
ON protection_assessments(user_id, created_epoch);
"""

class ProtectionStore:
    """Caller MUST supply identity from verified server authentication.
    Never expose directly to a browser or trust user_id from request bodies.
    Use a private database outside static roots and source checkout.
    """
    def __init__(self, path):
        self.path = Path(path).expanduser().resolve()
        self.path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        # Restrict a new file before SQLite opens it.
        import os
        fd = os.open(self.path, os.O_CREAT | os.O_RDWR, 0o600)
        os.close(fd)
        with self.connect() as db:
            db.executescript(SCHEMA)

    def connect(self):
        from contextlib import closing
        db = sqlite3.connect(self.path, timeout=10, isolation_level=None)
        db.execute("PRAGMA foreign_keys=ON")
        return closing(db)

    @staticmethod
    def _user(db, user_id):
        if not isinstance(user_id, str) or not user_id.strip() or len(user_id)>200:
            raise ValueError("Invalid authenticated identity")
        db.execute("INSERT OR IGNORE INTO protection_users VALUES (?)", (user_id,))

    def _extend(self, db, user_id, hours, extend=False):
        now = int(time.time())
        row = db.execute("SELECT until_epoch FROM protection_cooldown WHERE user_id=?", (user_id,)).fetchone()
        old = row[0] if row else 0
        end = max(now, old) + hours*3600 if extend else max(old, now+hours*3600)
        db.execute("INSERT INTO protection_cooldown VALUES (?,?) ON CONFLICT(user_id) DO UPDATE SET until_epoch=MAX(until_epoch,excluded.until_epoch)", (user_id,end))
        return end

    def pause(self, user_id, hours=24, extend=False):
        if type(hours) is not int or not 1 <= hours <= 8760:
            raise ValueError("Invalid duration")
        with self.connect() as db:
            db.execute("BEGIN IMMEDIATE")
            self._user(db,user_id)
            end = self._extend(db,user_id,hours,extend)
            db.commit()
            return end

    def status(self, user_id):
        with self.connect() as db:
            row = db.execute("SELECT until_epoch FROM protection_cooldown WHERE user_id=?", (user_id,)).fetchone()
        end = row[0] if row else 0
        return {"until_epoch":end,"remaining_seconds":max(0,end-int(time.time()))}

    def assess(self,user_id,answers,urge,custom=()):
        if type(urge) is not int or not 0<=urge<=10 or not isinstance(answers,(list,tuple)) or len(answers)!=6 or not isinstance(custom,(list,tuple)) or len(custom)>70 or any(x not in ('yes','no','unknown') for x in (*answers,*custom)):
            raise ValueError("Incomplete assessment")
        status = 'stop' if any(x!='no' for x in answers[:4]) or urge>=8 else 'pause' if any(x!='no' for x in (*answers,*custom)) or urge>=4 else 'review'
        with self.connect() as db:
            db.execute("BEGIN IMMEDIATE")
            self._user(db,user_id)
            db.execute("INSERT INTO protection_assessments(user_id,created_epoch,urge,status) VALUES (?,?,?,?)",(user_id,int(time.time()),urge,status))
            if status!='review':
                self._extend(db,user_id,24 if status=='stop' else 1)
            db.commit()
        return {"status":status,**self.status(user_id)}

    def history(self,user_id,limit=100):
        if type(limit) is not int or not 1<=limit<=1000:
            raise ValueError("Invalid limit")
        with self.connect() as db:
            return db.execute("SELECT created_epoch,urge,status FROM protection_assessments WHERE user_id=? ORDER BY created_epoch DESC,id DESC LIMIT ?",(user_id,limit)).fetchall()
