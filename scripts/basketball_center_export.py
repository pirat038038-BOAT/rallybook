"""Build one portable league/team/player analytics bundle from normalized records.
No network requests. Input IDs must be stable strings across both datasets.
"""
import argparse
import json
import os
import tempfile
from pathlib import Path
from collections import defaultdict
from basketball_catalog import catalog, standings, ranking_history
from basketball_dashboard_export import build
from basketball_player_analytics import player_profile, leaderboard, observed_affiliations, COUNT_FIELDS, SHOTS, ADVANCED
from basketball_weekly_reports import reports
from basketball_efficiency import team_efficiency

def scope(rows, league, season):
    return [r for r in rows if isinstance(r,dict) and r.get("league_id")==league and r.get("season")==season]

def build_center(matches, players, league, season, team, opponent=None, venue="overall", limit=None):
    m=scope(matches,league,season)
    p=scope(players,league,season)
    ids={r.get(k) for r in m for k in ("home_id","away_id") if r.get(k)}
    if team not in ids:
        raise ValueError("team not observed in selected league/season")
    if opponent and (opponent not in ids or opponent==team):
        raise ValueError("opponent must be a distinct observed team")
    player_groups=defaultdict(list)
    for row in p:
        if row.get("player_id"):
            player_groups[row["player_id"]].append(row)
    metrics=(*COUNT_FIELDS,"minutes","plus_minus",*(k+"_pct" for k in SHOTS),*ADVANCED)
    profiles=[]
    for pid,rows in sorted(player_groups.items(),key=lambda x:str(x[0])):
        profile=player_profile(rows,pid,limit=limit)
        if profile["games"]:
            profile["name"]=next((r["player_name"] for r in rows if r.get("player_name")),None)
            profile["affiliations"]=observed_affiliations(rows,pid)
            profiles.append(profile)
    return {"schema":"basketball-center-v1","official":False,"league_id":league,"season":season,
            "catalog":catalog(m),"team_dashboard":build(m,team,opponent,league,season,venue,limit),
            "standings":standings(m,league,season),
            "efficiency":team_efficiency(m,team,limit,league,season,venue),
            "ranking_history":{i:ranking_history(m,league,season,i) for i in ("daily","weekly","monthly")},
            "player_profiles":profiles,
            "leaderboards":{k:leaderboard(p,k,season=season,league=league) for k in metrics},
            "reports":{i:reports(m,p,league,season,i) for i in ("weekly","monthly")},
            "input_counts":{"matches":len(m),"player_rows":len(p)},
            "scope":{"team":team,"opponent":opponent,"venue":venue,"limit":limit}}

def read_array(path):
    data=json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(data,list):
        raise ValueError("expected JSON array: "+str(path))
    return data

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("matches",type=Path)
    p.add_argument("output",type=Path)
    p.add_argument("--players",type=Path)
    p.add_argument("--league",required=True)
    p.add_argument("--season",required=True)
    p.add_argument("--team",required=True)
    p.add_argument("--opponent")
    p.add_argument("--venue",choices=("overall","home","away"),default="overall")
    p.add_argument("--limit",type=int,choices=(5,10,15,20,25,30,50))
    a=p.parse_args()
    output=build_center(read_array(a.matches),read_array(a.players) if a.players else [],
                        a.league,a.season,a.team,a.opponent,a.venue,a.limit)
    a.output.parent.mkdir(parents=True,exist_ok=True)
    with tempfile.NamedTemporaryFile(mode="w",encoding="utf-8",dir=a.output.parent,delete=False) as f:
        tmp=Path(f.name)
        try:
            json.dump(output,f,ensure_ascii=False,allow_nan=False)
            f.close()
            os.replace(tmp,a.output)
        finally:
            tmp.unlink(missing_ok=True)

if __name__=="__main__":
    main()
