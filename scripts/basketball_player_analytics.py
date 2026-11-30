"""Player game logs and profiles from normalized basketball box scores.
Missing statistics are not treated as zero. Shooting rates use total attempts.
"""
from statistics import mean
from basketball_dashboard_export import timestamp

COUNT_FIELDS=("points","rebounds","assists","steals","blocks","turnovers")
SHOTS=("fg","three","ft")

def number(value):
    return value if type(value) in (int,float) and 0<=value<float("inf") else None

def count(value):
    return value if type(value) is int and value>=0 else None

def player_profile(rows, player_id, team=None, season=None, league=None, limit=10):
    if limit is not None and (type(limit) is not int or limit<1):
        raise ValueError("invalid limit")
    groups={}
    undated=0
    for r in rows:
        if not isinstance(r,dict) or r.get("player_id")!=player_id or r.get("status")!="final" or not r.get("match_id"):
            continue
        if r.get("played") is not True:
            continue
        if any(v is not None and r.get(k)!=v for k,v in (("team_id",team),("season",season),("league_id",league))):
            continue
        t=timestamp(r)
        if t is None:
            undated+=1
            continue
        groups.setdefault(r["match_id"],[]).append((t,r))
    conflicts=sum(any(x!=g[0] for x in g[1:]) for g in groups.values())
    selected=sorted((g[0] for g in groups.values() if all(x==g[0] for x in g)),key=lambda x:x[0],reverse=True)[:limit]
    logs=[]
    for _,r in selected:
        stats={k:count(r.get(k)) for k in COUNT_FIELDS}
        stats["minutes"]=number(r.get("minutes"))
        pm=r.get("plus_minus")
        stats["plus_minus"]=pm if type(pm) is int else None
        for k in SHOTS:
            made,attempts=count(r.get(k+"_made")),count(r.get(k+"_attempts"))
            valid=made is not None and attempts is not None and made<=attempts
            stats[k+"_made"]=made if valid else None
            stats[k+"_attempts"]=attempts if valid else None
            stats[k+"_pct"]=round(100*made/attempts,2) if valid and attempts else None
        logs.append(dict(match_id=r["match_id"],start=r["start"],team_id=r.get("team_id"),
                         opponent_id=r.get("opponent_id"),stats=stats))
    summary={}
    for k in (*COUNT_FIELDS,"minutes","plus_minus"):
        values=[r["stats"][k] for r in logs if r["stats"][k] is not None]
        summary[k]=dict(sample=len(values),average=round(mean(values),2) if values else None)
    for k in SHOTS:
        values=[(r["stats"][k+"_made"],r["stats"][k+"_attempts"]) for r in logs if r["stats"][k+"_attempts"] is not None]
        made=sum(x for x,y in values)
        attempts=sum(y for x,y in values)
        summary[k+"_pct"]=dict(sample=len(values),made=made,attempts=attempts,percentage=round(100*made/attempts,2) if attempts else None)
    return dict(player_id=player_id,games=len(logs),conflicting_matches=conflicts,undated=undated,summary=summary,series=list(reversed(logs)))

if __name__=="__main__":
    a=dict(player_id="P",match_id="1",status="final",played=True,start="2026-11-29T12:00:00Z",points=10,fg_made=1,fg_attempts=2,plus_minus=-5)
    b=dict(a,match_id="2",start="2026-11-30T12:00:00Z",points=None,fg_made=9,fg_attempts=10)
    p=player_profile([a,a,b],"P",limit=None)
    assert p["games"]==2 and p["summary"]["points"]["average"]==10
    assert p["summary"]["points"]["sample"]==1
    assert p["summary"]["fg_pct"]["percentage"]==83.33
    assert p["summary"]["plus_minus"]["average"]==-5
    assert player_profile([a,dict(a,points=11)],"P")["conflicting_matches"]==1
    assert player_profile([dict(a,played=False)],"P")["games"]==0
    print("PASS: player profile smoke tests")
