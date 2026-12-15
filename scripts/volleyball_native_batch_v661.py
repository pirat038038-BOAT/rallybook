"""Import explicitly selected native historical results across multiple dates.

Dry-run by default; no automatic bindings, source fetch, fixture creation or deployment.
All selected matches must pass existing V6.60 validation in one transaction.
"""
import argparse
import json
import sqlite3
from datetime import datetime,timezone,date
from pathlib import Path
from volleyball_native_adapter_v660 import plan,apply_planned
from volleyball_archive_import_v3 import read_archive

def integrate(conn,now,*,league_key,season_id,source_id,competition_external_id,
              season_external_id,batches,dry_run=True):
    if conn.in_transaction or type(dry_run) is not bool:raise ValueError("Clean connection and explicit dry-run required")
    if not isinstance(batches,list) or not 1<=len(batches)<=90:raise ValueError("Select 1–90 daily boards")
    days=set();selected=set();total=0
    for batch in batches:
        if not isinstance(batch,dict) or set(batch)!={"document","match_ids"}:raise ValueError("Invalid batch fields")
        doc=batch["document"];mids=batch["match_ids"]
        if not isinstance(doc,dict) or not isinstance(doc.get("date"),str):raise ValueError("Invalid board")
        day=doc["date"]
        if date.fromisoformat(day).isoformat()!=day or day in days:raise ValueError("Duplicate or invalid board date")
        days.add(day)
        if not isinstance(mids,list) or not mids or any(not isinstance(m,str) or not m for m in mids):raise ValueError("Explicit match IDs required")
        if len(set(mids))!=len(mids) or selected.intersection(mids):raise ValueError("Duplicate selected fixture")
        selected.update(mids);total+=len(mids)
        if total>5000:raise ValueError("Maximum 5000 selected fixtures")
    conn.execute("BEGIN IMMEDIATE")
    try:
        planned=[];canonical=set();by_day=[]
        for batch in sorted(batches,key=lambda b:b["document"]["date"]):
            rows=plan(conn,now,league_key=league_key,season_id=season_id,source_id=source_id,
                competition_external_id=competition_external_id,season_external_id=season_external_id,
                document=batch["document"],match_ids=batch["match_ids"])
            for mid,record,parts in rows:
                if mid in canonical:raise ValueError("Duplicate canonical fixture across boards")
                canonical.add(mid)
                planned.append((mid,record,parts))
            by_day.append({"date":batch["document"]["date"],"selected":len(rows)})
        result,sets,observations=apply_planned(conn,source_id,planned,now)
        if dry_run:conn.rollback()
        else:conn.commit()
        return {"version":"6.61","state":"validated" if dry_run else "applied","dryRun":dry_run,
            "leagueKey":league_key,"seasonId":season_id,"selected":total,"days":by_day,
            "updatedOrPlanned":result["updated"],"retained":result["retained"],
            "setScoresAddedOrPlanned":sets,"setObservationsAddedOrPlanned":observations,
            "note":"Reviewed existing fixtures only; all dates validated and applied atomically. Counts do not establish official season coverage."}
    except Exception:
        conn.rollback()
        raise

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--db",type=Path,required=True)
    p.add_argument("--manifest",type=Path,required=True)
    p.add_argument("--now",default=datetime.now(timezone.utc).isoformat())
    p.add_argument("--apply",action="store_true")
    a=p.parse_args()
    if not a.db.is_file() or not a.manifest.is_file():p.error("Existing database and manifest required")
    if a.manifest.stat().st_size>2*1024*1024:p.error("Manifest too large")
    manifest=json.loads(a.manifest.read_text(encoding="utf-8"))
    fields={"league_key","season_id","source_id","competition_external_id","season_external_id","boards"}
    if not isinstance(manifest,dict) or set(manifest)!=fields:p.error("Invalid manifest fields")
    entries=manifest.pop("boards")
    if not isinstance(entries,list) or not 1<=len(entries)<=90:p.error("Select 1–90 boards")
    batches=[]
    for entry in entries:
        if not isinstance(entry,dict) or set(entry)!={"path","match_ids"}:p.error("Invalid board entry")
        batches.append({"document":read_archive(a.manifest.parent/entry["path"]),"match_ids":entry["match_ids"]})
    conn=sqlite3.connect(a.db.resolve().as_uri()+"?mode=rw",uri=True)
    try:print(json.dumps(integrate(conn,a.now,batches=batches,dry_run=not a.apply,**manifest),ensure_ascii=False,indent=2))
    finally:conn.close()

if __name__=="__main__":main()
