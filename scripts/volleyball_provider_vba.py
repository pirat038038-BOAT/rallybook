"""Optional VolleyballAPI.com adapter for the documented matches endpoint.
No odds are supplied by this adapter. See https://volleyballapi.com/documentation/matches
"""
import json
from urllib.parse import urlencode
from urllib.request import Request
from urllib.error import HTTPError
from volleyball_feed import validate,secure_open

BASE="https://api.volleyballapi.com/v1/matches"
SOURCE="volleyballapi"

def normalize(row):
    a,b=row["team_a"],row["team_b"]
    comp=row.get("competition") or {}
    score=row.get("score") or {}
    sets=sorted(row.get("sets") or [],key=lambda s:s["set"])
    # Incomplete finished scores must never be used for statistics.
    if row["status"]=="finished" and row.get("sets_complete") is not True:
        sets=[]
    return dict(id=SOURCE+":"+row["id"],source=SOURCE,home_id=a["id"],away_id=b["id"],
        home_name=a.get("name"),away_name=b.get("name"),start_at=row["start_utc"],
        status=row["status"],discipline=row["discipline"],gender=row.get("gender"),
        league_id=comp.get("id"),league_name=comp.get("name"),season=comp.get("season"),
        home_sets=score.get("a"),away_sets=score.get("b"),
        sets=[[s["a"],s["b"]] for s in sets],updated_at=row.get("updated_utc"),
        round=row.get("round"),pool=row.get("pool"))

def fetch_dates(dates,token,max_pages=10,opener=secure_open):
    if not token: raise ValueError("Missing VolleyballAPI key")
    if not 1<=max_pages<=100: raise ValueError("Invalid request budget")
    fixtures={}
    calls=0
    for date in dict.fromkeys(dates):
        page=1
        while True:
            if calls>=max_pages: raise RuntimeError("Page budget exhausted; previous report retained")
            req=Request(BASE+"?"+urlencode(dict(date=date,page=page,per_page=50)),
                        headers={"Authorization":"Bearer "+token,"Accept":"application/json"})
            calls+=1
            try:
                with opener(req,timeout=30) as res:
                    raw=res.read(10_000_001)
            except HTTPError as e:
                raise RuntimeError("VolleyballAPI HTTP "+str(e.code)) from None
            if len(raw)>10_000_000: raise ValueError("Provider response too large")
            data=json.loads(raw)
            if not isinstance(data.get("data"),list) or not isinstance(data.get("meta"),dict):
                raise ValueError("Invalid provider response")
            for row in data["data"]:
                m=normalize(row)
                fixtures[m["id"]]=m
            nxt=data["meta"].get("next_page")
            if nxt is None: break
            if type(nxt) is not int or nxt<=page: raise ValueError("Invalid pagination")
            page=nxt
    return validate(dict(fixtures=list(fixtures.values()),odds=[]))
