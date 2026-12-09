"""Nidromo private-use volleyball capability probe. Aggregate results only."""
import argparse
import datetime as dt
import json
import os
import re
import urllib.error
import urllib.parse
import urllib.request
import uuid
from collections import Counter
from zoneinfo import ZoneInfo

BASE="https://api.nidromo.io"
MAX_BYTES=1024*1024
LIMIT=10
TZ=ZoneInfo("Asia/Bangkok")
FIELDS=("id","updated_at","result_received_at","season","scheduled_at","time_tbd","status","matchday","home_team_id","home_team","away_team_id","away_team","home_score","away_score","season_id","competition_id","competition","official")
class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self,*args,**kwargs):return None
def ident(v):
    try:return isinstance(v,str) and str(uuid.UUID(v))==v and uuid.UUID(v).int!=0
    except (ValueError,TypeError):return False
def stamp(v):
    try:
        t=dt.datetime.fromisoformat(v.replace("Z","+00:00"))
        return t if t.utcoffset() is not None else None
    except (ValueError,TypeError,AttributeError):return None
def request(path,params,key):
    if path not in ("/v1/matches","/v1/standings"):raise ValueError("Unexpected endpoint")
    req=urllib.request.Request(BASE+path+"?"+urllib.parse.urlencode(params),headers={"Authorization":"Bearer "+key,"Accept":"application/json","User-Agent":"Rallybook-Nidromo/1"})
    try:
        with urllib.request.build_opener(NoRedirect()).open(req,timeout=20) as res:
            if res.headers.get_content_type()!="application/json":raise ValueError("Expected JSON")
            raw=res.read(MAX_BYTES+1)
            if len(raw)>MAX_BYTES:raise ValueError("Oversized response")
            return "ok",json.loads(raw)
    except urllib.error.HTTPError as e:return "http_"+str(e.code),None
    except (OSError,ValueError,UnicodeError):return "network_or_invalid_response",None
def rows(doc,limit):
    if not isinstance(doc,dict) or not isinstance(doc.get("data"),list) or len(doc["data"])>limit or not all(isinstance(r,dict) for r in doc["data"]):raise ValueError("Unexpected response schema")
    return doc["data"]
def matches(doc,day):
    data=rows(doc,LIMIT)
    ids=Counter(r.get("id") for r in data if ident(r.get("id")))
    good=[]
    for r in data:
        if not ident(r.get("id")) or ids[r["id"]]!=1 or r.get("sport")!="volleyball":continue
        start=stamp(r.get("scheduled_at"))
        if r.get("time_tbd") is not False or not start or start.astimezone(TZ).date().isoformat()!=day:continue
        if r.get("official") is not True or not all(ident(r.get(k)) for k in ("home_team_id","away_team_id")) or r["home_team_id"]==r["away_team_id"]:continue
        if r.get("carried_over_from") is not None:continue
        if r.get("status") not in ("scheduled","live","finished"):continue
        good.append(r)
    meta=doc.get("meta",{})
    result={"status":"ok","rows":len(data),"verifiedSampleIdentities":len(good),"fieldPresence":{k:sum(r.get(k) is not None and r.get(k)!="" for r in good) for k in FIELDS},"hasMore":bool(meta.get("next")) if isinstance(meta,dict) else None}
    # Never print provider identifiers, names, or raw response.
    seasons=sorted({r["season_id"] for r in good if ident(r.get("season_id")) and ident(r.get("competition_id"))})
    return result,seasons
def standings(doc):
    data=rows(doc,5000)
    counts=Counter((r.get("group"),r["team_id"]) for r in data if ident(r.get("team_id")) and (r.get("group") is None or isinstance(r.get("group"),str)))
    good=[]
    for r in data:
        team=r.get("team_id");group=r.get("group")
        if not ident(team) or not (group is None or isinstance(group,str)) or counts[group,team]!=1:continue
        values=[r.get(k) for k in ("rank","points","played","won","lost")]
        if any(v is not None and (type(v) is not int or v<0 or v>100000) for v in values):continue
        rank,points,played,won,lost=values
        if rank==0 or played is not None and (any(v is not None and v>played for v in (won,lost)) or won is not None and lost is not None and won+lost!=played):continue
        good.append(r)
    return {"status":"ok","rows":len(data),"validatedRows":len(good),"fieldPresence":{k:sum(r.get(k) is not None for r in good) for k in ("rank","points","played","won","lost")},"scope":"one_sample_season_not_verified_cross_provider"}
def probe(day,key,fetch=request):
    d=dt.date.fromisoformat(day)
    if d.isoformat()!=day:raise ValueError("Expected YYYY-MM-DD")
    report={"source":"Nidromo","scope":"private_capability_only_no_raw_export","date":day,"requests":0}
    if not isinstance(key,str) or not re.fullmatch(r"[\x21-\x7e]{1,512}",key):
        return {**report,"status":"missing_or_invalid_secret"}
    start=dt.datetime.combine(d,dt.time.min,TZ).astimezone(dt.timezone.utc)
    end=start+dt.timedelta(days=1)-dt.timedelta(microseconds=1)
    status,doc=fetch("/v1/matches",{"sport":"volleyball","from":start.isoformat(),"to":end.isoformat(),"official":"true","limit":LIMIT},key)
    report["requests"]=1
    if status!="ok":return {**report,"status":status}
    try:report["matches"],seasons=matches(doc,day)
    except ValueError:return {**report,"status":"unexpected_match_schema"}
    report["status"]="ok"
    if not seasons:return {**report,"standings":{"status":"no_verified_sample_season"}}
    status,doc=fetch("/v1/standings",{"season":seasons[0]},key)
    report["requests"]=2
    try:report["standings"]=standings(doc) if status=="ok" else {"status":status}
    except ValueError:report["standings"]={"status":"unexpected_standings_schema"}
    return report
def self_test():
    day="2026-12-09"
    uid=lambda i:str(uuid.UUID(int=i))
    r={"id":uid(1),"status":"scheduled","sport":"volleyball","scheduled_at":"2026-12-08T18:00:00Z","time_tbd":False,"official":True,"home_team_id":uid(2),"away_team_id":uid(3),"season_id":uid(4),"competition_id":uid(5),"home_team":"Private A","home_score":0}
    calls=[]
    def fetch(path,params,key):
        calls.append(path)
        if path=="/v1/matches":return "ok",{"data":[r],"meta":{"next":"/opaque"}}
        assert params=={"season":uid(4)}
        return "ok",{"data":[{"team_id":uid(2),"group":None,"rank":1,"points":0,"played":0,"won":0,"lost":0}]}
    result=probe(day,"synthetic",fetch)
    assert result["requests"]==2 and result["matches"]["verifiedSampleIdentities"]==1 and result["standings"]["fieldPresence"]["points"]==1
    assert "Private A" not in json.dumps(result) and uid(4) not in json.dumps(result)
    assert probe(day,"",fetch)["requests"]==0
    assert probe(day,"synthetic",lambda *a:("http_429",None))["requests"]==1
    assert matches({"data":[r,r]},day)[0]["verifiedSampleIdentities"]==0
    assert matches({"data":[dict(r,time_tbd=True)]},day)[0]["verifiedSampleIdentities"]==0
    for patch in ({"status":"awarded"},{"status":"annulled"},{"status":"postponed"},{"carried_over_from":uid(9)}):
        assert matches({"data":[dict(r,**patch)]},day)[0]["verifiedSampleIdentities"]==0
    assert standings({"data":[{"team_id":uid(2),"played":2,"won":2,"lost":1}]})["validatedRows"]==0
    print("PASS Nidromo bounded private match and standings probe")
if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("--self-test",action="store_true")
    p.add_argument("--date",default=dt.datetime.now(TZ).date().isoformat())
    a=p.parse_args()
    if a.self_test:self_test()
    else:print(json.dumps(probe(a.date,os.environ.get("NIDROMO_API_KEY","")),ensure_ascii=False))
