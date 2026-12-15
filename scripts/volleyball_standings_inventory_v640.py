"""V6.40: reviewed standings inventory across the 250-target roadmap.

Source, season, phase, pool and overall/home/away tables remain separate.
Never synthesize official ranks from partial results or silently use an older
table when the newest snapshot is invalid. Read-only; no source activation.
"""
import argparse
import json
import sqlite3
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlsplit
from volleyball_canonical_binding_audit_v635 import audit
from volleyball_source_integration_v2 import _stamp, resolve

def build(conn,now,*,priority=None,country=None,gender=None,league_key=None,season=None,
          scope=None,source_id=None,phase=None,pool=None,page=1,page_size=50,registries=None,team_id=None):
    clock=_stamp(now)
    if priority not in (None,"A","B","C","D") or gender not in (None,"M","W") or scope not in (None,"overall","home","away"):
        raise ValueError("Invalid scope")
    if team_id is not None and (type(team_id) is not int or team_id<1):raise ValueError("Invalid team")
    if source_id is not None and (type(source_id) is not int or source_id<1):raise ValueError("Invalid source")
    if type(page) is not int or not 1<=page<=100000 or type(page_size) is not int or not 1<=page_size<=100:
        raise ValueError("Invalid pagination")
    base=audit(conn,registries)
    tables={r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    missing=set(base.get("missingTables",[])) | ({"vb6_standing_snapshots","vb6_standing_entries","vb2_teams"}-tables)
    if missing:return {"version":"6.40","state":"schema_missing","missingTables":sorted(missing),
                       "targetCompetitions":base["targetCompetitions"],"verifiedSeasonCoveragePct":None}
    targets=[r for r in base["rows"] if (priority is None or r["priority"]==priority)
        and (country is None or r["country"]==country) and (gender is None or r["gender"]==gender)
        and (league_key is None or r["key"]==league_key)]
    seasons={s["id"]:(r,s["label"]) for r in targets for s in r["seasons"] if season is None or s["label"]==season}
    links=defaultdict(set)
    for source,kind,external,cid,seen,reviewed in conn.execute("""SELECT a.source_id,a.entity_type,a.external_id,
        a.canonical_id,a.observed_at,b.reviewed_at FROM vb2_source_records a
        JOIN vb2_binding_reviews b USING(source_id,entity_type,external_id)
        JOIN vb2_sources s ON s.id=a.source_id
        WHERE a.entity_type IN ('competition','season','team')
        AND s.import_permission IN ('owned','licensed','open_license')
        AND trim(s.permission_note)<>'' AND trim(b.reviewer)<>'' AND trim(b.review_note)<>''"""):
        try:
            if _stamp(seen)<=_stamp(reviewed)<=clock and resolve(conn,source,kind,external)==cid:
                links[(kind,cid)].add(source)
        except (ValueError,TypeError,PermissionError,OverflowError):continue
    groups=defaultdict(list)
    gaps=Counter()
    for snap,sid,source,sc,ph,po,effective,observed,url,name in conn.execute("""SELECT t.id,t.season_id,t.source_id,
        t.scope,t.phase,t.pool,t.effective_at,t.observed_at,t.evidence_url,s.name
        FROM vb6_standing_snapshots t JOIN vb2_sources s ON s.id=t.source_id"""):
        if sid not in seasons or (scope is not None and sc!=scope) or (source_id is not None and source!=source_id) or (phase is not None and phase!=ph) or (pool is not None and pool!=po):continue
        league,_=seasons[sid]
        if source not in (links[("competition",league["canonicalId"])] & links[("season",sid)]):
            gaps["unreviewedSourceSnapshots"]+=1;continue
        try:
            eff,obs=_stamp(effective),_stamp(observed)
            u=urlsplit(url)
            if not eff<=obs or u.scheme!="https" or not u.hostname or u.username or u.password or not ph.strip() or not po.strip():
                raise ValueError("Invalid snapshot")
        except (ValueError,TypeError,AttributeError,OverflowError):
            gaps["invalidSnapshotMetadata"]+=1;continue
        if obs>clock:
            gaps["futureSnapshots"]+=1;continue
        groups[(sid,source,sc,ph,po)].append((eff,obs,snap,name))
    def read_entries(snap,source,g):
        rows=[]
        for tid,rank,played,wins,losses,sf,sa,pts,name,tg,disc in conn.execute("""SELECT e.team_id,e.rank,e.played,e.wins,e.losses,
             e.sets_for,e.sets_against,e.points,t.name,t.gender,t.discipline
             FROM vb6_standing_entries e LEFT JOIN vb2_teams t ON t.id=e.team_id
             WHERE e.snapshot_id=? ORDER BY e.rank,e.team_id""",(snap,)):
            if (not name or tg!=g or disc!="indoor" or source not in links[("team",tid)]
                or type(rank) is not int or rank<1 or any(type(v) is not int or v<0 for v in (played,wins,losses))
                or played!=wins+losses or any(v is not None and (type(v) is not int or v<0) for v in (sf,sa))
                or (pts is not None and type(pts) is not int)):
                return None
            rows.append({"teamId":tid,"team":name,"rank":rank,"played":played,"wins":wins,"losses":losses,
                         "setsFor":sf,"setsAgainst":sa,"points":pts})
        return rows or None
    reports=[];output=[]
    for (sid,source,sc,ph,po),snaps in sorted(groups.items()):
        league,label=seasons[sid]
        snaps.sort(reverse=True)
        eff,obs,snap,name=snaps[0]
        current=read_entries(snap,source,league["gender"])
        prior=next((v for v in snaps if v[0]<eff),None)
        previous=read_entries(prior[2],source,league["gender"]) if prior else None
        state="reviewed_snapshot_available" if current else "latest_entries_review_required"
        if not current:gaps["invalidLatestTables"]+=1
        if prior and not previous:gaps["invalidPreviousTables"]+=1
        summary={**{k:league[k] for k in ("key","priority","country","gender","league")},
            "season":label,"seasonId":sid,"sourceId":source,"source":name,"scope":sc,"phase":ph,"pool":po,
            "snapshotId":snap,"effectiveAt":eff.isoformat(),"observedAt":obs.isoformat(),
            "previousSnapshotId":prior[2] if previous else None,
            "state":state,"storedTeams":len(current or []),"snapshotCount":len(snaps)}
        reports.append(summary)
        old={r["teamId"]:r["rank"] for r in previous or []}
        for r in current or []:
            if team_id is not None and r["teamId"]!=team_id:continue
            rank_before=old.get(r["teamId"])
            output.append({**{k:summary[k] for k in ("key","priority","country","gender","league","season","source","scope","phase","pool","effectiveAt")},
                **r,"previousRank":rank_before,"rankChange":rank_before-r["rank"] if rank_before is not None else None,
                "winRatePct":round(100*r["wins"]/r["played"],2) if r["played"] else None})
    covered={r["key"] for r in reports if r["state"]=="reviewed_snapshot_available"}
    offset=(page-1)*page_size
    return {"version":"6.40","state":"audited","asOf":clock.isoformat(),"targetCompetitions":base["targetCompetitions"],
        "selectedCompetitions":len(targets),"selectedStoredSeasons":len(seasons),"leaguesWithReviewedTables":len(covered),
        "tableCount":len(reports),"reviewedTableCount":sum(r["state"]=="reviewed_snapshot_available" for r in reports),
        "total":len(output),"page":page,"pageSize":page_size,"rows":output[offset:offset+page_size],
        "tables":reports,"gaps":{k:gaps[k] for k in ("unreviewedSourceSnapshots","invalidSnapshotMetadata","futureSnapshots","invalidLatestTables","invalidPreviousTables")},
        "verifiedSeasonCoveragePct":None,
        "note":"Stored reviewed snapshots only. Rank change compares the previous distinct effective snapshot within the same source, season, scope, phase and pool. No cross-source merge or official completeness claim."}

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--db",type=Path,required=True)
    p.add_argument("--now",default=datetime.now(timezone.utc).isoformat())
    p.add_argument("--priority",choices=list("ABCD"));p.add_argument("--country")
    p.add_argument("--gender",choices=["M","W"]);p.add_argument("--league-key");p.add_argument("--season")
    p.add_argument("--scope",choices=["overall","home","away"]);p.add_argument("--source-id",type=int)
    p.add_argument("--phase");p.add_argument("--pool");p.add_argument("--page",type=int,default=1)
    a=p.parse_args()
    if not a.db.is_file():p.error("Existing VB2 database required")
    conn=sqlite3.connect(a.db.resolve().as_uri()+"?mode=ro",uri=True)
    try:
        conn.execute("PRAGMA query_only=ON")
        print(json.dumps(build(conn,a.now,priority=a.priority,country=a.country,gender=a.gender,
          league_key=a.league_key,season=a.season,scope=a.scope,source_id=a.source_id,
          phase=a.phase,pool=a.pool,page=a.page),ensure_ascii=False,indent=2))
    finally:conn.close()

if __name__=="__main__":main()
