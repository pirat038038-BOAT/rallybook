"""Advanced basketball team metrics from verified box scores.
Possessions are estimates, not official play-by-play counts.
"""
from basketball_player_analytics import count
from basketball_period_analytics import score_pair
from basketball_dashboard_export import timestamp

def box_possessions(box):
    if not isinstance(box,dict):
        return None
    keys=("fga","fta","orb","tov")
    vals=[count(box.get(k)) for k in keys]
    if any(v is None for v in vals):
        return None
    fga,fta,orb,tov=vals
    n=fga+0.44*fta-orb+tov
    return n if n>0 else None

def game_metrics(row, team):
    if row.get("status")!="final" or row.get("home_id")==row.get("away_id") or team not in (row.get("home_id"),row.get("away_id")):
        return None
    score=score_pair(row.get("final"))
    if score is None or score[0]==score[1]:
        return None
    side=0 if row["home_id"]==team else 1
    hp,ap=box_possessions(row.get("home_box")),box_possessions(row.get("away_box"))
    if hp is None or ap is None:
        return None
    poss=(hp+ap)/2
    pf,pa=score[side],score[1-side]
    # Pace normalized to explicitly supplied regulation length. Do not infer OT minutes.
    regulation=row.get("regulation_minutes")
    elapsed=row.get("elapsed_game_minutes")
    pace=poss*regulation/elapsed if type(regulation) is int and regulation in (40,48) and type(elapsed) is int and elapsed>=regulation else None
    return dict(possessions=poss,points_for=pf,points_against=pa,
                offensive_rating=100*pf/poss,defensive_rating=100*pa/poss,
                net_rating=100*(pf-pa)/poss,pace=pace)

def team_efficiency(rows,team,limit=None,league=None,season=None,venue="overall"):
    if venue not in ("overall","home","away") or (limit is not None and (type(limit) is not int or limit<1)):
        raise ValueError("invalid filter")
    groups={}
    for row in rows:
        if not isinstance(row,dict) or not row.get("id") or row.get("status")!="final" or team not in (row.get("home_id"),row.get("away_id")):
            continue
        if league is not None and row.get("league_id")!=league or season is not None and row.get("season")!=season:
            continue
        if venue!="overall" and row.get(venue+"_id")!=team:
            continue
        t=timestamp(row)
        if t is not None:
            groups.setdefault(row["id"],[]).append((t,row))
    selected=sorted(groups.values(),key=lambda g:max(x[0] for x in g),reverse=True)[:limit]
    logs=[]
    for g in reversed(selected):
        t,r=g[0]
        metrics=game_metrics(r,team) if all(x==g[0] for x in g) else None
        logs.append({"id":r["id"],"start":r["start"],"metrics":metrics})
    valid=[x["metrics"] for x in logs if x["metrics"] is not None]
    poss=sum(x["possessions"] for x in valid)
    pace=[x["pace"] for x in valid if x["pace"] is not None]
    def ratio(field):
        return 100*sum(x[field] for x in valid)/poss if poss else None
    off,defense=ratio("points_for"),ratio("points_against")
    summary={"offensive_rating":off,"defensive_rating":defense,"net_rating":off-defense if off is not None else None,"pace":sum(pace)/len(pace) if pace else None}
    def rounded(d):
        return {k:round(v,2) if v is not None else None for k,v in d.items()}
    return {"method":"estimated possessions = mean of team and opponent (FGA + 0.44*FTA - ORB + TOV)",
            "selected":len(selected),"valid":len(valid),"pace_sample":len(pace),
            "coverage_pct":round(100*len(valid)/len(selected),2) if selected else None,
            "summary":rounded(summary),"series":[dict(x,metrics=rounded(x["metrics"]) if x["metrics"] else None) for x in logs]}

if __name__=="__main__":
    box=dict(fga=80,fta=25,orb=10,tov=9)
    m=dict(id="1",start="2026-11-30T12:00:00Z",status="final",home_id="A",away_id="B",final=[100,90],home_box=box,away_box=box,regulation_minutes=40,elapsed_game_minutes=40)
    a=team_efficiency([m,m],"A")
    assert a["selected"]==1 and a["valid"]==1
    assert a["summary"]["offensive_rating"]==111.11
    assert a["summary"]["pace"]==90
    assert team_efficiency([m],"B")["summary"]["net_rating"]==-11.11
    assert team_efficiency([dict(m,home_box={})],"A")["coverage_pct"]==0
    assert team_efficiency([m,dict(m,final=[99,90])],"A")["valid"]==0
    assert game_metrics(dict(m,elapsed_game_minutes=None),"A")["pace"] is None
    print("PASS: advanced basketball team metrics")
