"""V6.46 per-set analysis for a selected roadmap league season and team.
Uses existing observed-result form engine, no inferred points or missing sets.
"""
import argparse
import json
import sqlite3
from collections import Counter
from datetime import datetime,timezone
from pathlib import Path
from volleyball_team_inventory_v637 import build as inventory
from volleyball_team_comparison_v643 import BLOCKED
from volleyball_team_form_v4 import team_form,WINDOWS
from volleyball_source_integration_v2 import _stamp

def build(conn,now,season_id,team_id,*,side="overall",opponent_id=None):
    clock=_stamp(now)
    if side not in ("overall","home","away"):raise ValueError("Invalid side")
    for v in (season_id,team_id):
        if type(v) is not int or v<1:raise ValueError("Invalid ID")
    if opponent_id is not None and (type(opponent_id) is not int or opponent_id<1 or opponent_id==team_id):
        raise ValueError("Distinct opponent required")
    base=inventory(conn,clock.isoformat())
    if base["state"]!="audited":
        return {"version":"6.46","state":"schema_missing","missingTables":base["missingTables"]}
    scope=[(r,s) for r in base["rows"] for s in r["seasons"] if s["seasonId"]==season_id]
    if len(scope)!=1:raise ValueError("Select a unique roadmap season")
    league,s=scope[0]
    members={t["teamId"]:t for t in s["teams"] if t["state"] not in BLOCKED}
    if team_id not in members or (opponent_id is not None and opponent_id not in members):raise ValueError("Team outside eligible season membership")
    f=team_form(conn,team_id,clock.isoformat(),season_id=season_id,opponent_id=opponent_id,
                require_observation=True,history_side=side,history_page_size=25)
    history=f["history"]["rows"]
    rows=[];distribution=[]
    for window in WINDOWS:
        v=f["windows"][side][str(window)]
        selected=history[:window]
        if [r["match_id"] for r in selected]!=v["match_ids"]:raise ValueError("Form and set history mismatch")
        for no in range(1,6):
            points=[];applicable=0
            for r in selected:
                if r["sets_for"]+r["sets_against"]<no:continue
                applicable+=1
                for part in r["set_scores"] or []:
                    if part["set_no"]==no:points.append((part["points_for"],part["points_against"]))
            n=len(points)
            wins=sum(p>q for p,q in points)
            rows.append({"window":window,"setNo":no,"selectedMatches":len(selected),
                "applicableSets":applicable,"observedSets":n,"missingSets":applicable-n,
                "coveragePct":round(100*n/applicable,2) if applicable else None,
                "wins":wins,"losses":n-wins,"winRatePct":round(100*wins/n,2) if n else None,
                "averagePointsFor":round(sum(p for p,q in points)/n,2) if n else None,
                "averagePointsAgainst":round(sum(q for p,q in points)/n,2) if n else None,
                "averagePointDifference":round(sum(p-q for p,q in points)/n,2) if n else None})
            for (p,q),count in sorted(Counter(points).items(),key=lambda x:(-x[1],x[0])):
                distribution.append({"window":window,"setNo":no,"score":f"{p}:{q}","count":count,
                    "percent":round(100*count/n,2)})
    return {"version":"6.46","state":"audited","asOf":clock.isoformat(),"targetCompetitions":base["targetCompetitions"],
        "league":{k:league[k] for k in ("key","priority","country","gender","league")},
        "seasonId":season_id,"season":s["label"],"teamId":team_id,"team":members[team_id]["name"],
        "opponentId":opponent_id,"opponent":members[opponent_id]["name"] if opponent_id is not None else None,
        "side":side,"rows":rows,"distribution":distribution,"eligibleMatches":f["eligible_matches"],
        "missingResultEvidence":f["missing_result_evidence"],"verifiedSeasonCoveragePct":None,
        "note":"Set coverage uses applicable played sets within eligible stored result windows. Unplayed sets are excluded. Scores require one consistent complete observed set sequence; missing scores are not estimated. Home/away is nominal."}

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--db",type=Path,required=True);p.add_argument("--now",default=datetime.now(timezone.utc).isoformat())
    p.add_argument("--season-id",type=int,required=True);p.add_argument("--team-id",type=int,required=True)
    p.add_argument("--opponent-id",type=int);p.add_argument("--side",choices=["overall","home","away"],default="overall")
    a=p.parse_args()
    if not a.db.is_file():p.error("Existing DB required")
    conn=sqlite3.connect(a.db.resolve().as_uri()+"?mode=ro",uri=True)
    try:
        conn.execute("PRAGMA query_only=ON")
        print(json.dumps(build(conn,a.now,a.season_id,a.team_id,side=a.side,opponent_id=a.opponent_id),ensure_ascii=False,indent=2))
    finally:conn.close()
if __name__=="__main__":main()
