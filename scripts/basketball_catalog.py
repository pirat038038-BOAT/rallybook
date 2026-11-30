"""Observed basketball league/team catalog and result-based standings.
Not an official table: tie-break rules vary by competition.
"""
from collections import defaultdict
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

if __name__=="__main__":
    r=dict(id="1",league_id="L",season="2026",status="final",home_id="A",away_id="B",final=[90,80])
    assert len(catalog([r])["teams"])==2
    assert standings([r,r],"L","2026")["table"][0]["wins"]==1
    assert standings([r,dict(r,final=[80,90])],"L","2026")["invalid_matches"]==1
    assert standings([r],"L","2027")["table"]==[]
    print("PASS: catalog and standings smoke tests")
