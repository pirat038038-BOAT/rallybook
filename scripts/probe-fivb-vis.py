"""FIVB VIS documented guest read-only connection and bounded daily match probe."""
import argparse
import datetime as dt
import json
import os
import re
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from collections import Counter
from zoneinfo import ZoneInfo

URL="https://www.fivb.org/Vis2009/XmlRequest.asmx"
FIELDS=("No","NoTournament","NoPool","NoPoolRound","DateTimeUtc","NoTeamA","NoTeamB","TeamAName","TeamBName","Status","StatusText","MatchPointsA","MatchPointsB","NbSets","Format")+tuple(f"PointsTeam{s}Set{i}" for s in "AB" for i in range(1,8))
MAX_BYTES=2*1024*1024

class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self,*args,**kwargs):return None

def request_xml(day):
    d=dt.date.fromisoformat(day)
    if d.isoformat()!=day:raise ValueError("Require ISO date")
    # Bangkok midnight may occur on the preceding local calendar day.
    # Include adjacent dates, then restrict to confirmed UTC kickoffs locally.
    root=ET.Element("Request",Type="GetVolleyMatchList",Fields=" ".join(FIELDS))
    ET.SubElement(root,"Filter",FirstDate=(d-dt.timedelta(days=1)).isoformat(),LastDate=(d+dt.timedelta(days=1)).isoformat())
    ET.SubElement(root,"Relation",Name="TeamA",Fields="No Code Name")
    ET.SubElement(root,"Relation",Name="TeamB",Fields="No Code Name")
    ET.SubElement(root,"Relation",Name="Tournament",Fields="No Code Name")
    return ET.tostring(root,encoding="unicode")

def summarize(raw,day):
    if len(raw)>MAX_BYTES or re.search(br"<!\s*(DOCTYPE|ENTITY)",raw,re.I):raise ValueError("Unexpected XML")
    root=ET.fromstring(raw)
    if root.tag!="VolleyballMatches":raise ValueError("Unexpected VIS response")
    items=list(root)
    if any(r.tag!="VolleyballMatch" for r in items) or not re.fullmatch(r"[0-9]+",root.get("NbItems","")) or int(root.get("NbItems"))!=len(items):raise ValueError("Invalid list shape or count")
    ids=Counter(r.get("No") for r in items)
    accepted=[]; rejected=Counter()
    for r in items:
        if not re.fullmatch(r"[1-9][0-9]*",r.get("No","")) or ids[r.get("No")]!=1:
            rejected["invalid_or_duplicate_match_id"]+=1;continue
        try:
            start=dt.datetime.fromisoformat(r.get("DateTimeUtc","").replace("Z","+00:00"))
            if start.utcoffset() is None:raise ValueError()
        except ValueError:
            rejected["unconfirmed_time"]+=1;continue
        if start.astimezone(ZoneInfo("Asia/Bangkok")).date().isoformat()!=day:continue
        accepted.append(r)
    return {"status":"ok","source":URL,"date":day,"returnedRecords":len(items),"confirmedBangkokMatches":len(accepted),"fieldPresence":{f:sum(bool(r.get(f,"").strip()) for r in accepted) for f in FIELDS},"relationPresence":{n:sum(r.find(n) is not None for r in accepted) for n in ("TeamA","TeamB","Tournament")},"rejected":dict(rejected),"scope":"capability_only_no_match_import"}

def probe(day,app_id):
    if not isinstance(app_id,str) or not app_id.strip():return {"status":"missing_application_id","requests":0,"date":day}
    if not re.fullmatch(r"[\x21-\x7e]{1,256}",app_id):return {"status":"invalid_application_id","requests":0,"date":day}
    request=urllib.request.Request(URL,data=urllib.parse.urlencode({"Request":request_xml(day)}).encode(),headers={"X-FIVB-App-ID":app_id,"Accept":"application/xml","Content-Type":"application/x-www-form-urlencoded","User-Agent":"Rallybook-VIS/1"})
    try:
        with urllib.request.build_opener(NoRedirect()).open(request,timeout=20) as response:
            result=summarize(response.read(MAX_BYTES+1),day)
    except urllib.error.HTTPError as e:
        result={"status":"http_"+str(e.code)}
    except (OSError,ValueError,ET.ParseError):
        result={"status":"network_or_invalid_response"}
    return {**result,"date":day,"requests":1,"checkedAt":dt.datetime.now(dt.timezone.utc).isoformat()}

def self_test():
    d="2026-12-08"
    root=ET.fromstring(request_xml(d))
    assert root.get("Type")=="GetVolleyMatchList" and root.find("Filter").get("FirstDate")=="2026-12-07"
    raw=b'<VolleyballMatches NbItems="3"><VolleyballMatch No="1" DateTimeUtc="2026-12-07T18:00:00Z" MatchPointsA="0"><TeamA No="2"/></VolleyballMatch><VolleyballMatch No="2" DateTimeUtc="2026-12-08T18:00:00Z"/><VolleyballMatch No="3"/></VolleyballMatches>'
    r=summarize(raw,d)
    assert r["confirmedBangkokMatches"]==1 and r["fieldPresence"]["MatchPointsA"]==1 and r["rejected"]=={"unconfirmed_time":1}
    assert probe(d,"")["requests"]==0
    for bad in (b'<Error/>',b'<VolleyballMatches NbItems="1"/>',b'<!DOCTYPE x><x/>'):
        try:summarize(bad,d)
        except ValueError:pass
        else:raise AssertionError("Invalid response accepted")
    print("PASS FIVB request format, Bangkok day, aggregate XML validation and missing-ID guard")

if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("--self-test",action="store_true")
    p.add_argument("--date",default=dt.datetime.now(ZoneInfo("Asia/Bangkok")).date().isoformat())
    a=p.parse_args()
    if a.self_test:self_test()
    else:print(json.dumps(probe(a.date,os.environ.get("FIVB_VIS_APP_ID","")),ensure_ascii=False))
