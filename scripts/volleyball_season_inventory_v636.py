"""V6.36 season inventory for the 250-competition roadmap.

Read-only. Stored seasons and fixtures are not evidence of complete schedules.
A reviewed season must belong to a unique canonical competition and share an
authorized, reviewed source with that competition.
"""
import argparse
import json
import sqlite3
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path
from volleyball_canonical_binding_audit_v635 import audit
from volleyball_source_integration_v2 import _stamp, resolve

def build(conn, now, registries=None):
    clock=_stamp(now)
    base=audit(conn,registries)
    if base["state"]!="audited":
        return {"version":"6.36","state":"schema_missing","targetCompetitions":base["targetCompetitions"],
                "missingTables":base["missingTables"],"verifiedSeasonCoveragePct":None}
    tables={r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    if "vb2_matches" not in tables:
        return {"version":"6.36","state":"schema_missing","targetCompetitions":base["targetCompetitions"],
                "missingTables":["vb2_matches"],"verifiedSeasonCoveragePct":None}
    links=defaultdict(set)
    for source,kind,external,cid,observed,reviewed in conn.execute("""SELECT a.source_id,a.entity_type,a.external_id,
        a.canonical_id,a.observed_at,b.reviewed_at FROM vb2_source_records a
        JOIN vb2_binding_reviews b USING(source_id,entity_type,external_id)
        JOIN vb2_sources s ON s.id=a.source_id
        WHERE a.entity_type IN ('competition','season')
        AND s.import_permission IN ('owned','licensed','open_license')
        AND trim(s.permission_note)<>'' AND trim(b.reviewer)<>'' AND trim(b.review_note)<>''"""):
        try:
            if _stamp(observed)<=_stamp(reviewed)<=clock and resolve(conn,source,kind,external)==cid:
                links[(kind,cid)].add(source)
        except (ValueError,TypeError,PermissionError,OverflowError):
            continue
    fixtures=defaultdict(Counter)
    for sid,start,status in conn.execute("SELECT season_id,start_utc,status FROM vb2_matches"):
        counts=fixtures[sid]
        counts["stored"]+=1
        counts["status_"+status]+=1
        try:
            dt=_stamp(start)
        except (ValueError,TypeError,AttributeError,OverflowError):
            counts["missingOrInvalidDate"]+=1
            continue
        counts["dated"]+=1
        if status=="scheduled" and dt>=clock:counts["upcomingStored"]+=1
        elif status=="completed" and dt<=clock:counts["completedDated"]+=1
        elif status=="scheduled" and dt<clock:counts["pastScheduled"]+=1
        elif status=="completed" and dt>clock:counts["futureCompletedConflict"]+=1
    rows=[]
    for t in base["rows"]:
        cid=t["canonicalId"]
        seasons=[]
        for s in t["seasons"]:
            sid=s["id"]
            common=sorted(links[("competition",cid)] & links[("season",sid)])
            counts=fixtures[sid]
            seasons.append({"seasonId":sid,"label":s["label"],
                "state":"reviewed_source_available" if common else "season_binding_review_required",
                "reviewedCommonSourceCount":len(common),
                "storedFixtures":counts["stored"],"datedFixtures":counts["dated"],
                "upcomingStored":counts["upcomingStored"],"completedDated":counts["completedDated"],
                "missingOrInvalidDate":counts["missingOrInvalidDate"],"pastScheduled":counts["pastScheduled"],
                "futureCompletedConflict":counts["futureCompletedConflict"],
                "statusCounts":{k[7:]:v for k,v in counts.items() if k.startswith("status_")},
                "officialFixtureTotal":None,"verifiedCoveragePct":None})
        state=("canonical_review_required" if cid is None else "no_stored_season" if not seasons
               else "reviewed_season_source_available" if any(s["reviewedCommonSourceCount"] for s in seasons)
               else "season_binding_review_required")
        rows.append({**{k:t[k] for k in ("key","priority","country","gender","league","canonicalId")},
                     "competitionBindingState":t["state"],"state":state,"seasons":seasons})
    all_seasons=[s for r in rows for s in r["seasons"]]
    return {"version":"6.36","state":"audited","asOf":clock.isoformat(),"targetCompetitions":len(rows),
            "leagueStates":dict(Counter(r["state"] for r in rows)),
            "leaguesWithStoredSeasons":sum(bool(r["seasons"]) for r in rows),
            "storedSeasons":len(all_seasons),
            "seasonsWithReviewedCommonSource":sum(bool(s["reviewedCommonSourceCount"]) for s in all_seasons),
            "storedFixtures":sum(s["storedFixtures"] for s in all_seasons),
            "upcomingStored":sum(s["upcomingStored"] for s in all_seasons),
            "completedDated":sum(s["completedDated"] for s in all_seasons),
            "verifiedSeasonCoveragePct":None,"rows":rows,
            "note":"Stored fixture counts only. Reviewed source availability does not activate imports. Official season fixture totals and independent schedule evidence are still required."}

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--db",type=Path,required=True)
    p.add_argument("--now",default=datetime.now(timezone.utc).isoformat())
    a=p.parse_args()
    if not a.db.is_file():p.error("Existing VB2 database required")
    conn=sqlite3.connect(a.db.resolve().as_uri()+"?mode=ro",uri=True)
    try:
        conn.execute("PRAGMA query_only=ON")
        print(json.dumps(build(conn,a.now),ensure_ascii=False,indent=2))
    finally:conn.close()

if __name__=="__main__":main()
