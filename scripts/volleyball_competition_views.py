"""Competition and head-to-head views from normalized match history."""
from collections import defaultdict
from volleyball_standings import standings
from volleyball_ranking_history import ranking_history
from volleyball_statistics import summarize

def competition_views(fixtures):
    groups=defaultdict(list)
    for m in fixtures:
        if m.get("discipline","indoor")!="indoor" or not m.get("source") or m.get("league_id") is None or m.get("season") is None:
            continue
        groups[(m["source"],str(m["league_id"]),str(m["season"]))].append(m)
    result=[]
    for (source,league,season),matches in sorted(groups.items()):
        names={}
        for m in matches:
            for side in ("home","away"):
                if m.get(side+"_name"): names[m[side+"_id"]]=m[side+"_name"]
        rows=standings(matches,source,league,season)
        for row in rows: row["name"]=names.get(row["team_id"],row["team_id"])
        result.append(dict(source=source,league_id=league,season=season,
                           name=matches[0].get("league_name") or league,
                           country=matches[0].get("country"),provisional=True,rows=rows,
                           history=ranking_history(matches,source,league,season,max_dates=25)))
    return result

def h2h_views(fixtures):
    groups=defaultdict(list)
    for m in fixtures:
        if not m.get("source") or m.get("status")!="finished": continue
        a,b=sorted((m["home_id"],m["away_id"]))
        if a==b: continue
        groups[(m["source"],m.get("discipline","indoor"),a,b)].append(m)
    result=[]
    for (source,discipline,a,b),matches in sorted(groups.items()):
        names={}
        for m in matches:
            for side in ("home","away"):
                if m.get(side+"_name"): names[m[side+"_id"]]=m[side+"_name"]
        windows={}
        for limit in (5,10,15,20,25,None):
            s=summarize(matches,a,limit=limit,discipline=discipline)
            s["trend"]=s["trend"][-25:]
            windows[str(limit) if limit else "all"]=s
        if not windows["all"]["matches"]: continue
        result.append(dict(source=source,discipline=discipline,team_a=a,team_b=b,
                           name_a=names.get(a,a),name_b=names.get(b,b),windows=windows))
    return result
