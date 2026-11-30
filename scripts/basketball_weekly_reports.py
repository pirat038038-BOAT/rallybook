"""Observed weekly/monthly leaders; no fabricated statistics."""
from collections import defaultdict
from datetime import datetime, timezone
from zoneinfo import ZoneInfo
from basketball_dashboard_export import timestamp
from basketball_catalog import standings
from basketball_player_analytics import leaderboard

def bucket(row, interval, tz):
    t=timestamp(row)
    if t is None:
        return None
    day=datetime.fromtimestamp(t,timezone.utc).astimezone(tz).date()
    if interval=="monthly":
        return day.strftime("%Y-%m")
    year,week,_=day.isocalendar()
    return f"{year}-W{week:02d}"

def reports(matches, players, league, season, interval="weekly", zone="Asia/Bangkok", min_games=2, min_attempts=10):
    if interval not in ("weekly","monthly"):
        raise ValueError("invalid interval")
    if type(min_games) is not int or min_games<1:
        raise ValueError("invalid min_games")
    tz=ZoneInfo(zone)
    buckets=defaultdict(lambda:{"matches":[],"players":[]})
    undated={"matches":0,"players":0}
    for key,rows in (("matches",matches),("players",players)):
        for r in rows:
            if not isinstance(r,dict) or r.get("league_id")!=league or r.get("season")!=season or r.get("status")!="final":
                continue
            period=bucket(r,interval,tz)
            if period is None:
                undated[key]+=1
                continue
            buckets[period][key].append(r)
    results=[]
    for period,data in sorted(buckets.items()):
        teams=standings(data["matches"],league,season)
        leaders=[dict(row,rank=i) for i,row in enumerate((x for x in teams["table"] if x["played"]>=min_games),1)]
        stats={metric:leaderboard(data["players"],metric,min_games,min_attempts,season,league)["table"] for metric in ("points","rebounds","assists","steals","blocks","fg_pct","three_pct","ft_pct","efg_pct","ts_pct","efficiency")}
        results.append({"period":period,"team_leaders":leaders,"player_leaders":stats,"invalid_matches":teams["invalid_matches"]})
    return {"official":False,"interval":interval,"timezone":zone,"league_id":league,"season":season,"min_games":min_games,"min_attempts":min_attempts,"undated":undated,"reports":results}

if __name__=="__main__":
    m=dict(id="1",league_id="L",season="2026",status="final",home_id="A",away_id="B",final=[90,80],start="2026-11-29T18:00:00Z")
    p=dict(player_id="P",match_id="1",league_id="L",season="2026",status="final",played=True,start=m["start"],points=20)
    r=reports([m,m],[p,p],"L","2026",min_games=1)
    assert r["reports"][0]["period"]=="2026-W49"
    assert r["reports"][0]["team_leaders"][0]["played"]==1
    assert r["reports"][0]["player_leaders"]["points"][0]["value"]==20
    assert reports([m],[p],"L","2026")["reports"][0]["team_leaders"]==[]
    assert reports([m],[p],"L","2026","monthly",min_games=1)["reports"][0]["period"]=="2026-11"
    print("PASS: periodic basketball reports smoke tests")
