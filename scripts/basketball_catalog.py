"""Observed basketball league/team catalog and result-based standings.
Not an official table: tie-break rules vary by competition.
"""
from collections import defaultdict
from datetime import datetime, timezone
from zoneinfo import ZoneInfo
from basketball_period_analytics import score_pair
from basketball_dashboard_export import timestamp

def catalog(rows):
    leagues={}
    teams={}
    for r in rows:
        if not isinstance(r,dict):
            continue
        lid,season=r.get("league_id"),r.get("season")
        if not lid or not season:
            continue
        key=(str(lid),str(season))
        league=leagues.setdefault(key,{"league_id":lid,"season":season,"name":None,"country":None,"team_ids":set()})
        for field in ("name","country"):
            v=r.get("league_name" if field=="name" else "country")
            if v and league[field] is None:
                league[field]=v
        for side in ("home","away"):
            tid=r.get(side+"_id")
            if not tid:
                continue
            league["team_ids"].add(tid)
            team=teams.setdefault(tid,{"team_id":tid,"name":None})
            if not team["name"] and r.get(side+"_name"):
                team["name"]=r[side+"_name"]
    return {"leagues":[dict(v,team_ids=sorted(v["team_ids"],key=str)) for k,v in sorted(leagues.items())],
            "teams":sorted(teams.values(),key=lambda x:str(x["team_id"]))}

def standings(rows, league_id, season):
    records=defaultdict(lambda:dict(played=0,wins=0,losses=0,points_for=0,points_against=0))
    by_id=defaultdict(list)
    for r in rows:
        if isinstance(r,dict) and r.get("league_id")==league_id and r.get("season")==season and r.get("status")=="final" and r.get("id"):
            by_id[r["id"]].append(r)
    invalid=0
    for items in by_id.values():
        r=items[0]
        h,a=r.get("home_id"),r.get("away_id")
        score=score_pair(r.get("final"))
        if not h or not a or h==a or score is None or score[0]==score[1] or any((x.get("home_id"),x.get("away_id"),score_pair(x.get("final")))!=(h,a,score) for x in items):
            invalid+=1
            continue
        for tid,pf,pa in ((h,*score),(a,*score[::-1])):
            t=records[tid]
            t["played"]+=1
            t["wins"]+=int(pf>pa)
            t["losses"]+=int(pf<pa)
            t["points_for"]+=pf
            t["points_against"]+=pa
    table=[dict(v,team_id=k,win_pct=round(100*v["wins"]/v["played"],2),margin=v["points_for"]-v["points_against"]) for k,v in records.items()]
    table.sort(key=lambda v:(-v["wins"]/v["played"],-v["margin"],str(v["team_id"])))
    return {"official":False,"league_id":league_id,"season":season,"invalid_matches":invalid,"table":table}

def ranking_history(rows, league_id, season, interval="weekly", zone="Asia/Bangkok"):
    """Unofficial cumulative standings; snapshots at observed match period ends.
    Requires final records and timezone-aware start dates, not publication dates.
    """
    if interval not in ("daily","weekly","monthly"):
        raise ValueError("invalid interval")
    tz=ZoneInfo(zone)
    buckets=defaultdict(list)
    undated=0
    for r in rows:
        if not isinstance(r,dict) or r.get("league_id")!=league_id or r.get("season")!=season or r.get("status")!="final":
            continue
        t=timestamp(r)
        if t is None:
            undated+=1
            continue
        d=datetime.fromtimestamp(t,timezone.utc).astimezone(tz).date()
        if interval=="weekly":
            y,w,_=d.isocalendar()
            key=f"{y}-W{w:02d}"
        elif interval=="monthly":
            key=d.strftime("%Y-%m")
        else:
            key=d.isoformat()
        buckets[key].append(r)
    cumulative=[]
    snapshots=[]
    for key in sorted(buckets):
        cumulative.extend(buckets[key])
        result=standings(cumulative,league_id,season)
        snapshots.append({"period":key,"invalid_matches":result["invalid_matches"],
                          "table":[dict(v,rank=i) for i,v in enumerate(result["table"],1)]})
    return {"official":False,"interval":interval,"timezone":zone,
            "undated_finals":undated,"snapshots":snapshots}

if __name__=="__main__":
    r=dict(id="1",league_id="L",season="2026",status="final",home_id="A",away_id="B",final=[90,80])
    assert len(catalog([r])["teams"])==2
    assert standings([r,r],"L","2026")["table"][0]["wins"]==1
    assert standings([r,dict(r,final=[80,90])],"L","2026")["invalid_matches"]==1
    assert standings([r],"L","2027")["table"]==[]
    first=dict(r,start="2026-11-29T16:00:00Z")
    second=dict(r,id="2",start="2026-11-29T18:00:00Z",final=[70,80])
    history=ranking_history([second,first],"L","2026","daily")
    assert [x["period"] for x in history["snapshots"]]==["2026-11-29","2026-11-30"]
    assert history["snapshots"][1]["table"][0]["played"]==2
    assert ranking_history([r],"L","2026")["undated_finals"]==1
    print("PASS: catalog and standings smoke tests")
