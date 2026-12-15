"""V6.43: season-scoped side-by-side form and head-to-head comparison.

Reuse the canonical form engine. All H2H windows must use identical match IDs
with opposite orientation. Independent form windows need not share opponents.
No network, writes, predicted outcomes or official completeness claims.
"""
import argparse
import json
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from volleyball_team_inventory_v637 import build as inventory
from volleyball_team_form_v4 import team_form, WINDOWS
from volleyball_source_integration_v2 import _stamp

SIDES=("overall","home","away")
OPPOSITE={"overall":"overall","home":"away","away":"home"}
BLOCKED={"missing_team","scope_conflict","identity_incomplete","duplicate_identity_review"}

def summarize(v):
    sets=v["set_analysis"]
    known=sets["verified_matches"]
    return {"played":v["played"],"wins":v["wins"],"losses":v["losses"],
        "winRatePct":v["win_rate_percent"],"setsFor":v["sets_for"],"setsAgainst":v["sets_against"],
        "averageSetsFor":v["average_sets_for"],"averageSetsAgainst":v["average_sets_against"],
        "pointsSample":known,"averagePointsFor":round(sum(x["points_for"] or 0 for x in sets["sets"].values())/known,2) if known else None,
        "averagePointsAgainst":round(sum(x["points_against"] or 0 for x in sets["sets"].values())/known,2) if known else None,
        "formNewestFirst":" ".join(v["form"]),"fullWindow":v["full_window"],"matchIds":v["match_ids"]}

def compare(conn,now,season_id,team_a_id,team_b_id,*,registries=None):
    clock=_stamp(now)
    if any(type(v) is not int or v<1 for v in (season_id,team_a_id,team_b_id)) or team_a_id==team_b_id:
        raise ValueError("Distinct team IDs and explicit season ID required")
    base=inventory(conn,clock.isoformat(),registries)
    if base["state"]!="audited":
        return {"version":"6.43","state":"schema_missing","missingTables":base["missingTables"],"targetCompetitions":base["targetCompetitions"]}
    matches=[(r,s) for r in base["rows"] for s in r["seasons"] if s["seasonId"]==season_id]
    if len(matches)!=1:raise ValueError("Season must belong to a unique roadmap competition")
    league,s=matches[0]
    members={t["teamId"]:t for t in s["teams"] if t["state"] not in BLOCKED}
    if team_a_id not in members or team_b_id not in members:
        raise ValueError("Both teams must have eligible observed membership in the selected season")
    a,b=team_a_id,team_b_id
    def form(tid,opponent=None):
        return team_form(conn,tid,clock.isoformat(),season_id=season_id,opponent_id=opponent,require_observation=True)
    fa,fb,ha,hb=form(a),form(b),form(a,b),form(b,a)
    rows=[]
    for side in SIDES:
        for n in (*WINDOWS,"all"):
            for mode,x,y,bside in (("form",fa,fb,side),("h2h",ha,hb,OPPOSITE[side])):
                u=x["windows"][side][str(n)]
                v=y["windows"][bside][str(n)]
                if mode=="h2h" and (u["match_ids"]!=v["match_ids"] or u["wins"]!=v["losses"]
                        or u["losses"]!=v["wins"] or u["sets_for"]!=v["sets_against"] or u["sets_against"]!=v["sets_for"]):
                    raise ValueError("H2H sample or orientation conflict")
                rows.append({"mode":mode,"window":n,"sideA":side,"sideB":bside,"teamA":summarize(u),"teamB":summarize(v)})
    meetings=[]
    for r in ha["recent_history"]:
        meetings.append({"id":r["match_id"],"startUtc":r["start_utc"],"sideA":r["venue_side"],
            "setsA":r["sets_for"],"setsB":r["sets_against"],"resultA":"W" if r["win"] else "L"})
    return {"version":"6.43","state":"audited","asOf":clock.isoformat(),"targetCompetitions":base["targetCompetitions"],
        "league":{k:league[k] for k in ("key","priority","country","gender","league")},
        "seasonId":season_id,"season":s["label"],"teamA":{"id":a,"name":fa["team"],"identityState":members[a]["state"],
            "eligibleMatches":fa["eligible_matches"],"missingResultEvidence":fa["missing_result_evidence"]},
        "teamB":{"id":b,"name":fb["team"],"identityState":members[b]["state"],
            "eligibleMatches":fb["eligible_matches"],"missingResultEvidence":fb["missing_result_evidence"]},
        "rows":rows,"recentMeetings":meetings,"verifiedSeasonCoveragePct":None,
        "note":"Form compares independent samples. H2H uses identical meetings and opposite venue orientation. Results require matching reviewed observations before cutoff; points use consistent complete observed sets only. Stored season membership and sample size do not establish official completeness."}

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--db",type=Path,required=True)
    p.add_argument("--now",default=datetime.now(timezone.utc).isoformat())
    p.add_argument("--season-id",type=int,required=True)
    p.add_argument("--team-a",type=int,required=True);p.add_argument("--team-b",type=int,required=True)
    a=p.parse_args()
    if not a.db.is_file():p.error("Existing VB2 database required")
    conn=sqlite3.connect(a.db.resolve().as_uri()+"?mode=ro",uri=True)
    try:
        conn.execute("PRAGMA query_only=ON")
        print(json.dumps(compare(conn,a.now,a.season_id,a.team_a,a.team_b),ensure_ascii=False,indent=2))
    finally:conn.close()

if __name__=="__main__":main()
