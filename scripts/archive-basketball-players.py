"""Offline player directory from explicitly authorized retained NBA player pages.

Input is a local envelope containing BALLDONTLIE NBA /v1/players data and the
actual observation timestamp. No network, credentials or public outputs.
Team observations are not confirmed transfers or complete season rosters.
"""
import argparse
from collections import Counter
from contextlib import closing
import datetime as dt
import hashlib
import json
import os
from pathlib import Path
import sqlite3
import tempfile

ROOT=Path(__file__).resolve().parents[1]
APP_ID=0x52425031
SCHEMA="""
CREATE TABLE IF NOT EXISTS player_observation(
 player_id INTEGER NOT NULL, observed_at TEXT NOT NULL,
 first_name TEXT NOT NULL, last_name TEXT NOT NULL, position TEXT,
 team_id INTEGER, team_name TEXT, digest TEXT NOT NULL,
 PRIMARY KEY(player_id,observed_at)
);
CREATE VIEW IF NOT EXISTS player_directory AS
SELECT p.* FROM player_observation p
WHERE NOT EXISTS (SELECT 1 FROM player_observation q
 WHERE q.player_id=p.player_id AND q.observed_at>p.observed_at);
CREATE VIEW IF NOT EXISTS player_team_history AS
SELECT player_id,observed_at,team_id,team_name,
 LAG(team_id) OVER(PARTITION BY player_id ORDER BY observed_at) AS previous_observed_team_id
FROM player_observation WHERE team_id IS NOT NULL;
"""

def instant(v):
    if not isinstance(v,str):raise ValueError("timestamp required")
    t=dt.datetime.fromisoformat(v.replace("Z","+00:00"))
    if t.tzinfo is None:raise ValueError("timezone required")
    return t.astimezone(dt.timezone.utc)

def label(v):
    return v.strip() if isinstance(v,str) and 0<len(v.strip())<=250 else None

def positive(v):
    return type(v) is int and 0<v<2**63

def normalize(doc,now):
    if (not isinstance(doc,dict) or doc.get("provider")!="BALLDONTLIE"
            or doc.get("scope")!="nba" or doc.get("endpoint")!="/v1/players"):
        raise ValueError("unsupported source scope")
    stamp=instant(doc.get("observedAt"))
    if stamp>now:raise ValueError("future observation")
    payload=doc.get("payload")
    if not isinstance(payload,dict) or not isinstance(payload.get("data"),list):
        raise ValueError("invalid player page")
    rows=payload["data"]
    if len(rows)>100:raise ValueError("page exceeds supported limit")
    ids=Counter(r["id"] for r in rows if isinstance(r,dict) and positive(r.get("id")))
    clean=[];rejected=0
    for r in rows:
        if not isinstance(r,dict) or not positive(r.get("id")) or ids[r["id"]]!=1:
            rejected+=1;continue
        first,last=label(r.get("first_name")),label(r.get("last_name"))
        if not first or not last:
            rejected+=1;continue
        team=r.get("team")
        if team is None:tid=name=None
        elif isinstance(team,dict) and positive(team.get("id")) and label(team.get("full_name")):
            tid,name=team["id"],label(team["full_name"])
        else:
            rejected+=1;continue
        values=(r["id"],stamp.isoformat(timespec="microseconds"),first,last,label(r.get("position")),tid,name)
        digest=hashlib.sha256(json.dumps(values,ensure_ascii=False,separators=(",",":")).encode()).hexdigest()
        clean.append((*values,digest))
    return clean,rejected

def archive(doc,output,now=None):
    rows,rejected=normalize(doc,now or dt.datetime.now(dt.timezone.utc))
    output=Path(output).resolve()
    if output.is_relative_to(ROOT) or output.suffix not in (".sqlite",".sqlite3",".db"):
        raise ValueError("private SQLite path outside repository required")
    output.parent.mkdir(parents=True,exist_ok=True)
    existing=output.exists()
    if not existing:
        fd=os.open(output,os.O_CREAT|os.O_EXCL|os.O_WRONLY,0o600)
        os.close(fd)
    result={"received":len(rows)+rejected,"rejected":rejected,"added":0,"existing":0,"conflicts":0}
    with closing(sqlite3.connect(output)) as db:
        if existing and db.execute("PRAGMA application_id").fetchone()[0]!=APP_ID:
            raise ValueError("refusing unrelated database")
        db.execute("PRAGMA application_id="+str(APP_ID))
        db.executescript(SCHEMA)
        with db:
            db.execute("BEGIN IMMEDIATE")
            for row in rows:
                old=db.execute("SELECT digest FROM player_observation WHERE player_id=? AND observed_at=?",row[:2]).fetchone()
                if old:
                    result["existing" if old[0]==row[-1] else "conflicts"]+=1
                    continue
                db.execute("INSERT INTO player_observation VALUES (?,?,?,?,?,?,?,?)",row)
                result["added"]+=1
            if db.execute("PRAGMA quick_check").fetchone()[0]!="ok":
                raise ValueError("integrity check failed")
        result["players"]=db.execute("SELECT COUNT(*) FROM player_directory").fetchone()[0]
    return result

def self_test():
    now=instant("2026-12-08T12:00:00Z")
    row={"id":1,"first_name":"Example","last_name":"Player","position":"G",
         "team":{"id":10,"full_name":"Team A"}}
    doc={"provider":"BALLDONTLIE","scope":"nba","endpoint":"/v1/players",
         "observedAt":"2026-12-06T01:00:00Z","payload":{"data":[row]}}
    with tempfile.TemporaryDirectory() as tmp:
        out=Path(tmp)/"players.sqlite"
        assert archive(doc,out,now)["added"]==1
        assert archive(doc,out,now)["existing"]==1
        row["team"]={"id":20,"full_name":"Team B"}
        assert archive(doc,out,now)["conflicts"]==1
        doc["observedAt"]="2026-12-07T01:00:00Z"
        assert archive(doc,out,now)["added"]==1
        doc["observedAt"]="2026-12-08T01:00:00Z"
        doc["payload"]["data"]=[row,row]
        assert archive(doc,out,now)["rejected"]==2
        with closing(sqlite3.connect(out)) as db:
            assert db.execute("SELECT team_id FROM player_directory").fetchone()==(20,)
            assert db.execute("SELECT team_id,previous_observed_team_id FROM player_team_history ORDER BY observed_at").fetchall()==[(10,None),(20,10)]
        doc["observedAt"]="2027-01-01T00:00:00Z"
        try:archive(doc,out,now)
        except ValueError:pass
        else:raise AssertionError("future timestamp accepted")
    print("player observation archive self-test passed")

if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--input",type=Path)
    p.add_argument("--output",type=Path)
    p.add_argument("--self-test",action="store_true")
    a=p.parse_args()
    if a.self_test:self_test()
    elif a.input and a.output:
        if a.input.resolve()==a.output.resolve():p.error("input and output must differ")
        with a.input.open(encoding="utf-8") as f:doc=json.load(f)
        report=archive(doc,a.output)
        print(json.dumps(report))
        if report["rejected"] or report["conflicts"]:raise SystemExit(1)
    else:p.error("--input and --output required")
