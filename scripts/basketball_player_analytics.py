"""Player game logs and profiles from normalized basketball box scores.
Missing statistics are not treated as zero. Shooting rates use total attempts.
"""
from statistics import mean
from basketball_dashboard_export import timestamp

COUNT_FIELDS=("points","rebounds","assists","steals","blocks","turnovers")
SHOTS=("fg","three","ft")
ADVANCED=("efg_pct","ts_pct","efficiency")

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
        fgm,fga=stats["fg_made"],stats["fg_attempts"]
        threes,threea=stats["three_made"],stats["three_attempts"]
        ftm,fta=stats["ft_made"],stats["ft_attempts"]
        points=stats["points"]
        coherent=all(v is not None for v in (fgm,fga,threes,threea)) and threes<=fgm and threea<=fga and fgm-threes<=fga-threea
        stats["efg_pct"]=round(100*(fgm+0.5*threes)/fga,2) if coherent and fga else None
        denominator=2*(fga+0.44*fta) if fga is not None and fta is not None else 0
        stats["ts_pct"]=round(100*points/denominator,2) if points is not None and denominator>0 else None
        required=[stats[k] for k in COUNT_FIELDS]+[fgm,fga,ftm,fta]
        stats["efficiency"]=points+stats["rebounds"]+stats["assists"]+stats["steals"]+stats["blocks"]-(fga-fgm)-(fta-ftm)-stats["turnovers"] if all(v is not None for v in required) else None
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
    for k in ADVANCED:
        valid=[r["stats"] for r in logs if r["stats"][k] is not None]
        if k=="efg_pct":
            denominator=sum(v["fg_attempts"] for v in valid)
            value=100*sum(v["fg_made"]+0.5*v["three_made"] for v in valid)/denominator if denominator else None
        elif k=="ts_pct":
            denominator=2*sum(v["fg_attempts"]+0.44*v["ft_attempts"] for v in valid)
            value=100*sum(v["points"] for v in valid)/denominator if denominator else None
        else:
            value=mean(v[k] for v in valid) if valid else None
        summary[k]=dict(sample=len(valid),average=round(value,2) if value is not None else None)
        if k in ("efg_pct","ts_pct"):
            summary[k]["attempts"]=sum(v["fg_attempts"]+(v["ft_attempts"] if k=="ts_pct" else 0) for v in valid)
    return dict(player_id=player_id,games=len(logs),conflicting_matches=conflicts,undated=undated,summary=summary,series=list(reversed(logs)))

def leaderboard(rows, metric="points", min_games=3, min_attempts=10, season=None, league=None, limit=None):
    """Statistical leaders, not official rankings. Minimum sample per metric."""
    if metric not in (*COUNT_FIELDS,"minutes","plus_minus",*(k+"_pct" for k in SHOTS),*ADVANCED):
        raise ValueError("unknown metric")
    if type(min_games) is not int or min_games<1 or type(min_attempts) is not int or min_attempts<1:
        raise ValueError("invalid sample threshold")
    grouped={}
    for row in rows:
        if isinstance(row,dict) and row.get("player_id"):
            grouped.setdefault(row["player_id"],[]).append(row)
    result=[]
    for pid, games in grouped.items():
        profile=player_profile(games,pid,season=season,league=league,limit=limit)
        stat=profile["summary"][metric]
        value=stat.get("percentage",stat.get("average"))
        if stat["sample"]<min_games or value is None or ("attempts" in stat and stat["attempts"]<min_attempts):
            continue
        result.append(dict(player_id=pid,value=value,sample=stat["sample"],games=profile["games"]))
    # Fewer turnovers is not necessarily better without playing-time context.
    result.sort(key=lambda x:(-x["value"],str(x["player_id"])))
    last=None
    rank=0
    for i,row in enumerate(result,1):
        if row["value"]!=last:
            rank=i
        row["rank"]=rank
        last=row["value"]
    return dict(metric=metric,official=False,order="descending",min_games=min_games,min_attempts=min_attempts,table=result)

def compare_players(rows, player_a, player_b, **filters):
    if not player_a or not player_b or player_a==player_b:
        raise ValueError("distinct player IDs required")
    rows=list(rows)
    return {"A":player_profile(rows,player_a,**filters),"B":player_profile(rows,player_b,**filters)}

def observed_affiliations(rows, player_id):
    """Team appearances are evidence of participation, not confirmed transfers."""
    from datetime import datetime, timezone
    teams={}
    for row in rows:
        if not isinstance(row,dict) or row.get("player_id")!=player_id or row.get("played") is not True or row.get("status")!="final":
            continue
        t=timestamp(row)
        team=row.get("team_id")
        if t is None or not team or not row.get("match_id"):
            continue
        teams.setdefault(team,{}).setdefault(row["match_id"],t)
    def iso(t):
        return datetime.fromtimestamp(t,timezone.utc).isoformat()
    records=[dict(team_id=k,first_observed=iso(min(v.values())),last_observed=iso(max(v.values())),games=len(v)) for k,v in teams.items()]
    return {"player_id":player_id,"confirmed_transfers":None,"observed_teams":sorted(records,key=lambda x:x["first_observed"])}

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
    c=dict(a,player_id="Q",points=20,team_id="T2")
    assert leaderboard([a,c],"points",min_games=1)["table"][0]["player_id"]=="Q"
    assert leaderboard([a],"fg_pct",min_games=1,min_attempts=3)["table"]==[]
    assert compare_players([a,c],"P","Q")["B"]["games"]==1
    assert observed_affiliations([c,c],"Q")["observed_teams"][0]["games"]==1
    assert observed_affiliations([c],"Q")["confirmed_transfers"] is None
    x=dict(a,points=24,rebounds=5,assists=4,steals=2,blocks=1,turnovers=3,fg_made=8,fg_attempts=16,three_made=4,three_attempts=8,ft_made=4,ft_attempts=4)
    stats=player_profile([x],"P")["summary"]
    assert stats["efg_pct"]["average"]==62.5
    assert stats["ts_pct"]["average"]==67.57
    assert stats["efficiency"]["average"]==25
    assert player_profile([dict(x,three_made=9)],"P")["summary"]["efg_pct"]["average"] is None
    print("PASS: player profile, leaderboard, comparison, affiliation and advanced metrics smoke tests")
