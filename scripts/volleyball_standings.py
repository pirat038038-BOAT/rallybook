"""Compute provisional indoor volleyball standings from validated match results.
Not official standings: competition-specific penalties and tie rules may differ.
"""
from volleyball_statistics import summarize

def standings(fixtures, source, league_id, season):
    scoped=[m for m in fixtures if m.get("source")==source and str(m.get("league_id"))==str(league_id) and str(m.get("season"))==str(season) and m.get("discipline","indoor")=="indoor"]
    teams={m[k] for m in scoped for k in ("home_id","away_id")}
    rows=[]
    for team in teams:
        stats=summarize(scoped,team,limit=None)
        dist=stats["score_distribution"]
        points=3*(dist.get("3:0",0)+dist.get("3:1",0))+2*dist.get("3:2",0)+dist.get("2:3",0)
        sw,sl=stats["sets_won"],stats["sets_lost"]
        pf,pa=stats["points_for"],stats["points_against"]
        rows.append({"team_id":team,"played":stats["matches"],"wins":stats["wins"],"losses":stats["losses"],
                     "league_points":points,"sets_for":sw,"sets_against":sl,"points_for":pf,"points_against":pa,
                     "set_ratio":sw/sl if sl else None,"point_ratio":pf/pa if pa else None})
    def ratio(a,b):
        return a/b if b else (float("inf") if a else 0)
    rows.sort(key=lambda r:(-r["wins"],-r["league_points"],-ratio(r["sets_for"],r["sets_against"]),-ratio(r["points_for"],r["points_against"]),str(r["team_id"])))
    for i,r in enumerate(rows,1): r["provisional_position"]=i
    return rows
