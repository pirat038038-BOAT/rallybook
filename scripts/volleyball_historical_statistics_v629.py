"""Read-only historical statistics audit over stored Priority A fixtures."""
import argparse
import json
import sqlite3
from collections import Counter,defaultdict
from datetime import datetime,timezone
from pathlib import Path
from urllib.parse import urlsplit
from volleyball_priority_mapping_v6 import mapping
from volleyball_source_integration_v2 import _stamp
from volleyball_database_center import _rows
from volleyball_archive_import_v3 import verified_sets
from volleyball_team_stats_v6 import METRICS as TEAM_METRICS,clean as clean_team
from volleyball_player_stats_v6 import clean_metrics
from volleyball_player_statistics_v2 import METRICS as PLAYER_METRICS
from volleyball_lineups_v6 import lineups
from volleyball_rally_history_v6 import history

WINDOWS=(5,10,15,20,25)
TABLES=("vb2_result_observations","vb6_set_score_observations","vb2_player_match_stats",
        "vb6_team_stats","vb6_lineup_snapshots","vb6_rally_snapshots")

def metric(a,n):
    return {"present":a,"applicable_stored":n,"coverage_percent":round(100*a/n,2) if n else None,
            "additional_needed":max(0,(9*n+9)//10-a) if n else None}

def valid_time(value):
    try:return _stamp(value)
    except (TypeError,ValueError,AttributeError,OverflowError):return None

def evidence(row,start,clock):
    seen=valid_time(row.get("observed_at"))
    try:
        url=urlsplit(row.get("evidence_url") or "")
        return bool(seen and start<=seen<clock and url.scheme=="https" and url.hostname and not url.username and not url.password)
    except (TypeError,ValueError):return False

def season_audit(conn,sid,source_ids,clock,tables):
    matches=_rows(conn,"""SELECT m.*,c.gender,c.discipline,h.gender AS hg,h.discipline AS hd,
         a.gender AS ag,a.discipline AS ad FROM vb2_matches m JOIN vb2_seasons s ON s.id=m.season_id
         JOIN vb2_competitions c ON c.id=s.competition_id JOIN vb2_teams h ON h.id=m.home_id
         JOIN vb2_teams a ON a.id=m.away_id WHERE m.season_id=?""",(sid,))
    bindings=defaultdict(set)
    if {"vb2_source_records","vb2_binding_reviews"}<=tables:
        for src,kind,cid in conn.execute("""SELECT DISTINCT b.source_id,b.entity_type,b.canonical_id
          FROM vb2_source_records b JOIN vb2_binding_reviews r USING(source_id,entity_type,external_id)
          JOIN vb2_sources z ON z.id=b.source_id WHERE z.import_permission IN ('owned','licensed','open_license')
          AND trim(z.permission_note)<>''"""):
            if src in source_ids:bindings[src,kind].add(cid)
    counts=Counter();teams=Counter();pairs=Counter();sides=defaultdict(Counter)
    names=("result_evidence","set_score_evidence","player_stats_both_teams","team_stats_paired",
           "team_stats_all_metrics","lineup_set1_both_teams","lineups_all_sets","rallies_all_sets")
    totals=Counter()
    def records(table,mid,src):
        if table not in tables:return []
        return _rows(conn,"SELECT * FROM "+table+" WHERE match_id=? AND source_id=?",(mid,src))
    for m in matches:
        if m["status"]!="completed":continue
        counts["completed_stored"]+=1
        start=valid_time(m["start_utc"]);h,a=m["home_sets"],m["away_sets"];mid=m["id"]
        participants={m["home_id"],m["away_id"]}
        if (not start or start>=clock or len(participants)!=2 or m["discipline"]!="indoor"
            or m["gender"]!=m["hg"] or m["gender"]!=m["ag"] or m["hd"]!="indoor" or m["ad"]!="indoor"
            or type(h) is not int or type(a) is not int or max(h,a)!=3 or not 0<=min(h,a)<3):
            counts["invalid_or_undated_completed"]+=1;continue
        counts["valid_completed"]+=1
        eligible=[src for src in source_ids if mid in bindings[src,"match"] and sid in bindings[src,"season"]
                  and participants<=bindings[src,"team"]]
        result_sources=[]
        conflicting=False
        for src in eligible:
            observations=[r for r in records("vb2_result_observations",mid,src) if evidence(r,start,clock)]
            if any((r["home_sets"],r["away_sets"])!=(h,a) for r in observations):conflicting=True
            if any((r["home_sets"],r["away_sets"])==(h,a) for r in observations):result_sources.append(src)
        if conflicting:
            counts["conflicting_results"]+=1;continue
        if not result_sources:continue
        totals["result_evidence"]+=1
        for tid in participants:teams[tid]+=1
        sides[m["home_id"]]["home"]+=1;sides[m["away_id"]]["away"]+=1
        pairs[tuple(sorted(participants))]+=1
        flags=set()
        sequences=set()
        for src in result_sources:
            grouped=defaultdict(list)
            for r in records("vb6_set_score_observations",mid,src):
                if evidence(r,start,clock):grouped[valid_time(r["observed_at"])].append((r["set_no"],r["home_points"],r["away_points"]))
            for seq in grouped.values():
                seq.sort()
                if [v[0] for v in seq]!=list(range(1,h+a+1)):continue
                try:
                    checked=verified_sets([[v[1] for v in seq],[v[2] for v in seq]],h,a,"indoor")
                    if checked:sequences.add(tuple(tuple(v) for v in checked))
                except ValueError:continue
            player_teams=set()
            for r in records("vb2_player_match_stats",mid,src):
                if r["team_id"] not in participants or r["person_id"] not in bindings[src,"person"] or not evidence(r,start,clock):continue
                try:
                    metrics=clean_metrics({k:r[k] for k in PLAYER_METRICS},PLAYER_METRICS)
                    if metrics["sets_played"] is not None and not 1<=metrics["sets_played"]<=h+a:continue
                    if any(v is not None for k,v in metrics.items() if k!="sets_played"):player_teams.add(r["team_id"])
                except ValueError:continue
            if player_teams==participants:flags.add("player_stats_both_teams")
            stats={}
            for r in records("vb6_team_stats",mid,src):
                if r["set_no"]!=0 or r["team_id"] not in participants or not evidence(r,start,clock):continue
                try:stats[r["team_id"]]=clean_team({k:r[k] for k in TEAM_METRICS})
                except ValueError:continue
            if set(stats)==participants:
                shared=[k for k in TEAM_METRICS if all(r[k] is not None for r in stats.values())]
                if shared:flags.add("team_stats_paired")
                if len(shared)==len(TEAM_METRICS):flags.add("team_stats_all_metrics")
            lineup_sets=set();rally_sets=set()
            for no in range(1,h+a+1):
                if {"vb6_lineup_snapshots","vb6_lineup_players","vb6_substitution_events"}<=tables:
                    try:
                        result=lineups(conn,mid,src,clock.isoformat(),set_no=no)
                        if result and len(result["teams"])==2 and all(t["snapshot"] and evidence(t["snapshot"],start,clock)
                            and sorted(p["rotation_position"] for p in t["players"] if p["role"]=="starter")==list(range(1,7))
                            and all(p["person_id"] in bindings[src,"person"] for p in t["players"]) for t in result["teams"]):
                            lineup_sets.add(no)
                    except (ValueError,PermissionError,TypeError):pass
                if {"vb6_rally_snapshots","vb6_rally_points"}<=tables:
                    try:
                        result=history(conn,mid,src,clock.isoformat(),set_no=no)
                        if result and evidence(result["snapshot"],start,clock):rally_sets.add(no)
                    except (ValueError,PermissionError,TypeError):pass
            if 1 in lineup_sets:flags.add("lineup_set1_both_teams")
            if len(lineup_sets)==h+a:flags.add("lineups_all_sets")
            if len(rally_sets)==h+a:flags.add("rallies_all_sets")
        if len(sequences)==1:flags.add("set_score_evidence")
        else:
            # A rally sequence is not complete historical evidence without an
            # unambiguous observed final set sequence.
            flags.discard("rallies_all_sets")
        totals.update(flags)
    n=counts["completed_stored"]
    participating={m[k] for m in matches for k in ("home_id","away_id")}
    # Form readiness is at the audit clock, not an assertion about past kickoff.
    form={scope:{str(w):metric(sum((teams[t] if scope=="overall" else sides[t][scope])>=w for t in participating),len(participating))
        for w in WINDOWS} for scope in ("overall","home","away")}
    return {"stored_matches":len(matches),**dict(counts),
            "columns":{k:metric(totals[k],n) for k in names},
            "form_windows":form,"h2h_observed_pairs":len(pairs),
            "h2h_windows":{str(w):metric(sum(v>=w for v in pairs.values()),len(pairs)) for w in WINDOWS}}

def audit(conn,now,*,country=None,gender=None):
    clock=_stamp(now)
    tables={r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    output=[]
    for league in mapping(conn)["rows"]:
        if country and league["country"]!=country or gender and league["gender"]!=gender:continue
        for season in league["seasons"] or [{"id":None,"label":None}]:
            src={b["sourceId"] for b in league["approved_bindings"]} if league["state"]=="bound" else set()
            data=season_audit(conn,season["id"],src,clock,tables) if season["id"] else None
            output.append({"key":league["key"],"country":league["country"],"league":league["league"],"gender":league["gender"],
                "mapping_state":league["state"],"season":season["label"],"season_id":season["id"],"statistics":data})
    return {"version":"6.29","as_of":clock.isoformat(),"target_percent":90,"rows":output,
            "missing_stat_tables":sorted(set(TABLES)-tables),
            "note":"Stored completed fixtures only, including invalid/undated completed rows as missing. Form windows use verified same-season results at audit time. H2H denominator is observed pairs only. Player coverage means at least one evidenced metric per team, not all players. Lineups count starting rotations, not complete substitutions. No official worldwide denominator."}

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("database",type=Path)
    p.add_argument("--now",default=datetime.now(timezone.utc).isoformat());p.add_argument("--country");p.add_argument("--gender",choices=("M","W"))
    a=p.parse_args()
    if not a.database.is_file():p.error("Existing database required")
    with sqlite3.connect(a.database.resolve().as_uri()+"?mode=ro",uri=True) as conn:
        conn.execute("PRAGMA query_only=ON")
        print(json.dumps(audit(conn,a.now,country=a.country,gender=a.gender),ensure_ascii=False,indent=2))
if __name__=="__main__":main()
