"""Nidromo private-use volleyball capability probe. Aggregate results only."""
import argparse
import datetime as dt
import json
import os
import re
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid
from collections import Counter
from zoneinfo import ZoneInfo

BASE="https://api.nidromo.io"
MAX_BYTES=1024*1024
LIMIT=25
MAX_STANDINGS_SEASONS=3
MIN_REQUEST_INTERVAL=31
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
    if path not in ("/v1/matches","/v1/standings") and not any(path.startswith(prefix) and ident(path.removeprefix(prefix)) for prefix in ("/v1/matches/","/v1/competitions/")):raise ValueError("Unexpected endpoint")
    req=urllib.request.Request(BASE+path+"?"+urllib.parse.urlencode(params),headers={"Authorization":"Bearer "+key,"Accept":"application/json","User-Agent":"Rallybook-Nidromo/1"})
    try:
        with urllib.request.build_opener(NoRedirect()).open(req,timeout=20) as res:
            if res.headers.get_content_type()!="application/json":raise ValueError("Expected JSON")
            raw=res.read(MAX_BYTES+1)
            if len(raw)>MAX_BYTES:raise ValueError("Oversized response")
            return "ok",json.loads(raw)
    except urllib.error.HTTPError as e:return "http_"+str(e.code),None
    except (OSError,ValueError,UnicodeError):return "network_or_invalid_response",None
def paced_fetch(fetch=request, *, monotonic=time.monotonic, sleep=time.sleep):
    """Space requests inside one probe to respect Free's two/minute limit."""
    last=None
    def send(path,params,key):
        nonlocal last
        if last is not None:
            delay=MIN_REQUEST_INTERVAL-(monotonic()-last)
            if delay>0:sleep(delay)
        last=monotonic()
        return fetch(path,params,key)
    return send

def rows(doc,limit):
    if not isinstance(doc,dict) or not isinstance(doc.get("data"),list) or len(doc["data"])>limit or not all(isinstance(r,dict) for r in doc["data"]):raise ValueError("Unexpected response schema")
    return doc["data"]
def matches(doc,day,*,detail_candidates=None,season_fixtures=None,page_count=1):
    if type(page_count) is not int or not 1<=page_count<=3:raise ValueError("Invalid sample page count")
    data=rows(doc,LIMIT*page_count)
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
        if detail_candidates is not None and r["status"]=="finished" and all(ident(r.get(k)) for k in ("season_id","competition_id")) and regulation_total(r):
            detail_candidates.append(r)
    meta=doc.get("meta",{})
    result={"status":"ok","rows":len(data),"verifiedSampleIdentities":len(good),"fieldPresence":{k:sum(r.get(k) is not None and r.get(k)!="" for r in good) for k in FIELDS},"hasMore":bool(meta.get("next")) if isinstance(meta,dict) else None}
    # Never print provider identifiers, names, or raw response.
    scoped={}
    for r in good:
        if ident(r.get("season_id")) and ident(r.get("competition_id")):
            scoped.setdefault(r["season_id"],[]).append(r)
    # Select seasons by sample fixture frequency, not UUID ordering alone.
    # A season observed with conflicting competition IDs is not eligible.
    seasons=sorted((k for k,v in scoped.items() if len({r["competition_id"] for r in v})==1),key=lambda k:(-len(scoped[k]),k))
    result["eligibleSeasons"]=len(seasons)
    if season_fixtures is not None:
        season_fixtures.update({k:scoped[k] for k in seasons})
    return result,seasons
def competition_summary(doc,competition_id,fixtures):
    """Validate official competition metadata against exact native season IDs."""
    if not isinstance(doc,dict) or not isinstance(doc.get("data"),dict):
        return {"status":"unexpected_competition_schema"}
    c=doc["data"]
    if c.get("id")!=competition_id or c.get("sport")!="volleyball" or c.get("official") is not True or not isinstance(c.get("name"),str) or not c["name"].strip():
        return {"status":"competition_identity_conflict"}
    seasons=c.get("seasons")
    if not isinstance(seasons,list) or len(seasons)>1000 or not all(isinstance(x,dict) for x in seasons):
        return {"status":"unexpected_season_schema"}
    counts=Counter(x["id"] for x in seasons if ident(x.get("id")))
    verified={x["id"]:x for x in seasons if ident(x.get("id")) and counts[x["id"]]==1 and x.get("official") is True and isinstance(x.get("name"),str) and x["name"].strip()}
    metrics=Counter();matched=0
    for r in fixtures:
        season=verified.get(r.get("season_id"))
        if r.get("competition_id")!=competition_id or r.get("competition")!=c["name"] or season is None or r.get("season")!=season["name"]:continue
        matched+=1
        if c.get("gender") in ("m","f","mixed"):metrics["gender"]+=1
        if isinstance(c.get("country"),str) and re.fullmatch(r"[a-z]{2}",c["country"]):metrics["countryCode"]+=1
        if c.get("kind") in ("league","cup","tournament","friendly","super_cup"):metrics["kind"]+=1
        if c.get("level") in ("international","national","regional","state","district","county"):metrics["level"]+=1
        if isinstance(c.get("age_group"),str) and c["age_group"].strip():metrics["ageGroup"]+=1
        if type(season.get("has_standings")) is bool:metrics["standingsAvailabilityKnown"]+=1
        if season.get("has_standings") is True:metrics["standingsAvailable"]+=1
    return {"status":"ok","sampleFixtures":len(fixtures),"matchedFixtures":matched,"fieldPresence":dict(metrics),"basis":"same_provider_official_competition_and_season_only"}

def regulation_total(r):
    a,b=r.get("home_score"),r.get("away_score")
    return type(a) is int and type(b) is int and max(a,b)==3 and 0<=min(a,b)<3

def detail_summary(doc,expected):
    """Conservative best-of-five regulation validation, excluding golden sets."""
    if not isinstance(doc,dict) or not isinstance(doc.get("data"),dict):
        return {"status":"unexpected_detail_schema"}
    r=doc["data"]
    keys=("id","sport","status","official","time_tbd","season_id","competition_id","home_team_id","away_team_id","home_score","away_score")
    if any(type(r.get(k)) is not type(expected.get(k)) or r.get(k)!=expected.get(k) for k in keys) or r.get("carried_over_from") is not None or stamp(r.get("scheduled_at"))!=stamp(expected.get("scheduled_at")) or not regulation_total(r):
        return {"status":"detail_identity_or_result_conflict"}
    periods=r.get("periods")
    if not isinstance(periods,list) or len(periods)>6 or any(not isinstance(p,dict) for p in periods):
        return {"status":"unexpected_period_schema"}
    regular=[p for p in periods if p.get("kind")=="set"]
    golden=[p for p in periods if p.get("kind")=="golden_set"]
    valid=len(regular)+len(golden)==len(periods) and len(golden)<=1 and all(type(p.get("ordinal")) is int and p["ordinal"]==6 for p in golden)
    wins=[0,0]
    valid=valid and len(regular)==r["home_score"]+r["away_score"]
    for i,p in enumerate(regular,1):
        a,b=p.get("home_points"),p.get("away_points")
        if type(p.get("ordinal")) is not int or p["ordinal"]!=i or type(a) is not int or type(b) is not int or not 0<=min(a,b)<=max(a,b)<=999 or max(wins)>=3 or abs(a-b)<2 or max(a,b)!=max(15 if i==5 else 25,min(a,b)+2):
            valid=False;break
        wins[0 if a>b else 1]+=1
    return {"status":"ok","regularPeriods":len(regular),"goldenSetPresent":bool(golden),"completeRegulationSets":valid and wins==[r["home_score"],r["away_score"]]}

def standings(doc,fixtures=()):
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
        if not any(v is not None for v in values):continue
        good.append(r)
    # A team in multiple groups cannot be matched to a fixture without a
    # reviewed stage/group binding. Do not silently choose the first group.
    by_team={}
    raw_counts=Counter(r["team_id"] for r in data if ident(r.get("team_id")))
    for r in good:by_team.setdefault(r["team_id"],[]).append(r)
    metrics=("rank","points","played","won","lost")
    coverage=Counter();side_states=Counter();complete=0;both=0
    for fixture in fixtures:
        matched=0
        for side in ("home","away"):
            team=fixture.get(side+"_team_id")
            entries=by_team.get(team,[])
            if raw_counts[team]>1:
                side_states["ambiguous"]+=1;continue
            if len(entries)!=1:
                side_states["unavailable"]+=1;continue
            side_states["matched"]+=1;matched+=1
            entry=entries[0]
            for k in metrics:
                if entry.get(k) is not None:coverage[k+("A" if side=="home" else "B")]+=1
            if all(entry.get(k) is not None for k in metrics):complete+=1
        both+=matched==2
    return {"status":"ok","rows":len(data),"validatedRows":len(good),"fieldPresence":{k:sum(r.get(k) is not None for r in good) for k in metrics},"scope":"one_sample_season_not_verified_cross_provider",
        "sampleFixtureJoin":{"fixtures":len(fixtures),"eligibleSides":2*len(fixtures),"matchedSides":side_states["matched"],"ambiguousSides":side_states["ambiguous"],"unavailableSides":side_states["unavailable"],"completeMetricSides":complete,"bothSidesMatchedFixtures":both,"fieldPresence":dict(coverage),"basis":"same_provider_season_team_only_not_prematch_or_cross_provider"}}
def probe(day,key,fetch=request,*,mode="standings"):
    if mode not in ("standings","detail","competition"):raise ValueError("Unsupported probe mode")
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
    candidates=[];season_fixtures={}
    try:report["matches"],seasons=matches(doc,day,detail_candidates=candidates,season_fixtures=season_fixtures)
    except ValueError:return {**report,"status":"unexpected_match_schema"}
    report["status"]="ok"
    if mode=="detail":
        if not candidates:return {**report,"detail":{"status":"no_eligible_finished_sample"}}
        candidate=candidates[0]
        status,doc=fetch("/v1/matches/"+candidate["id"],{},key)
        report["requests"]+=1
        report["detail"]=detail_summary(doc,candidate) if status=="ok" else {"status":status}
        return report
    if mode=="competition":
        groups={}
        for fixtures in season_fixtures.values():
            for r in fixtures:groups.setdefault(r["competition_id"],[]).append(r)
        summaries=[]
        for cid in sorted(groups,key=lambda k:(-len(groups[k]),k))[:MAX_STANDINGS_SEASONS]:
            status,doc=fetch("/v1/competitions/"+cid,{},key)
            report["requests"]+=1
            result=competition_summary(doc,cid,groups[cid]) if status=="ok" else {"status":status}
            summaries.append(result)
            if result["status"]!="ok":break
        report["competition"]={"status":"no_eligible_competition" if not summaries else "ok" if all(x["status"]=="ok" for x in summaries) else "partial_or_failed",
            "sampledCompetitions":len(summaries),"matchedFixtures":sum(x.get("matchedFixtures",0) for x in summaries),
            "fieldPresence":{k:sum(x.get("fieldPresence",{}).get(k,0) for x in summaries) for k in ("gender","countryCode","kind","level","ageGroup","standingsAvailabilityKnown","standingsAvailable")},"samples":summaries}
        return report
    if not seasons:return {**report,"standings":{"status":"no_verified_sample_season"}}
    summaries=[]
    for season in seasons[:MAX_STANDINGS_SEASONS]:
        status,doc=fetch("/v1/standings",{"season":season},key)
        report["requests"]+=1
        try:summary=standings(doc,season_fixtures[season]) if status=="ok" else {"status":status}
        except ValueError:summary={"status":"unexpected_standings_schema"}
        summaries.append(summary)
        # Any access, quota, transport or schema error stops further requests.
        if summary["status"]!="ok":break
    joins=[x["sampleFixtureJoin"] for x in summaries if "sampleFixtureJoin" in x]
    join_keys=("fixtures","eligibleSides","matchedSides","ambiguousSides","unavailableSides","completeMetricSides","bothSidesMatchedFixtures")
    combined={k:sum(x[k] for x in joins) for k in join_keys}
    combined["fieldPresence"]={k+side:sum(x["fieldPresence"].get(k+side,0) for x in joins) for k in ("rank","points","played","won","lost") for side in "AB"}
    combined["basis"]="same_provider_season_team_only_not_prematch_or_cross_provider"
    report["standings"]={"sampleFixtureJoin":combined,"status":"ok" if all(x["status"]=="ok" for x in summaries) else "partial_or_failed",
        "sampledSeasons":len(summaries),"nonemptySeasons":sum(x.get("validatedRows",0)>0 for x in summaries),
        "validatedRows":sum(x.get("validatedRows",0) for x in summaries),
        "fieldPresence":{k:sum(x.get("fieldPresence",{}).get(k,0) for x in summaries) for k in ("rank","points","played","won","lost")},
        "samples":summaries,"scope":"bounded_sample_seasons_not_global_coverage"}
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
    sample=[dict(r,id=uid(10+i),season_id=uid(20+i),competition_id=uid(30+i)) for i in range(5)]
    calls.clear()
    def multi(path,params,key):
        calls.append(path)
        if path=="/v1/matches":return "ok",{"data":sample}
        if len(calls)==2:return "ok",{"data":[]}
        return "ok",{"data":[{"team_id":uid(2),"rank":1,"points":0}]}
    result=probe(day,"synthetic",multi)
    assert result["requests"]==4 and result["standings"]["sampledSeasons"]==3 and result["standings"]["nonemptySeasons"]==2
    assert result["standings"]["fieldPresence"]["points"]==2
    calls.clear()
    def blocked(path,params,key):
        calls.append(path)
        return ("ok",{"data":sample}) if path=="/v1/matches" else ("http_429",None)
    assert probe(day,"synthetic",blocked)["requests"]==2 and len(calls)==2
    clock=[0];starts=[];sleeps=[]
    def fake_sleep(delay):
        sleeps.append(delay);clock[0]+=delay
    def timed_fetch(*args):
        starts.append(clock[0]);clock[0]+=2
        return "ok",{}
    send=paced_fetch(timed_fetch,monotonic=lambda:clock[0],sleep=fake_sleep)
    for _ in range(4):send("/v1/matches",{},"synthetic")
    assert starts==[0,31,62,93] and sleeps==[29,29,29]
    finished=dict(r,status="finished",home_score=3,away_score=0)
    detail=dict(finished,periods=[{"kind":"set","ordinal":i,"home_points":25,"away_points":20} for i in range(1,4)])
    assert detail_summary({"data":detail},finished)["completeRegulationSets"]
    assert detail_summary({"data":dict(detail,periods=detail["periods"]+[{"kind":"golden_set","ordinal":6,"home_points":15,"away_points":12}])},finished)["completeRegulationSets"]
    assert not detail_summary({"data":dict(detail,periods=detail["periods"][:2])},finished)["completeRegulationSets"]
    assert detail_summary({"data":dict(detail,away_team_id=uid(9))},finished)["status"]=="detail_identity_or_result_conflict"
    assert not detail_summary({"data":dict(detail,periods=[dict(detail["periods"][0],home_points=True)]+detail["periods"][1:])},finished)["completeRegulationSets"]
    def detail_fetch(path,params,key):
        return ("ok",{"data":[finished]}) if path=="/v1/matches" else ("ok",{"data":detail})
    result=probe(day,"synthetic",detail_fetch,mode="detail")
    assert result["requests"]==2 and result["detail"]["completeRegulationSets"]
    assert uid(1) not in json.dumps(result)
    table=[{"team_id":uid(2),"group":"A","rank":1,"points":6,"played":2,"won":2,"lost":0},{"team_id":uid(3),"group":"A","rank":2,"points":0,"played":2,"won":0,"lost":2}]
    joined=standings({"data":table},[r])["sampleFixtureJoin"]
    assert joined["matchedSides"]==2 and joined["completeMetricSides"]==2 and joined["bothSidesMatchedFixtures"]==1 and joined["fieldPresence"]["pointsB"]==1
    ambiguous=standings({"data":table+[dict(table[0],group="B")]},[r])["sampleFixtureJoin"]
    assert ambiguous["ambiguousSides"]==1 and ambiguous["matchedSides"]==1 and ambiguous["bothSidesMatchedFixtures"]==0
    invalid_duplicate=standings({"data":table+[dict(table[0],rank=0)]},[r])["sampleFixtureJoin"]
    assert invalid_duplicate["ambiguousSides"]==1
    missing=standings({"data":[]},[r])["sampleFixtureJoin"]
    assert missing["unavailableSides"]==2 and missing["matchedSides"]==0
    assert standings({"data":[{"team_id":uid(2)}]})["validatedRows"]==0
    fixture=dict(r,competition="Private League",season="2026/27")
    c={"id":uid(5),"sport":"volleyball","official":True,"name":"Private League","gender":"f","country":"de","kind":"league","level":"national","age_group":"senior","seasons":[{"id":uid(4),"name":"2026/27","official":True,"has_standings":True}]}
    summary=competition_summary({"data":c},uid(5),[fixture])
    assert summary["matchedFixtures"]==1 and summary["fieldPresence"]["gender"]==1 and summary["fieldPresence"]["standingsAvailable"]==1
    assert competition_summary({"data":dict(c,seasons=c["seasons"]*2)},uid(5),[fixture])["matchedFixtures"]==0
    assert competition_summary({"data":c},uid(5),[dict(fixture,season="2025/26")])["matchedFixtures"]==0
    assert competition_summary({"data":dict(c,official=False)},uid(5),[fixture])["status"]=="competition_identity_conflict"
    def competition_fetch(path,params,key):
        if path=="/v1/matches":
            assert params["limit"]==25
            return "ok",{"data":[fixture]}
        assert path=="/v1/competitions/"+uid(5)
        return "ok",{"data":c}
    result=probe(day,"synthetic",competition_fetch,mode="competition")
    assert result["requests"]==2 and result["competition"]["matchedFixtures"]==1
    assert "Private League" not in json.dumps(result) and uid(5) not in json.dumps(result)
    print("PASS Nidromo bounded private match, standings, detail and competition scope probe")
if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("--self-test",action="store_true")
    p.add_argument("--date",default=dt.datetime.now(TZ).date().isoformat())
    p.add_argument("--mode",choices=("standings","detail","competition"),default="standings")
    a=p.parse_args()
    if a.self_test:self_test()
    else:print(json.dumps(probe(a.date,os.environ.get("NIDROMO_API_KEY",""),paced_fetch(),mode=a.mode),ensure_ascii=False))
