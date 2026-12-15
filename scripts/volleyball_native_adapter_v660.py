"""V6.60 exact native Scores24 archive adapter for reviewed Priority A IDs.

Only existing authorized competition, season, team and fixture bindings.
No network, permission grants, creation of IDs or automatic deployment.
The operator selects a retained board and exact match IDs; default dry run.
"""
from collections import Counter
from volleyball_canonical_binding_audit_v635 import audit
from volleyball_hourly_health_v654 import scopes
from volleyball_source_integration_v2 import _stamp,_source
from volleyball_provider_discovery_v656 import native_scope
from volleyball_league_roadmap_v630 import country,HINTS
from volleyball_priority_daily_v628 import token
from volleyball_archive_import_v3 import _number,verified_sets,fill_sets
from volleyball_refresh_v2 import _apply,_utc

def plan(conn,now,*,league_key,season_id,source_id,competition_external_id,season_external_id,document,match_ids):
    clock=_stamp(now)
    _source(conn,source_id)
    provider=conn.execute("SELECT name FROM vb2_sources WHERE id=?",(source_id,)).fetchone()[0]
    if provider!="Scores24":raise PermissionError("Native adapter requires Scores24 source")
    base=audit(conn)
    if base["state"]!="audited":raise ValueError("Canonical schema missing")
    eligible,links,ids=scopes(conn,clock,base)
    l=eligible.get((league_key,season_id,source_id))
    if not l or l["priority"]!="A" or l["state"]=="configured_binding_invalid":raise PermissionError("Reviewed Priority A season scope required")
    if ids.get((source_id,"competition",competition_external_id))!=l["canonicalId"] or ids.get((source_id,"season",season_external_id))!=season_id:
        raise PermissionError("Exact reviewed competition and season IDs required")
    if not isinstance(match_ids,(list,tuple)) or not 1<=len(match_ids)<=5000 or any(not isinstance(x,str) or not x for x in match_ids) or len(set(match_ids))!=len(match_ids):
        raise ValueError("Explicit distinct match IDs required")
    if not isinstance(document,dict) or document.get("sport")!="volleyball" or not isinstance(document.get("matches"),list):raise ValueError("Invalid board")
    day=document.get("date")
    selected=set(match_ids);by={}
    for row in document["matches"]:
        if not isinstance(row,dict) or row.get("provider")!=provider or row.get("id") not in selected:continue
        if row["id"] in by:raise ValueError("Duplicate provider fixture")
        by[row["id"]]=row
    if set(by)!=selected:raise ValueError("Selected fixture missing from board")
    out=[];seen=set()
    labels={token(l["league"]),*(token(x) for x in HINTS.get(league_key,[]))}
    for ext in match_ids:
        row=by[ext]
        if native_scope(row,day,clock)!=competition_external_id or country(row["country"])!=country(l["country"]) or row["gender"]!={"M":"men","W":"women"}[l["gender"]] or token(row["competition"]) not in labels:
            raise ValueError("Native competition identity conflict")
        if row["status"]!="completed" or row.get("periodScoreConflict") or row.get("sourceConflicts"):raise ValueError("Completed unconflicted native result required")
        mid=ids.get((source_id,"match",ext))
        h=ids.get((source_id,"team",str(row["aId"])))
        a=ids.get((source_id,"team",str(row["bId"])))
        if mid is None or mid in seen or h is None or a is None or h==a:raise ValueError("Reviewed distinct match and team IDs required")
        seen.add(mid)
        stored=conn.execute("SELECT season_id,home_id,away_id,start_utc FROM vb2_matches WHERE id=?",(mid,)).fetchone()
        start,observed=_stamp(row["start"]),_stamp(row["checkedAt"])
        if not stored or tuple(stored[:3])!=(season_id,h,a) or _stamp(stored[3])!=start or not start<=observed<=clock:
            raise ValueError("Fixture identity, season or observation time mismatch")
        score=row.get("score")
        if not isinstance(score,list) or len(score)!=2:raise ValueError("Missing final score")
        hs,aws=map(_number,score)
        if max(hs,aws)!=3 or not 0<=min(hs,aws)<3:raise ValueError("Invalid indoor final")
        winner=row.get("winner")
        if winner is not None and (type(winner) is not int or winner!=(1 if hs>aws else 2)):raise ValueError("Winner conflict")
        parts=verified_sets(row.get("periodScores"),hs,aws,"indoor")
        out.append((mid,dict(external_id=ext,home_external_id=str(row["aId"]),away_external_id=str(row["bId"]),observed_at=row["checkedAt"],evidence_url=row["source"],home_sets=hs,away_sets=aws),parts))
    return out

def apply_planned(conn,src,rows,now):
    """Internal helper: caller must validate all rows with plan in one transaction."""
    if not conn.in_transaction:raise ValueError("Transaction required")
    result=_apply(conn,src,[r for _,r,_ in rows],_utc(now))
    sets=observations=0
    for mid,r,parts in rows:
        sets+=fill_sets(conn,mid,parts)
        for no,h,a in parts:
            key=(src,mid,_utc(r["observed_at"]),no)
            prior=conn.execute("SELECT home_points,away_points,evidence_url FROM vb6_set_score_observations WHERE source_id=? AND match_id=? AND observed_at=? AND set_no=?",key).fetchone()
            if prior is not None and tuple(prior)!=(h,a,r["evidence_url"]):raise ValueError("Conflicting set observation")
            if prior is None:
                conn.execute("INSERT INTO vb6_set_score_observations(source_id,match_id,observed_at,set_no,home_points,away_points,evidence_url) VALUES(?,?,?,?,?,?,?)",(*key,h,a,r["evidence_url"]))
                observations+=1
    return result,sets,observations

def ingest(conn,now,*,dry_run=True,**kwargs):
    if conn.in_transaction or type(dry_run) is not bool:raise ValueError("Clean connection and explicit dry-run required")
    src=kwargs["source_id"]
    conn.execute("BEGIN IMMEDIATE")
    try:
        rows=plan(conn,now,**kwargs)
        result,sets,observations=apply_planned(conn,src,rows,now)
        if dry_run:conn.rollback()
        else:conn.commit()
        return {"version":"6.60","state":"validated" if dry_run else "applied","dryRun":dry_run,"selected":len(rows),
                "updatedOrPlanned":result["updated"],"retained":result["retained"],"setScoresAddedOrPlanned":sets,
                "setObservationsAddedOrPlanned":observations,"note":"Only explicitly selected reviewed retained results. No live provider fetch or official schedule coverage."}
    except Exception:
        conn.rollback()
        raise

def readiness(conn,now):
    base=audit(conn)
    if base["state"]!="audited":return base
    eligible,links,ids=scopes(conn,_stamp(now),base)
    source=conn.execute("SELECT id FROM vb2_sources WHERE name='Scores24'").fetchone()
    src=source[0] if source else None
    rows=[]
    for l in base["rows"]:
        if l["priority"]!="A":continue
        sid=[s for k,s,p in eligible if k==l["key"] and p==src]
        fixtures=0;reviewed=0
        for season in sid:
            for mid,h,a in conn.execute("SELECT id,home_id,away_id FROM vb2_matches WHERE season_id=?",(season,)):
                fixtures+=1
                reviewed+=int(src in links["match",mid]&links["team",h]&links["team",a])
        state="canonical_review_required" if l["canonicalId"] is None else "invalid_configured_binding" if l["state"]=="configured_binding_invalid" else "reviewed_source_season_required" if not sid else "reviewed_fixture_required" if not reviewed else "adapter_preflight_available"
        rows.append({**{k:l[k] for k in ("key","country","gender","league","canonicalId")},"state":state,"reviewedSeasonIds":sorted(sid),"storedFixtures":fixtures,"reviewedFixtureChains":reviewed})
    return {"version":"6.60","state":"audited","targetLeagues":len(rows),"states":dict(Counter(r["state"] for r in rows)),"rows":rows,"note":"Reviewed chain counts are local only. Exact native archive validation is still required; no source activation or coverage claim."}

def main():
    import argparse,json,sqlite3
    from pathlib import Path
    from datetime import datetime,timezone
    from volleyball_archive_import_v3 import read_archive
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--db",type=Path,required=True)
    p.add_argument("--now",default=datetime.now(timezone.utc).isoformat())
    p.add_argument("--archive",type=Path)
    p.add_argument("--league-key");p.add_argument("--season-id",type=int);p.add_argument("--source-id",type=int)
    p.add_argument("--competition-external-id");p.add_argument("--season-external-id")
    p.add_argument("--match-id",action="append");p.add_argument("--apply",action="store_true")
    a=p.parse_args()
    if not a.db.is_file():p.error("Existing canonical database required")
    if a.apply and not a.archive:p.error("--apply requires archive")
    c=sqlite3.connect(a.db.resolve().as_uri()+"?mode="+("rw" if a.archive else "ro"),uri=True)
    try:
        if a.archive:
            if not all((a.league_key,a.season_id,a.source_id,a.competition_external_id,a.season_external_id,a.match_id)):p.error("Explicit reviewed identity chain and match selection required")
            r=ingest(c,a.now,league_key=a.league_key,season_id=a.season_id,source_id=a.source_id,
                competition_external_id=a.competition_external_id,season_external_id=a.season_external_id,
                document=read_archive(a.archive),match_ids=a.match_id,dry_run=not a.apply)
        else:r=readiness(c,a.now)
        print(json.dumps(r,ensure_ascii=False,indent=2))
    finally:c.close()
if __name__=="__main__":main()
