"""Archive retained provider standings observations locally, without API calls.

No publication, no canonical match rank changes, no reconstructed past tables.
Use a private database outside the repository and only when authorized to retain
the provider data. One snapshot per provider league/season/actual checkedAt.
"""
import argparse
from contextlib import closing
import datetime as dt
import gzip
import hashlib
import json
import os
from pathlib import Path
import re
import sqlite3
import tempfile

ROOT=Path(__file__).resolve().parents[1]
APP_ID=0x52425331
SOURCE="https://api-sports.io/sports/basketball"
FIELDS=("played","wins","losses","leaguePoints","pointsFor","pointsAgainst")
SCHEMA="""
CREATE TABLE IF NOT EXISTS snapshot(
 league_id TEXT NOT NULL, season TEXT NOT NULL, observed_at TEXT NOT NULL,
 digest TEXT NOT NULL, PRIMARY KEY(league_id,season,observed_at)
);
CREATE TABLE IF NOT EXISTS standing(
 league_id TEXT NOT NULL, season TEXT NOT NULL, observed_at TEXT NOT NULL,
 stage TEXT NOT NULL, group_name TEXT NOT NULL, team_id TEXT NOT NULL,
 team_name TEXT NOT NULL, rank INTEGER NOT NULL, played INTEGER,
 wins INTEGER, losses INTEGER, league_points INTEGER, points_for INTEGER,
 points_against INTEGER, form TEXT,
 PRIMARY KEY(league_id,season,observed_at,stage,group_name,team_id),
 FOREIGN KEY(league_id,season,observed_at)
 REFERENCES snapshot(league_id,season,observed_at)
);
CREATE VIEW IF NOT EXISTS snapshot_directory AS
SELECT league_id,season,observed_at,COUNT(*) AS team_rows
FROM standing GROUP BY league_id,season,observed_at;
CREATE INDEX IF NOT EXISTS standing_team_history ON standing(league_id,season,team_id,observed_at);
"""

def instant(value):
    if not isinstance(value,str): raise ValueError("timestamp")
    t=dt.datetime.fromisoformat(value.replace("Z","+00:00"))
    if t.tzinfo is None: raise ValueError("timezone")
    return t.astimezone(dt.timezone.utc)

def text(value):
    if not isinstance(value,str) or not value.strip(): raise ValueError("missing text")
    return value

def number(value, positive=False):
    if value is None and not positive:return None
    if type(value) is not int or not int(positive)<=value<=1000000:
        raise ValueError("invalid numeric field")
    return value

def normalize(doc, lid, season, now):
    if (not isinstance(doc,dict) or doc.get("provider")!="API-Basketball"
        or doc.get("source")!=SOURCE or doc.get("sourceOnly") is not True
        or doc.get("leagueId")!=lid or doc.get("season")!=season
        or not re.fullmatch(r"[1-9][0-9]{0,11}",lid)
        or not re.fullmatch(r"20[0-9]{2}(?:-20[0-9]{2})?",season)
        or doc.get("status") not in ("ok","empty","plan_restricted")):
        raise ValueError("invalid scope")
    tables=doc.get("tables")
    if not isinstance(tables,list):raise ValueError("invalid tables")
    if not tables:return None
    checked=instant(doc.get("checkedAt"))
    attempted=instant(doc.get("attemptedAt"))
    if not checked<=attempted<=now:raise ValueError("invalid observation chronology")
    rows=[];seen=set();groups=set()
    for table in tables:
        stage,group=text(table["stage"]),text(table["group"])
        if (stage,group) in groups:raise ValueError("duplicate table scope")
        groups.add((stage,group))
        if not isinstance(table["rows"],list) or not table["rows"]:raise ValueError("empty table")
        for r in table["rows"]:
            tid=text(r["teamId"]);name=text(r["name"])
            key=(stage,group,tid)
            if not re.fullmatch(r"[1-9][0-9]*",tid) or key in seen:
                raise ValueError("ambiguous team ID")
            seen.add(key)
            rank=number(r["rank"],True)
            stats=[number(r.get(k)) for k in FIELDS]
            if all(v is not None for v in stats[:3]) and stats[1]+stats[2]!=stats[0]:
                raise ValueError("played mismatch")
            form=r.get("form")
            if form is not None and (not isinstance(form,str) or len(form)>30 or any(v not in "WL" for v in form)):
                raise ValueError("invalid form")
            rows.append((stage,group,tid,name,rank,*stats,form))
    rows.sort(key=lambda r:r[:3])
    stamp=checked.isoformat(timespec="microseconds")
    digest=hashlib.sha256(json.dumps(rows,ensure_ascii=False,separators=(",",":")).encode()).hexdigest()
    return stamp,digest,rows

def archive(dist, output, now=None):
    now=now or dt.datetime.now(dt.timezone.utc)
    dist,output=Path(dist).resolve(),Path(output).resolve()
    if output.is_relative_to(ROOT) or output.is_relative_to(dist):
        raise ValueError("use a private database outside repository and source data")
    if output.suffix not in (".sqlite",".sqlite3",".db"):raise ValueError("SQLite filename required")
    output.parent.mkdir(parents=True,exist_ok=True)
    result={"files":0,"addedSnapshots":0,"addedRows":0,"existingSnapshots":0,
            "noObservation":0,"invalidFiles":0,"conflicts":0}
    existing=output.exists()
    if not existing:
        fd=os.open(output,os.O_CREAT|os.O_EXCL|os.O_WRONLY,0o600)
        os.close(fd)
    with closing(sqlite3.connect(output)) as db:
        app=db.execute("PRAGMA application_id").fetchone()[0]
        if existing and app!=APP_ID:raise ValueError("refusing unrelated database")
        db.execute("PRAGMA foreign_keys=ON")
        db.execute("PRAGMA application_id="+str(APP_ID))
        db.executescript(SCHEMA)
        with db:
            db.execute("BEGIN IMMEDIATE")
            for p in sorted((dist/"basketball-api"/"standings").glob("*/*.json.gz")):
                result["files"]+=1
                lid,season=p.parent.name,p.name[:-8]
                try:
                    with gzip.open(p,"rt",encoding="utf-8") as f:doc=json.load(f)
                    parsed=normalize(doc,lid,season,now)
                except (OSError,EOFError,ValueError,KeyError,TypeError,AttributeError):
                    result["invalidFiles"]+=1;continue
                if parsed is None:
                    result["noObservation"]+=1;continue
                stamp,digest,rows=parsed
                key=(lid,season,stamp)
                old=db.execute("SELECT digest FROM snapshot WHERE league_id=? AND season=? AND observed_at=?",key).fetchone()
                if old:
                    result["existingSnapshots" if old[0]==digest else "conflicts"]+=1
                    continue
                db.execute("INSERT INTO snapshot VALUES (?,?,?,?)",(*key,digest))
                db.executemany("INSERT INTO standing VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                               [(*key,*row) for row in rows])
                result["addedSnapshots"]+=1;result["addedRows"]+=len(rows)
            if db.execute("PRAGMA quick_check").fetchone()[0]!="ok" or db.execute("PRAGMA foreign_key_check").fetchone():
                raise ValueError("archive integrity failure")
        result["totalSnapshots"]=db.execute("SELECT COUNT(*) FROM snapshot").fetchone()[0]
    return result

def self_test():
    with tempfile.TemporaryDirectory() as tmp:
        root=Path(tmp);dist=root/"dist";out=root/"private.sqlite"
        p=dist/"basketball-api"/"standings"/"1"/"2026-2027.json.gz"
        p.parent.mkdir(parents=True)
        doc={"provider":"API-Basketball","source":SOURCE,"sourceOnly":True,
             "leagueId":"1","season":"2026-2027","checkedAt":"2026-12-06T01:00:00Z",
             "attemptedAt":"2026-12-06T02:00:00Z","status":"ok",
             "tables":[{"stage":"Regular","group":"East","rows":[{"teamId":"10","name":"A",
                 "rank":1,"played":3,"wins":2,"losses":1}]}]}
        now=instant("2026-12-08T00:00:00Z")
        def write():
            with gzip.open(p,"wt",encoding="utf-8") as f:json.dump(doc,f)
        write();assert archive(dist,out,now)["addedSnapshots"]==1
        doc["attemptedAt"]="2026-12-07T00:00:00Z";doc["status"]="plan_restricted"
        write();assert archive(dist,out,now)["existingSnapshots"]==1
        doc["tables"][0]["rows"][0]["rank"]=2
        write();assert archive(dist,out,now)["conflicts"]==1
        doc["checkedAt"]="2026-12-07T00:00:00Z";doc["status"]="ok"
        write();assert archive(dist,out,now)["totalSnapshots"]==2
        doc["tables"][0]["rows"][0]["wins"]=5
        write();assert archive(dist,out,now)["invalidFiles"]==1
        p.unlink();assert archive(dist,out,now)["totalSnapshots"]==2
        with closing(sqlite3.connect(out)) as db:
            assert db.execute("SELECT rank FROM standing ORDER BY observed_at").fetchall()==[(1,),(2,)]
    print("standing archive self-test passed")

if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--dist",type=Path,default=ROOT/"dist")
    p.add_argument("--output",type=Path)
    p.add_argument("--self-test",action="store_true")
    a=p.parse_args()
    if a.self_test:self_test()
    elif a.output:
        result=archive(a.dist,a.output)
        print(json.dumps(result))
        if result["invalidFiles"] or result["conflicts"]:raise SystemExit(1)
    else:p.error("--output or --self-test required")
