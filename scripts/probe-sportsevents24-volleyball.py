"""SportsEvents24 anonymous beta: one bounded volleyball sample, aggregate only."""
import argparse
import datetime as dt
import json
import re
import urllib.error
import urllib.parse
import urllib.request
from collections import Counter

URL="https://sportsevents24.com/api/v1/events"
LIMIT=5
MAX_BYTES=256*1024
FIELDS=("id","tournamentId","sportId","tournament","country","teamHome","teamAway","startsAt","localStartsAt","timeZone","timeZoneConfidence","location","result","updatedAt","category")

class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self,*args,**kwargs):return None

def query(country,day):
    if not isinstance(country,str) or not re.fullmatch(r"[A-Z]{2}",country):raise ValueError("ISO country code required")
    d=dt.date.fromisoformat(day)
    if d.isoformat()!=day:raise ValueError("ISO date required")
    # A Bangkok date overlaps two UTC days.
    return URL+"?"+urllib.parse.urlencode({"country":country,"sport_id":4,"from":(d-dt.timedelta(days=1)).isoformat(),"to":(d+dt.timedelta(days=1)).isoformat(),"limit":LIMIT})

def summarize(doc):
    if not isinstance(doc,dict) or not isinstance(doc.get("data"),list) or len(doc["data"])>LIMIT or not all(isinstance(r,dict) for r in doc["data"]):raise ValueError("Unexpected schema")
    rows=doc["data"];ids=Counter(r.get("id") for r in rows if type(r.get("id")) is int)
    good=[r for r in rows if type(r.get("id")) is int and r["id"]>0 and ids[r["id"]]==1 and type(r.get("sportId")) is int and r["sportId"]==4]
    usage=doc.get("usage",{})
    if not isinstance(usage,dict):usage={}
    return {"status":"ok","returnedRecords":len(rows),"acceptedIdentityRecords":len(good),"fieldPresence":{k:sum(r.get(k) is not None and r.get(k)!="" for r in good) for k in FIELDS},"hasNextPage":bool(doc.get("nextCursor")),"usage":{k:usage[k] for k in ("requestsRemaining","rowsRemaining") if type(usage.get(k)) is int and usage[k]>=0},"scope":"sample_only_no_import_or_worldwide_coverage"}

def probe(country,day):
    req=urllib.request.Request(query(country,day),headers={"Accept":"application/json","User-Agent":"Rallybook/SportsEvents24-capability"})
    try:
        with urllib.request.build_opener(NoRedirect()).open(req,timeout=20) as response:
            if response.headers.get_content_type()!="application/json":raise ValueError("Expected JSON")
            raw=response.read(MAX_BYTES+1)
            if len(raw)>MAX_BYTES:raise ValueError("Response too large")
            result=summarize(json.loads(raw))
    except urllib.error.HTTPError as e:
        result={"status":"http_"+str(e.code)}
        retry=e.headers.get("Retry-After","")
        if re.fullmatch(r"[0-9]{1,10}",retry):result["retryAfterSeconds"]=int(retry)
    except (OSError,ValueError,UnicodeError):
        result={"status":"network_or_invalid_response"}
    return {**result,"country":country,"date":day,"requests":1,"checkedAt":dt.datetime.now(dt.timezone.utc).isoformat()}

def self_test():
    assert "sport_id=4" in query("IT","2026-12-09")
    assert "from=2026-12-08" in query("IT","2026-12-09")
    r={"id":1,"sportId":4,"teamHome":"A","teamAway":"B","result":"3:0"}
    result=summarize({"data":[r],"nextCursor":"opaque","usage":{"rowsRemaining":495}})
    assert result["acceptedIdentityRecords"]==1 and result["fieldPresence"]["result"]==1 and result["hasNextPage"]
    assert "opaque" not in json.dumps(result) and result["usage"]["rowsRemaining"]==495
    assert summarize({"data":[r,r,dict(r,id=2,sportId=1)]})["acceptedIdentityRecords"]==0
    for bad in ({"data":[r]*6},{"data":[None]},{}):
        try:summarize(bad)
        except ValueError:pass
        else:raise AssertionError("Invalid page accepted")
    print("PASS anonymous volleyball scope, limited page, unique identities and aggregate-only output")

if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("--self-test",action="store_true")
    p.add_argument("--country",default="IT")
    p.add_argument("--date",default=(dt.datetime.now(dt.timezone.utc)+dt.timedelta(hours=7)).date().isoformat())
    a=p.parse_args()
    if a.self_test:self_test()
    else:print(json.dumps(probe(a.country,a.date),ensure_ascii=False))
