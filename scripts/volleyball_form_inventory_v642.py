"""V6.42: season-scoped form windows for the 250-target volleyball roadmap.

Reuse the existing observation-aware form engine. Only observed team-season
memberships are listed. Windows are samples of eligible stored results, not
claims that all official fixtures are present. No network or DB writes.
"""
import argparse
import json
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from volleyball_team_inventory_v637 import build as inventory
from volleyball_team_form_v4 import team_form, WINDOWS
from volleyball_source_integration_v2 import _stamp

def build(conn,now,*,priority=None,country=None,gender=None,league_key=None,season=None,
          team_id=None,side="overall",page=1,page_size=10,registries=None):
    clock=_stamp(now)
    if priority not in (None,"A","B","C","D") or gender not in (None,"M","W") or side not in ("overall","home","away"):
        raise ValueError("Invalid scope")
    if team_id is not None and (type(team_id) is not int or team_id<1):raise ValueError("Invalid team")
    if type(page) is not int or not 1<=page<=100000 or type(page_size) is not int or not 1<=page_size<=50:
        raise ValueError("Invalid pagination")
    base=inventory(conn,now,registries)
    if base["state"]!="audited":
        return {"version":"6.42","state":"schema_missing","missingTables":base["missingTables"],
                "targetCompetitions":base["targetCompetitions"],"verifiedSeasonCoveragePct":None}
    selected=[r for r in base["rows"] if (priority is None or priority==r["priority"])
        and (country is None or country==r["country"]) and (gender is None or gender==r["gender"])
        and (league_key is None or league_key==r["key"])]
    memberships=[]
    blocked=0
    for league in selected:
        for s in league["seasons"]:
            if season is not None and season!=s["label"]:continue
            for t in s["teams"]:
                if team_id is not None and team_id!=t["teamId"]:continue
                if t["state"] in ("missing_team","scope_conflict","identity_incomplete","duplicate_identity_review"):
                    blocked+=1;continue
                memberships.append((league,s,t))
    memberships.sort(key=lambda x:(x[0]["priority"],x[0]["country"],x[0]["league"],x[1]["label"],x[2]["name"],x[2]["teamId"]))
    offset=(page-1)*page_size
    rows=[];page_members=[]
    for league,s,t in memberships[offset:offset+page_size]:
        form=team_form(conn,t["teamId"],clock.isoformat(),season_id=s["seasonId"],require_observation=True)
        if form is None:continue
        meta={**{k:league[k] for k in ("key","priority","country","gender","league")},
              "season":s["label"],"seasonId":s["seasonId"],"teamId":t["teamId"],"team":t["name"],
              "side":side,"identityState":t["state"]}
        page_members.append({**meta,"eligibleMatches":form["eligible_matches"],
            "excludedCompleted":form["excluded_completed"],"missingResultEvidence":form["missing_result_evidence"]})
        for window in WINDOWS:
            v=form["windows"][side][str(window)]
            ss=v["set_analysis"]
            known=ss["verified_matches"]
            points_for=sum(x["points_for"] or 0 for x in ss["sets"].values()) if known else None
            points_against=sum(x["points_against"] or 0 for x in ss["sets"].values()) if known else None
            rows.append({**meta,"window":window,"played":v["played"],"wins":v["wins"],"losses":v["losses"],
                "winRatePct":v["win_rate_percent"],"setsFor":v["sets_for"],"setsAgainst":v["sets_against"],
                "setDifference":v["sets_difference"],"averageSetsFor":v["average_sets_for"],
                "averageSetsAgainst":v["average_sets_against"],"pointsSample":known,
                "averagePointsFor":round(points_for/known,2) if known else None,
                "averagePointsAgainst":round(points_against/known,2) if known else None,
                "pointsSamplePct":ss["coverage_percent"],"formNewestFirst":" ".join(v["form"]),
                "currentStreak":v["current_streak"],"scoreDistribution":v["score_distribution"],
                "fullWindow":v["full_window"],"missingToWindow":window-v["played"],"matchIds":v["match_ids"]})
    return {"version":"6.42","state":"audited","asOf":clock.isoformat(),"targetCompetitions":base["targetCompetitions"],
        "selectedCompetitions":len(selected),"side":side,"windows":list(WINDOWS),
        "total":len(memberships),"blockedMemberships":blocked,"page":page,"pageSize":page_size,
        "memberships":page_members,"rows":rows,"verifiedSeasonCoveragePct":None,
        "note":"Only the latest eligible stored completed matches with matching reviewed result observations strictly before cutoff. Missing or invalid results can shorten or create gaps in the sample. Home/away is nominal fixture orientation. Average points use only matches with one consistent complete observed set sequence, not all played matches. No official schedule denominator or independent re-verification of results."}

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--db",type=Path,required=True)
    p.add_argument("--now",default=datetime.now(timezone.utc).isoformat())
    p.add_argument("--priority",choices=list("ABCD"));p.add_argument("--country");p.add_argument("--gender",choices=["M","W"])
    p.add_argument("--league-key");p.add_argument("--season");p.add_argument("--team-id",type=int)
    p.add_argument("--side",choices=["overall","home","away"],default="overall");p.add_argument("--page",type=int,default=1)
    a=p.parse_args()
    if not a.db.is_file():p.error("Existing VB2 database required")
    conn=sqlite3.connect(a.db.resolve().as_uri()+"?mode=ro",uri=True)
    try:
        conn.execute("PRAGMA query_only=ON")
        print(json.dumps(build(conn,a.now,priority=a.priority,country=a.country,gender=a.gender,
            league_key=a.league_key,season=a.season,team_id=a.team_id,side=a.side,page=a.page),ensure_ascii=False,indent=2))
    finally:conn.close()

if __name__=="__main__":main()
