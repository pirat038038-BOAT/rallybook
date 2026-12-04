"""Private protection storage foundation. Not an HTTP service."""
import json
import math
from datetime import date, datetime, timezone, timedelta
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
CREATE TABLE IF NOT EXISTS protection_private_notes (
    user_id TEXT NOT NULL REFERENCES protection_users(user_id),
    section TEXT NOT NULL CHECK(section IN ('rules','journal','plans','fmea','capa','reminders')),
    payload TEXT NOT NULL,
    revision INTEGER NOT NULL CHECK(revision > 0),
    updated_epoch INTEGER NOT NULL,
    PRIMARY KEY(user_id,section)
);
CREATE TABLE IF NOT EXISTS protection_daily (
    user_id TEXT NOT NULL REFERENCES protection_users(user_id),
    day TEXT NOT NULL,
    payload TEXT NOT NULL,
    revision INTEGER NOT NULL CHECK(revision > 0),
    PRIMARY KEY(user_id,day)
);
CREATE TABLE IF NOT EXISTS protection_commitments (
    user_id TEXT NOT NULL REFERENCES protection_users(user_id),
    day TEXT NOT NULL,
    payload TEXT NOT NULL,
    revision INTEGER NOT NULL CHECK(revision > 0),
    PRIMARY KEY(user_id,day)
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

    def assess(self,user_id,answers,urge,custom=(),factor_ids=()):
        if type(urge) is not int or not 0<=urge<=10 or not isinstance(answers,(list,tuple)) or len(answers)!=6 or not isinstance(custom,(list,tuple)) or len(custom)>230 or any(x not in ('yes','no','unknown') for x in (*answers,*custom)):
            raise ValueError("Incomplete assessment")
        valid_ids={f"{group}-{i}" for group in ("emotion","thinking","money","trigger","life") for i in range(1,41)}
        critical_ids={"money-1","money-3","money-4","money-5","money-6","life-7"} | {f"money-{i}" for i in range(9,22)}
        if not isinstance(factor_ids,(list,tuple)) or len(factor_ids)>len(custom) or any(not isinstance(x,str) or x not in valid_ids for x in factor_ids) or len(set(factor_ids))!=len(factor_ids):
            raise ValueError("Invalid risk factor identifiers")
        critical=any(x in critical_ids and custom[i]!="no" for i,x in enumerate(factor_ids))
        status = 'stop' if critical or any(x!='no' for x in answers[:4]) or urge>=8 else 'pause' if any(x!='no' for x in (*answers,*custom)) or urge>=4 else 'review'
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

    SECTIONS = frozenset(("rules","journal","plans","fmea","capa","reminders"))

    def read_notes(self,user_id,section):
        if section not in self.SECTIONS:
            raise ValueError("Invalid section")
        with self.connect() as db:
            row=db.execute("SELECT payload,revision,updated_epoch FROM protection_private_notes WHERE user_id=? AND section=?",(user_id,section)).fetchone()
        return {"text":json.loads(row[0]),"revision":row[1],"updated_epoch":row[2]} if row else {"text":"","revision":0,"updated_epoch":None}

    def write_notes(self,user_id,section,text,revision):
        if section not in self.SECTIONS or not isinstance(text,str) or len(text)>4000 or type(revision) is not int or revision<0:
            raise ValueError("Invalid note")
        # Revision is checked inside the write transaction to prevent stale overwrites.
        payload=json.dumps(text,ensure_ascii=True)
        with self.connect() as db:
            db.execute("BEGIN IMMEDIATE")
            self._user(db,user_id)
            row=db.execute("SELECT revision FROM protection_private_notes WHERE user_id=? AND section=?",(user_id,section)).fetchone()
            current=row[0] if row else 0
            if revision!=current:
                db.rollback()
                raise RevisionConflict("Reload latest revision")
            now=int(time.time())
            db.execute("INSERT INTO protection_private_notes VALUES (?,?,?,?,?) ON CONFLICT(user_id,section) DO UPDATE SET payload=excluded.payload,revision=excluded.revision,updated_epoch=excluded.updated_epoch",(user_id,section,payload,current+1,now))
            db.commit()
        return {"text":text,"revision":current+1,"updated_epoch":now}

    DAILY_FIELDS = ("free","money","control","triggers","activity","review")

    @staticmethod
    def _day(value):
        if not isinstance(value,str) or len(value)!=10 or date.fromisoformat(value).isoformat()!=value:
            raise ValueError("Invalid date")
        return value

    def daily_history(self,user_id,start,end):
        self._day(start)
        self._day(end)
        if start>end or (date.fromisoformat(end)-date.fromisoformat(start)).days>366:
            raise ValueError("Invalid date range")
        with self.connect() as db:
            rows=db.execute("SELECT payload,revision FROM protection_daily WHERE user_id=? AND day BETWEEN ? AND ? ORDER BY day",(user_id,start,end)).fetchall()
        return [{**json.loads(payload),"revision":revision} for payload,revision in rows]

    def save_daily(self,user_id,row,revision):
        if not isinstance(row,dict) or set(row)!={"date","urge","saved","note",*self.DAILY_FIELDS} or type(revision) is not int or revision<0:
            raise ValueError("Invalid daily record")
        day=self._day(row["date"])
        today=datetime.now(timezone(timedelta(hours=7))).date().isoformat()
        if day>today or type(row["urge"]) is not int or not 0<=row["urge"]<=10 or type(row["saved"]) not in (int,float) or not 0<=row["saved"]<=1e8 or not math.isfinite(row["saved"]) or not isinstance(row["note"],str) or len(row["note"])>500 or any(row[k] not in ("yes","no","unknown") for k in self.DAILY_FIELDS):
            raise ValueError("Invalid daily values")
        status="stop" if row["urge"]>=8 or row["money"]!="yes" or row["control"]!="yes" else "pause" if row["urge"]>=4 or any(row[k]!="yes" for k in self.DAILY_FIELDS) else "review"
        with self.connect() as db:
            db.execute("BEGIN IMMEDIATE")
            self._user(db,user_id)
            existing=db.execute("SELECT revision FROM protection_daily WHERE user_id=? AND day=?",(user_id,day)).fetchone()
            current=existing[0] if existing else 0
            if current!=revision:
                db.rollback()
                raise RevisionConflict("Reload daily record")
            db.execute("INSERT INTO protection_daily VALUES (?,?,?,?) ON CONFLICT(user_id,day) DO UPDATE SET payload=excluded.payload,revision=excluded.revision",(user_id,day,json.dumps(row,ensure_ascii=True),current+1))
            if status!="review":
                self._extend(db,user_id,24 if status=="stop" else 1)
            db.commit()
        return {"record":{**row,"revision":current+1},"status":status,**self.status(user_id)}

    def commitment_history(self,user_id,start,end):
        self._day(start)
        self._day(end)
        if start>end or (date.fromisoformat(end)-date.fromisoformat(start)).days>366:
            raise ValueError("Invalid date range")
        with self.connect() as db:
            rows=db.execute("SELECT payload,revision FROM protection_commitments WHERE user_id=? AND day BETWEEN ? AND ? ORDER BY day",(user_id,start,end)).fetchall()
        return [{**json.loads(payload),"revision":revision} for payload,revision in rows]

    def save_commitment(self,user_id,row,revision):
        if not isinstance(row,dict) or set(row)!={"date","done","note"} or type(revision) is not int or revision<0:
            raise ValueError("Invalid commitment record")
        day=self._day(row["date"])
        if day>datetime.now(timezone(timedelta(hours=7))).date().isoformat() or not isinstance(row["done"],list) or len(row["done"])!=6 or any(type(x) is not bool for x in row["done"]) or not isinstance(row["note"],str) or len(row["note"])>500:
            raise ValueError("Invalid commitment values")
        with self.connect() as db:
            db.execute("BEGIN IMMEDIATE")
            self._user(db,user_id)
            existing=db.execute("SELECT revision FROM protection_commitments WHERE user_id=? AND day=?",(user_id,day)).fetchone()
            current=existing[0] if existing else 0
            if current!=revision:
                db.rollback()
                raise RevisionConflict("Reload commitment record")
            db.execute("INSERT INTO protection_commitments VALUES (?,?,?,?) ON CONFLICT(user_id,day) DO UPDATE SET payload=excluded.payload,revision=excluded.revision",(user_id,day,json.dumps(row,ensure_ascii=True),current+1))
            db.commit()
        return {"record":{**row,"revision":current+1}}

class RevisionConflict(Exception):
    pass
