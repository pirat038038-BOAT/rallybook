"""V6.37 team inventory for all 250 competition candidates.

Membership is inferred from stored fixtures or authorized roster observations,
not an official complete season team list. No network or database mutations.
"""
import argparse
import json
import sqlite3
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path
from volleyball_canonical_binding_audit_v635 import audit
from volleyball_source_integration_v2 import _stamp, resolve
from volleyball_league_roadmap_v630 import country
from volleyball_priority_daily_v628 import token

def build(conn, now, registries=None):
    clock=_stamp(now)
    base=audit(conn,registries)
    tables={r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    missing=set(base.get("missingTables",[])) | ({"vb2_teams","vb2_matches","vb2_rosters"}-tables)
    if missing:
        return {"version":"6.37","state":"schema_missing","targetCompetitions":base["targetCompetitions"],
                "missingTables":sorted(missing),"verifiedTeamCoveragePct":None}
    links=defaultdict(set)
    for source,kind,external,cid,observed,reviewed in conn.execute("""SELECT a.source_id,a.entity_type,a.external_id,
        a.canonical_id,a.observed_at,b.reviewed_at FROM vb2_source_records a
        JOIN vb2_binding_reviews b USING(source_id,entity_type,external_id)
        JOIN vb2_sources s ON s.id=a.source_id
        WHERE a.entity_type IN ('competition','season','team')
        AND s.import_permission IN ('owned','licensed','open_license')
        AND trim(s.permission_note)<>'' AND trim(b.reviewer)<>'' AND trim(b.review_note)<>''"""):
        try:
            if _stamp(observed)<=_stamp(reviewed)<=clock and resolve(conn,source,kind,external)==cid:
                links[(kind,cid)].add(source)
        except (ValueError,TypeError,PermissionError,OverflowError):
            continue
    teams={r[0]:{"id":r[0],"name":r[1],"country":r[2],"gender":r[3],"discipline":r[4],"kind":r[5]}
           for r in conn.execute("SELECT id,name,country,gender,discipline,kind FROM vb2_teams")}
    identities=defaultdict(list)
    for tid,t in teams.items():
        identities[(country(t["country"]),t["gender"],t["discipline"],t["kind"],token(t["name"]))].append(tid)
    fixtures=defaultdict(lambda:defaultdict(Counter))
    for sid,home,away,start,status in conn.execute("SELECT season_id,home_id,away_id,start_utc,status FROM vb2_matches"):
        try:dt=_stamp(start)
        except (ValueError,TypeError,AttributeError,OverflowError):dt=None
        for tid,side in ((home,"home"),(away,"away")):
            m=fixtures[sid][tid]
            m["stored"]+=1
            m[side]+=1
            if dt is None:m["invalidDate"]+=1
            elif status=="scheduled" and dt>=clock:m["upcoming"]+=1
            elif status=="completed" and dt<=clock:m["completed"]+=1
    rosters=defaultdict(lambda:defaultdict(set))
    for sid,tid,pid,source,observed in conn.execute("""SELECT r.season_id,r.team_id,r.person_id,r.source_id,r.observed_at
        FROM vb2_rosters r JOIN vb2_sources s ON s.id=r.source_id
        WHERE s.import_permission IN ('owned','licensed','open_license') AND trim(s.permission_note)<>''"""):
        try:
            if _stamp(observed)<=clock:rosters[sid][tid].add(pid)
        except (ValueError,TypeError,AttributeError,OverflowError):continue
    rows=[]
    all_ids=set()
    for league in base["rows"]:
        cid=league["canonicalId"]
        seasons=[]
        for season in league["seasons"]:
            sid=season["id"]
            participants=[]
            scope=links[("competition",cid)] & links[("season",sid)]
            for tid in sorted(set(fixtures[sid]) | set(rosters[sid])):
                t=teams.get(tid)
                m=fixtures[sid][tid]
                if not t:
                    participants.append({"teamId":tid,"name":None,"state":"missing_team","storedFixtures":m["stored"]})
                    continue
                ident=(country(t["country"]),t["gender"],t["discipline"],t["kind"],token(t["name"]))
                common=scope & links[("team",tid)]
                if t["gender"]!=league["gender"] or t["discipline"]!="indoor":state="scope_conflict"
                elif not token(t["name"]) or not country(t["country"]):state="identity_incomplete"
                elif len(identities[ident])!=1:state="duplicate_identity_review"
                elif common:state="reviewed_common_source"
                else:state="team_binding_review_required"
                participants.append({"teamId":tid,**{k:t[k] for k in ("name","country","gender","kind")},
                    "state":state,"commonSourceCount":len(common),"storedFixtures":m["stored"],
                    "homeFixtures":m["home"],"awayFixtures":m["away"],"upcomingStored":m["upcoming"],
                    "completedDated":m["completed"],"invalidDateFixtures":m["invalidDate"],
                    "rosterPeopleObserved":len(rosters[sid][tid]),
                    "membershipBasis":"fixtures_and_roster" if m["stored"] and rosters[sid][tid] else "fixtures" if m["stored"] else "roster"})
                all_ids.add(tid)
            seasons.append({"seasonId":sid,"label":season["label"],"observedTeams":len(participants),
                "reviewedTeams":sum(t["state"]=="reviewed_common_source" for t in participants),
                "teamStates":dict(Counter(t["state"] for t in participants)),
                "officialTeamTotal":None,"verifiedTeamCoveragePct":None,"teams":participants})
        rows.append({**{k:league[k] for k in ("key","priority","country","gender","league","canonicalId")},
                     "bindingState":league["state"],"seasons":seasons})
    season_rows=[s for r in rows for s in r["seasons"]]
    return {"version":"6.37","state":"audited","asOf":clock.isoformat(),"targetCompetitions":len(rows),
        "leaguesWithObservedTeams":sum(any(s["observedTeams"] for s in r["seasons"]) for r in rows),
        "storedSeasons":len(season_rows),"distinctStoredTeamIds":len(all_ids),
        "observedTeamSeasonMemberships":sum(s["observedTeams"] for s in season_rows),
        "reviewedTeamSeasonMemberships":sum(s["reviewedTeams"] for s in season_rows),
        "verifiedTeamCoveragePct":None,"rows":rows,
        "note":"Membership evidence is inferred from stored fixtures and authorized rosters. Common reviewed IDs do not verify an official team list. Country mismatch alone is not a conflict for cross-border competitions."}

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
