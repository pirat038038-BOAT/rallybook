"""Build a competition catalogue from normalized provider fixtures, not guessed league IDs."""
from collections import defaultdict

def competition_catalog(fixtures):
    leagues = {}
    for m in fixtures:
        source=m.get("source")
        league=m.get("league_id")
        if not source or not league:
            continue
        key=(str(source),str(league),m.get("discipline","indoor"))
        if key not in leagues:
            leagues[key]={"source":key[0],"league_id":key[1],"discipline":key[2],
                "country":m.get("country"),"name":m.get("league_name"),
                "gender":m.get("gender"),"division":m.get("division"),
                "age_group":m.get("age_group"),"seasons":set(),"matches":set(),"teams":set()}
        row=leagues[key]
        if m.get("season") is not None: row["seasons"].add(str(m["season"]))
        if m.get("id") is not None: row["matches"].add(str(m["id"]))
        for field in ("home_id","away_id"):
            if m.get(field) is not None: row["teams"].add(str(m[field]))
    result=[]
    for row in leagues.values():
        result.append(dict(row,seasons=sorted(row["seasons"]),matches=len(row["matches"]),teams=len(row["teams"])))
    return sorted(result,key=lambda r:(r["country"] or "",r["name"] or "",r["source"],r["league_id"]))

def team_catalog(fixtures):
    teams={}
    for m in fixtures:
        if not m.get("source"): continue
        for side in ("home","away"):
            team=m.get(side+"_id")
            if team is None: continue
            key=(m["source"],str(team),m.get("discipline","indoor"))
            row=teams.setdefault(key,{"source":key[0],"team_id":key[1],"discipline":key[2],"name":None,"matches":set()})
            if m.get(side+"_name"): row["name"]=m[side+"_name"]
            if m.get("id") is not None: row["matches"].add(str(m["id"]))
    return [dict(row,matches=len(row["matches"])) for _,row in sorted(teams.items())]
