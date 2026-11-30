"""Validate and fetch an authorized normalized volleyball JSON feed."""
import json
import os
import time
from urllib.request import Request, build_opener, HTTPRedirectHandler
from urllib.error import HTTPError, URLError
from urllib.parse import urlsplit
from volleyball_freshness import parse_stamp

def validate(data):
    if not isinstance(data,dict) or not isinstance(data.get("fixtures"),list) or not data["fixtures"]:
        raise ValueError("Missing or empty fixture list")
    odds=data.get("odds",[])
    if not isinstance(odds,list):
        raise ValueError("Invalid odds list")
    aliases=data.get("match_aliases",[])
    if not isinstance(aliases,list) or any(not isinstance(a,dict) for a in aliases):
        raise ValueError("Invalid match aliases")
    for field in ('players','point_history'):
        if not isinstance(data.get(field,[]),list) or any(not isinstance(x,dict) for x in data.get(field,[])):
            raise ValueError('Invalid '+field)
    ids=set()
    for m in data["fixtures"]:
        if not isinstance(m,dict): raise ValueError("Invalid fixture row")
        for field in ("id","source","home_id","away_id","start_at","status"):
            if not isinstance(m.get(field),str) or not m[field].strip():
                raise ValueError("Missing fixture field: "+field)
        if m["home_id"]==m["away_id"]: raise ValueError("Identical teams")
        if m.get("discipline","indoor") not in ("indoor","beach"): raise ValueError("Unknown discipline")
        if m["id"] in ids: raise ValueError("Duplicate global fixture ID")
        ids.add(m["id"])
        parse_stamp(m["start_at"])
        if m.get("updated_at"): parse_stamp(m["updated_at"])
        for s in m.get("sets") or []:
            if not isinstance(s,list) or len(s)!=2 or any(type(p) is not int or p<0 for p in s):
                raise ValueError("Invalid set score")
    if any(not isinstance(o,dict) for o in odds): raise ValueError("Invalid odds row")
    return data

class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None

def secure_open(request, timeout):
    return build_opener(NoRedirect()).open(request, timeout=timeout)

def fetch(url, token=None, attempts=3, opener=secure_open, sleep=time.sleep):
    parts=urlsplit(url)
    if parts.scheme!="https" or not parts.hostname or parts.username or parts.password:
        raise ValueError("Use an HTTPS feed without embedded credentials")
    headers={"Accept":"application/json"}
    if token: headers["Authorization"]="Bearer "+token
    for attempt in range(attempts):
        try:
            with opener(Request(url,headers=headers),timeout=30) as response:
                raw=response.read(20_000_001)
            if len(raw)>20_000_000: raise ValueError("Feed exceeds size limit")
            return validate(json.loads(raw))
        except HTTPError as e:
            if e.code not in (500,502,503,504) or attempt+1==attempts: raise RuntimeError("Feed HTTP "+str(e.code)) from None
        except (URLError,TimeoutError):
            if attempt+1==attempts: raise RuntimeError("Feed unavailable") from None
        sleep(2**attempt)
    raise RuntimeError("No fetch attempts")

def main():
    from datetime import datetime, timezone
    from pathlib import Path
    from volleyball_report import build_report,publish
    from volleyball_history import merge_history,previous_fixtures
    data=fetch(os.environ["VOLLEYBALL_FEED_URL"],os.environ.get("VOLLEYBALL_FEED_TOKEN"))
    path="dist/volleyball/volleyball-report.json"
    fixtures=merge_history(previous_fixtures(path),data["fixtures"])
    previous=json.loads(Path(path).read_text(encoding="utf-8")) if Path(path).exists() else {}
    previous_odds=previous.get("odds_history",[])
    publish(build_report(fixtures,data.get("odds",[]),datetime.now(timezone.utc),previous_odds=previous_odds,aliases=data.get("match_aliases",[]),players=data.get("players",[]),points=data.get("point_history",[]),previous_players=previous.get("players",[]),previous_points=previous.get("point_history",[]),previous_coverage=previous.get("coverage_history",[])),path)

if __name__=="__main__": main()
