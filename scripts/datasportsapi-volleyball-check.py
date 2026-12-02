"""One-request private DataSportsAPI volleyball summary diagnostic; no production writes."""
import datetime as dt
import gzip
import json
import os
import runpy
import sys
from collections import Counter
from pathlib import Path
from urllib.request import Request, build_opener, HTTPRedirectHandler
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from zoneinfo import ZoneInfo

BASE="https://api.datasportsapi.com/v2/fixtures/summary"
TZ=ZoneInfo("Asia/Bangkok")
ROOT=Path(__file__).resolve().parents[1]
AUDIT=runpy.run_path(str(ROOT/"scripts/sportstatsapi-volleyball-audit.py"))

class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self,*args,**kwargs):
        return None

def positive_id(v):
    return type(v) is int and 0<v<10**18

def normalize(raw,day):
    if not isinstance(raw,dict) or raw.get("sport")!="volleyball" or raw.get("stale") is True or not positive_id(raw.get("id")):return None
    home,away,league=(raw.get(k) for k in ("home","away","league"))
    if not all(isinstance(x,dict) and positive_id(x.get("id")) and isinstance(x.get("name"),str) and 0<len(x["name"].strip())<=200 for x in (home,away,league)):return None
    if home["id"]==away["id"]:return None
    t=AUDIT["instant"](raw.get("startTime"))
    if not t or t.astimezone(TZ).date().isoformat()!=day:return None
    status=raw.get("status")
    if status not in ("notstarted","inprogress","finished","postponed","canceled"):return None
    if not AUDIT["identity"](home["name"],away["name"],league["name"],raw["startTime"]):return None
    # Adapt identity only to the existing audit contract. A summary score
    # cannot prove a final winner or set result and never enters production.
    return dict(sport="volleyball",match_id=raw["id"],league_id=league["id"],league_name=league["name"],start_at=raw["startTime"],home_team=dict(id=home["id"],name=home["name"]),away_team=dict(id=away["id"],name=away["name"]),summaryStatus=status)

def report(payload,day,local):
    if not isinstance(payload,dict) or not isinstance(payload.get("data"),list) or not isinstance(payload.get("meta"),dict):raise ValueError("invalid_envelope")
    rows,meta=payload["data"],payload["meta"]
    if len(rows)>2000 or meta.get("sport")!="volleyball" or meta.get("date")!=day or meta.get("tz")!="Asia/Bangkok" or type(meta.get("count")) is not int or meta["count"]!=len(rows):raise ValueError("invalid_scope_or_count")
    clean=[normalize(r,day) for r in rows]
    rejected=sum(x is None for x in clean)
    valid=[x for x in clean if x is not None]
    ids=Counter(r["match_id"] for r in valid)
    unique=[r for r in valid if ids[r["match_id"]]==1]
    duplicate_rows=len(valid)-len(unique)
    full=meta.get("complete") is True and meta.get("hasNextPage") is False and "nextCursor" in meta and meta["nextCursor"] is None and not rejected and not duplicate_rows
    # Thai day spans two UTC dates. Audit each independently, never compare
    # UTC midnight as if it were Bangkok midnight.
    utc_days={dt.datetime.fromisoformat(day).replace(tzinfo=TZ).astimezone(dt.timezone.utc).date().isoformat(),day}
    comparison=Counter();obstacles=Counter()
    for date in sorted(utc_days):
        source=[r for r in unique if AUDIT["instant"](r["start_at"]).date().isoformat()==date]
        same_day=[r for r in local if isinstance(r,dict) and (t:=AUDIT["instant"](r.get("start"))) and t.astimezone(TZ).date().isoformat()==day and t.date().isoformat()==date]
        comparison.update(AUDIT["compare"](source,same_day,date))
        obstacles.update(AUDIT["matching_obstacles"](source,same_day,date))
    return dict(provider="DataSportsAPI",dateBangkok=day,requests=1,received=len(rows),validUniqueIdentities=len(unique),rejected=rejected,duplicateRows=duplicate_rows,completePage=full,morePages=bool(meta.get("nextCursor") or meta.get("hasNextPage")),statusCounts=dict(Counter(r["summaryStatus"] for r in unique)),localComparison=dict(comparison),matchingObstacles=dict(obstacles),publicationEnabled=False)

def load_local(day):
    p=ROOT/"dist/sports-daily/volleyball"/(day+".json.gz")
    if not p.exists():return None
    d=json.loads(gzip.decompress(p.read_bytes()))
    if d.get("sport")!="volleyball" or d.get("date")!=day or not isinstance(d.get("matches"),list):return None
    return d["matches"]

def probe(token,day,local,opener=None):
    if not isinstance(token,str) or not token.strip():return {"status":"missing_secret","requests":0}
    try:
        req=Request(BASE+"?"+urlencode({"sport":"volleyball","date":day,"tz":"Asia/Bangkok"}),headers={"Authorization":"Bearer "+token.strip(),"Accept":"application/json"})
        with (opener or build_opener(NoRedirect())).open(req,timeout=20) as res:
            raw=res.read(8000001)
            if len(raw)>8000000:return {"status":"response_too_large","requests":1}
            output=report(json.loads(raw),day,local or [])
            if local is None:output["localComparisonUnavailable"]=True
            return {"status":"connected",**output}
    except HTTPError as exc:
        return {"status":"http_error_no_retry","httpStatus":exc.code,"requests":1}
    except (URLError,OSError,TimeoutError,ValueError,TypeError,AttributeError):
        return {"status":"connection_or_validation_failed","requests":1}

def self_test():
    day="2026-12-02"
    m=dict(id=1,sport="volleyball",home=dict(id=2,name="Alpha"),away=dict(id=3,name="Beta"),league=dict(id=4,name="Example"),startTime="2026-12-01T18:00:00Z",status="finished",homeScore=3,awayScore=1)
    r=dict(id="local",a="Beta",b="Alpha",competition="Example",start="2026-12-02T01:00:00+07:00",status="completed",score=["1","3"],winner=2)
    def page(items,**kw):
        return dict(data=items,meta=dict(dict(date=day,sport="volleyball",tz="Asia/Bangkok",count=len(items),complete=True,hasNextPage=False,nextCursor=None),**kw))
    p=page([m])
    result=report(p,day,[r])
    assert result["validUniqueIdentities"]==1 and result["localComparison"]["uniqueExactMatches"]==1
    assert result["localComparison"]["potentialFinalSetRecovery"]==0 and result["completePage"]
    assert not result["publicationEnabled"] and "Alpha" not in json.dumps(result)
    assert not report(page([m],hasNextPage=True,nextCursor="opaque"),day,[r])["completePage"]
    assert report(page([m,m]),day,[r])["duplicateRows"]==2
    assert report(page([dict(m,sport="football"),dict(m,id=True)]),day,[r])["rejected"]==2
    assert report(page([dict(m,startTime="2026-12-02T18:00:00Z")]),day,[r])["rejected"]==1
    assert report(page([m]),day,[dict(r,competition="Other")])["matchingObstacles"]["bothTeamsAndTimeLeagueDiffers"]==1
    for bad in (page([m],sport="badminton"),page([m],count=2)):
        try:report(bad,day,[r])
        except ValueError:pass
        else:raise AssertionError("bad scope accepted")
    class Response:
        def __enter__(self):return self
        def __exit__(self,*args):pass
        def read(self,n):return json.dumps(p).encode()
    class Opener:
        calls=0
        def open(self,req,timeout):
            self.calls+=1
            assert req.full_url.startswith(BASE+"?") and "sport=volleyball" in req.full_url
            return Response()
    o=Opener()
    assert probe("test",day,[r],o)["status"]=="connected" and o.calls==1
    assert probe("",day,[r],o)["requests"]==0 and o.calls==1
    print("PASS: DataSportsAPI volleyball summary, UTC/local mapping, duplicates, scope, one request")

def main():
    if sys.argv[1:]==["--self-test"]:
        self_test();return 0
    if (os.environ.get("GITHUB_ACTIONS"),os.environ.get("GITHUB_REPOSITORY"),os.environ.get("GITHUB_REF"),os.environ.get("GITHUB_EVENT_NAME"),os.environ.get("DATASPORTSAPI_REPOSITORY_PRIVATE"))!=("true","pirat038038-BOAT/rallybook","refs/heads/main","workflow_dispatch","true"):
        print("Trusted private main manual workflow only");return 1
    day=dt.datetime.now(TZ).date().isoformat()
    try:local=load_local(day)
    except (OSError,ValueError,TypeError):local=None
    result=probe(os.environ.get("DATASPORTSAPI_KEY"),day,local)
    body=json.dumps(result,indent=2,ensure_ascii=True)
    print(body)
    if path:=os.environ.get("GITHUB_STEP_SUMMARY"):
        with open(path,"a",encoding="utf-8") as f:f.write("### DataSportsAPI volleyball summary (one request; diagnostic only)\n\n```json\n"+body+"\n```\n")
    return 0 if result["status"]=="connected" else 1

if __name__=="__main__":sys.exit(main())
