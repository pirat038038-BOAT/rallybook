"""Read-only initial football source capability check. No provider payload publication."""
import datetime as dt
import json
import os
import re
import sys
from urllib.request import Request, build_opener, HTTPRedirectHandler
from urllib.error import HTTPError
from pathlib import Path

OPEN_BASE = "https://raw.githubusercontent.com/openfootball/football.json/master/2026-27/"
OPEN_FILES = ("de.1","en.1","en.2","es.1","fr.1","it.1","nl.1","pt.1")
SPORTMONKS = "https://api.sportmonks.com/v3/football/leagues?per_page=50"

class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self,*args,**kwargs):
        return None

def fetch(url,token=None):
    headers={"Accept":"application/json","User-Agent":"Rallybook-football-source-check/1"}
    if token is not None:
        headers["Authorization"]=token
    try:
        with build_opener(NoRedirect()).open(Request(url,headers=headers),timeout=20) as response:
            raw=response.read(2_000_001)
            if len(raw)>2_000_000:return "response_too_large",None
            return "ok",json.loads(raw)
    except HTTPError as error:
        return "http_"+str(error.code),None
    except Exception:
        return "network_or_invalid_json",None

def label(v):
    return isinstance(v,str) and 0<len(v.strip())<=160 and not re.search(r"[\x00-\x1f<>]",v)

def score(v):
    return isinstance(v,list) and len(v)==2 and all(type(n) is int and 0<=n<=99 for n in v)

def openfootball_summary(doc):
    if not isinstance(doc,dict) or not label(doc.get("name")) or not isinstance(doc.get("matches"),list) or len(doc["matches"])>2000:
        return {"status":"invalid_schema"}
    seen=set();valid=0;final=0;with_time=0;rejected=0;duplicate=0
    for row in doc["matches"]:
        if not isinstance(row,dict) or not all(label(row.get(k)) for k in ("team1","team2","date")) or row["team1"].strip().casefold()==row["team2"].strip().casefold():
            rejected+=1;continue
        try:
            day=dt.date.fromisoformat(row["date"])
            if day.isoformat()!=row["date"]:raise ValueError()
        except ValueError:
            rejected+=1;continue
        key=(row["date"],row["team1"].strip().casefold(),row["team2"].strip().casefold())
        if key in seen:
            duplicate+=1;continue
        seen.add(key);valid+=1
        sc=row.get("score")
        if isinstance(sc,dict) and score(sc.get("ft")):final+=1
        if isinstance(row.get("time"),str) and re.fullmatch(r"(?:[01]\d|2[0-3]):[0-5]\d",row["time"]):with_time+=1
    return {"status":"ok" if valid else "no_valid_rows","sourceRows":len(doc["matches"]),"uniqueValidRows":valid,"withFullTimeScore":final,"withSourceClockTime":with_time,"rejectedRows":rejected,"duplicateRows":duplicate,"kickoffTimezoneVerified":False}

def count(v):
    return v if type(v) is int and 0<=v<=10**9 else None

def sportmonks_summary(doc):
    if not isinstance(doc,dict) or not isinstance(doc.get("data"),list) or len(doc["data"])>50:
        return {"status":"invalid_schema"}
    ids=set();rejected=0
    for row in doc["data"]:
        if not isinstance(row,dict) or type(row.get("id")) is not int or row["id"]<=0 or not label(row.get("name")):
            rejected+=1;continue
        ids.add(row["id"])
    pagination=doc.get("pagination")
    more=pagination.get("has_more") if isinstance(pagination,dict) else None
    complete=more is False and not rejected and len(ids)==len(doc["data"])
    rate=doc.get("rate_limit")
    rate=rate if isinstance(rate,dict) else {}
    # Two documented free leagues does not prove the token's plan or rights.
    return {"status":"connected" if ids else "no_valid_leagues","returnedLeagueRows":len(doc["data"]),"uniqueValidLeagues":len(ids),"rejectedRows":rejected,"hasMore":more if type(more) is bool else None,"pageCompletenessVerified":complete,"remainingRequests":count(rate.get("remaining")),"resetsInSeconds":count(rate.get("resets_in_seconds")),"freePlanVerified":False,"publicationAuthorized":False}

def probe():
    report={"checkedAt":dt.datetime.now(dt.timezone.utc).isoformat(),"purpose":"capability_only_no_import","providers":{}}
    out={}
    for file in OPEN_FILES:
        status,doc=fetch(OPEN_BASE+file+".json")
        out[file]=openfootball_summary(doc) if status=="ok" else {"status":status}
    report["providers"]["OpenFootball"]={"requests":len(OPEN_FILES),"season":"2026-27","files":out,"sourceRows":sum(r.get("sourceRows",0) for r in out.values()),"uniqueValidRows":sum(r.get("uniqueValidRows",0) for r in out.values()),"withFullTimeScore":sum(r.get("withFullTimeScore",0) for r in out.values()),"allFilesValid":all(r["status"]=="ok" for r in out.values()),"oddsAvailable":False}
    token=os.environ.get("SPORTMONKS_FREE_KEY","").strip()
    result={"status":"missing_secret","requests":0}
    if token:
        status,doc=fetch(SPORTMONKS,token)
        result={**(sportmonks_summary(doc) if status=="ok" else {"status":status}),"requests":1}
    report["providers"]["Sportmonks"]=result
    report["providers"]["SportStatsAPI"]={"status":"deferred_existing_private_repository_gate","requests":0}
    report["providers"]["OddsPapi"]={"status":"deferred_football_endpoint_verification","requests":0}
    return report

def self_test():
    fixture={"date":"2026-08-21","team1":"Arsenal FC","team2":"Coventry City FC","time":"20:00","score":{"ft":[3,0]}}
    doc={"name":"Test league","matches":[fixture,fixture,{**fixture,"date":"2026-08-22","score":{}},{**fixture,"date":"bad"},{**fixture,"date":"2026-08-23","score":{"ft":[True,0]},"time":"25:00"}]}
    assert openfootball_summary(doc)=={"status":"ok","sourceRows":5,"uniqueValidRows":3,"withFullTimeScore":1,"withSourceClockTime":2,"rejectedRows":1,"duplicateRows":1,"kickoffTimezoneVerified":False}
    assert openfootball_summary({"matches":[]})["status"]=="invalid_schema"
    valid={"data":[{"id":1,"name":"League A"},{"id":2,"name":"League B"}],"pagination":{"has_more":False},"rate_limit":{"remaining":179,"resets_in_seconds":3600}}
    summary=sportmonks_summary(valid)
    assert summary["status"]=="connected" and summary["uniqueValidLeagues"]==2 and summary["remainingRequests"]==179 and summary["pageCompletenessVerified"] is True
    assert summary["freePlanVerified"] is False and summary["publicationAuthorized"] is False
    assert sportmonks_summary({**valid,"pagination":{"has_more":True}})["pageCompletenessVerified"] is False
    assert sportmonks_summary({**valid,"data":[{"id":True,"name":"League"}]})["status"]=="no_valid_leagues"
    assert sportmonks_summary({"message":"secret"})["status"]=="invalid_schema"
    assert "secret" not in str(sportmonks_summary({"message":"secret"}))
    print("PASS offline football source capability; no network calls")

if __name__=="__main__":
    if sys.argv[1:]==["--self-test"]:self_test()
    elif sys.argv[1:]==["--probe"]:print(json.dumps(probe(),indent=2))
    else:raise SystemExit("Specify --self-test or --probe")
