"""Recover completed results from local Rallybook archives using reviewed IDs only.
No requests, automatic identity binding, schedule changes or archive writes.
"""
import argparse
import json
import sqlite3
from collections import Counter
from datetime import datetime, timezone, timedelta
from pathlib import Path
from volleyball_archive_import_v3 import read_archive, _external, _number, verified_sets
from volleyball_historical_results_v6 import import_results, migrate
from volleyball_priority_mapping_v6 import mapping
from volleyball_source_integration_v2 import resolve, _source, _stamp
from volleyball_season_round_v6 import latest_round

def recovery(conn,registry_key,source_id,external_season_id,document,*,now,dry_run=True):
    """Each accepted fixture is atomic; report failures independently."""
    if conn.in_transaction or type(dry_run) is not bool:raise ValueError("Clean connection required")
    clock=_stamp(now)
    _source(conn,source_id)
    eligible=[r for r in mapping(conn)["rows"] if r["key"]==registry_key and r["state"]=="bound"]
    if len(eligible)!=1 or source_id not in {b["sourceId"] for b in eligible[0]["approved_bindings"]}:raise PermissionError("Priority league/source not approved")
    sid=resolve(conn,source_id,"season",external_season_id)
    if sid not in {s["id"] for s in eligible[0]["seasons"]}:raise ValueError("Season mismatch")
    provider=conn.execute("SELECT name FROM vb2_sources WHERE id=?",(source_id,)).fetchone()[0]
    if document.get("sport")!="volleyball" or not isinstance(document.get("matches"),list):raise ValueError("Invalid archive")
    rows=[r for r in document["matches"] if isinstance(r,dict) and r.get("provider")==provider]
    ids=Counter(r["id"] for r in rows if isinstance(r.get("id"),str))
    counts=Counter();details=[]
    for r in rows:
        if r.get("status")!="completed":counts["not_completed"]+=1;continue
        external=r.get("id")
        state="review_required"
        try:
            if not isinstance(external,str) or ids[external]!=1:raise ValueError("Duplicate or missing archive ID")
            mid=resolve(conn,source_id,"match",external)
            if mid is None:
                counts["unbound_match"]+=1;continue
            m=conn.execute("SELECT season_id,start_utc,home_id,away_id FROM vb2_matches WHERE id=?",(mid,)).fetchone()
            if m[0]!=sid:counts["other_season"]+=1;continue
            if r.get("sourceConflicts") or r.get("periodScoreConflict"):raise ValueError("Source conflict")
            start,seen=_stamp(r["start"]),_stamp(r["checkedAt"])
            if _stamp(m[1])!=start or not start<=seen<=clock:raise ValueError("Time conflict")
            if (start+timedelta(hours=7)).date().isoformat()!=document.get("date") or r.get("date")!=document.get("date"):raise ValueError("Bangkok date conflict")
            if r.get("gender")!={"M":"men","W":"women"}[eligible[0]["gender"]] or r.get("discipline")!="teams":raise ValueError("Scope conflict")
            home,away=_external(r["aId"]),_external(r["bId"])
            if (resolve(conn,source_id,"team",home),resolve(conn,source_id,"team",away))!=tuple(m[2:4]):raise ValueError("Team orientation conflict")
            score=r["score"]
            if not isinstance(score,list) or len(score)!=2:raise ValueError("Missing final score")
            h,a=map(_number,score)
            record={"external_id":external,"home_external_id":home,"away_external_id":away,
                    "status":"completed","start_utc":r["start"],"observed_at":r["checkedAt"],
                    "evidence_url":r["source"],"home_sets":h,"away_sets":a,
                    "winner":r.get("winner"),"period_scores":r.get("periodScores")}
            result=import_results(conn,registry_key,source_id,external_season_id,[record],now=now,dry_run=dry_run)
            state="eligible" if dry_run else "applied"
            counts[state]+=1
            counts["sets_added_or_planned"]+=result["set_scores_added"]
            counts["results_updated_or_planned"]+=result["updated"]
        except (ValueError,TypeError,KeyError,PermissionError,sqlite3.IntegrityError) as error:
            counts["review_required"]+=1
            if len(details)<200:details.append({"external_id":external if isinstance(external,str) else None,"error":str(error)[:250]})
    return {"version":"6.15","registry_key":registry_key,"season_id":sid,"source_id":source_id,
            "date":document.get("date"),"dry_run":dry_run,"provider_rows":len(rows),"counts":dict(counts),"review_sample":details,
            "note":"Only reviewed existing match IDs; unbound fixtures require separate identity review. Dry run counts are per archive."}

def pct(n,d):
    return {"present":n,"applicable_stored":d,"percent":round(100*n/d,2) if d else None}

def coverage(conn,now):
    clock=_stamp(now)
    tables={r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    out=[]
    for league in mapping(conn)["rows"]:
        for season in league["seasons"] or [{"id":None,"label":None}]:
            sid=season["id"]
            rows=list(conn.execute("SELECT id,start_utc,status,home_sets,away_sets FROM vb2_matches WHERE season_id=?",(sid,))) if sid else []
            complete=[];valid_times=rounds=sets_ok=0
            for mid,start,status,h,a in rows:
                try:
                    t=_stamp(start)
                    valid_times+=1
                except (ValueError,TypeError,AttributeError,OverflowError):t=None
                if latest_round(conn,mid,now) is not None:rounds+=1
                if status=="completed" and t is not None and t<=clock:
                    complete.append((mid,h,a,t))
                    if type(h) is int and type(a) is int and max(h,a)==3 and 0<=min(h,a)<3:
                        raw=list(conn.execute("SELECT set_no,home_points,away_points FROM vb2_set_scores WHERE match_id=? ORDER BY set_no",(mid,)))
                        try:
                            if [r[0] for r in raw]==list(range(1,h+a+1)) and verified_sets([[r[1] for r in raw],[r[2] for r in raw]],h,a,"indoor"):sets_ok+=1
                        except ValueError:pass
            finals=sum(type(h) is int and type(a) is int and max(h,a)==3 and 0<=min(h,a)<3 for _,h,a,_ in complete)
            proofs=0
            if {"vb2_result_observations","vb2_binding_reviews"}<=tables:
                for mid,h,a,t in complete:
                    if type(h) is not int or type(a) is not int or max(h,a)!=3 or not 0<=min(h,a)<3:continue
                    seen=conn.execute("""SELECT o.observed_at FROM vb2_result_observations o JOIN vb2_sources z ON z.id=o.source_id
                      JOIN vb2_source_records b ON b.source_id=o.source_id AND b.entity_type='match' AND b.canonical_id=o.match_id
                      JOIN vb2_binding_reviews r USING(source_id,entity_type,external_id)
                      WHERE o.match_id=? AND o.home_sets=? AND o.away_sets=? AND z.import_permission IN ('owned','licensed','open_license') AND trim(z.permission_note)<>''""",(mid,h,a))
                    if any(t<=_stamp(v[0])<clock for v in seen):proofs+=1
            out.append({"key":league["key"],"country":league["country"],"gender":league["gender"],"league":league["league"],"mapping_state":league["state"],
                "season":season["label"],"season_id":sid,"stored_matches":len(rows),"completed_dated":len(complete),
                "columns":{"start_utc":pct(valid_times,len(rows)),"round":pct(rounds,len(rows)),"final_score":pct(finals,len(complete)),
                "set_scores":pct(sets_ok,len(complete)),"result_evidence":pct(proofs,len(complete))}})
    return {"version":"6.15","as_of":clock.isoformat(),"target_percent":90,"rows":out,
            "note":"Denominators are stored fixtures only, not official season totals. Missing dates and unmapped leagues prevent global coverage claims."}

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--db",type=Path,required=True)
    p.add_argument("--now",default=datetime.now(timezone.utc).isoformat())
    p.add_argument("--initialize",action="store_true",help="Explicitly create required result tables")
    p.add_argument("--apply",action="store_true",help="Commit approved archive recovery")
    p.add_argument("--league");p.add_argument("--source",type=int);p.add_argument("--season")
    p.add_argument("archives",nargs="*",type=Path)
    a=p.parse_args()
    if not a.db.is_file():p.error("Existing database required")
    if a.archives and (not a.league or not a.source or not a.season):p.error("Archives require league/source/season")
    if a.apply and not a.archives:p.error("--apply requires archives")
    conn=sqlite3.connect(a.db.resolve().as_uri()+"?mode=rw" if a.archives or a.initialize else a.db.resolve().as_uri()+"?mode=ro",uri=True)
    try:
        conn.execute("PRAGMA foreign_keys=ON")
        if a.initialize:migrate(conn)
        reports=[recovery(conn,a.league,a.source,a.season,read_archive(path),now=a.now,dry_run=not a.apply) for path in a.archives]
        print(json.dumps({"recovery":reports,"coverage":coverage(conn,a.now)},ensure_ascii=False,indent=2))
    finally:conn.close()
if __name__=="__main__":main()
