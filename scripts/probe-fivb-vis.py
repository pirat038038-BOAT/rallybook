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
FIELDS=("No","NoTournament","NoPool","NoPoolRound","DateTimeUtc","NoTeamA","NoTeamB","TeamAName","TeamBName","Status","StatusText","ScheduleInfo","ResultType","DeletedDT","MatchPointsA","MatchPointsB","NbSets","Format")+tuple(f"PointsTeam{s}Set{i}" for s in "AB" for i in range(1,8))
MAX_BYTES=2*1024*1024
RELATIONS={"TeamA":"No Code Name NoTournament","TeamB":"No Code Name NoTournament","Tournament":"No Code Name Gender Season ContainsRanking","Pool":"No NoTournament Name RoundName RoundCode"}

class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self,*args,**kwargs):return None

def request_xml(day):
    d=dt.date.fromisoformat(day)
    if d.isoformat()!=day:raise ValueError("Require ISO date")
    # Bangkok midnight may occur on the preceding local calendar day.
    # Include adjacent dates, then restrict to confirmed UTC kickoffs locally.
    root=ET.Element("Request",Type="GetVolleyMatchList",Fields=" ".join(FIELDS))
    ET.SubElement(root,"Filter",FirstDate=(d-dt.timedelta(days=1)).isoformat(),LastDate=(d+dt.timedelta(days=1)).isoformat())
    for name,fields in RELATIONS.items():ET.SubElement(root,"Relation",Name=name,Fields=fields)
    return ET.tostring(root,encoding="unicode")

def positive(v):
    return isinstance(v,str) and re.fullmatch(r"[1-9][0-9]{0,9}",v) is not None

def metric(v):
    return int(v) if isinstance(v,str) and re.fullmatch(r"[0-9]{1,3}",v) else None

def validated_fields(r):
    """Counts of structurally consistent fields; no inferred league points."""
    result=set()
    if r.get("DeletedDT","").strip():return result
    tid=r.get("NoTournament")
    tournament=r.findall("Tournament")
    t=tournament[0] if len(tournament)==1 else None
    if t is not None and positive(tid) and t.get("No")==tid:
        if t.get("Name","").strip():result.add("competition")
        if t.get("Gender") in ("0","1","M","W"):result.add("gender")
        if t.get("Season","").strip():result.add("season")
    a,b=r.get("NoTeamA"),r.get("NoTeamB")
    if positive(a) and positive(b) and a!=b and positive(tid):
        for side,ident in (("A",a),("B",b)):
            nodes=r.findall("Team"+side)
            if len(nodes)==1 and nodes[0].get("No")==ident and nodes[0].get("NoTournament")==tid and nodes[0].get("Name","").strip():
                result.add("team"+side)
    pools=r.findall("Pool")
    if len(pools)==1 and positive(r.get("NoPool")) and pools[0].get("No")==r.get("NoPool") and positive(tid) and pools[0].get("NoTournament")==tid:
        if pools[0].get("Name","").strip():result.add("pool")
        if pools[0].get("RoundName","").strip():result.add("round")
    status=r.get("Status")
    if status in {str(i) for i in range(1,28)}:result.add("status")
    if status not in ("24","25","26","27") or r.get("ResultType")!="0":return result
    target={"1":3,"2":4,"Set5_Points25_Rally":3,"Set7_Points15":4}.get(r.get("Format"))
    x,y=metric(r.get("MatchPointsA")),metric(r.get("MatchPointsB"))
    n=metric(r.get("NbSets"))
    if target is None or x is None or y is None or max(x,y)!=target or min(x,y)>=target or n!=x+y:return result
    result.add("finalSetTotal")
    wins=[0,0]
    for i in range(1,n+1):
        p,q=(metric(r.get(f"PointsTeam{s}Set{i}")) for s in "AB")
        minimum=15 if target==4 or i==5 else 25
        if p is None or q is None or max(wins)>=target or abs(p-q)<2 or max(p,q)!=max(minimum,min(p,q)+2):return result
        wins[0 if p>q else 1]+=1
    if any(r.get(f"PointsTeam{s}Set{i}") not in (None,"") for s in "AB" for i in range(n+1,8)):return result
    if wins==[x,y]:result.add("completeRegulationSetScores")
    return result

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
        if r.get("DeletedDT","").strip():
            rejected["deleted_match"]+=1;continue
        try:
            start=dt.datetime.fromisoformat(r.get("DateTimeUtc","").replace("Z","+00:00"))
            if start.utcoffset() is None:raise ValueError()
        except ValueError:
            rejected["unconfirmed_time"]+=1;continue
        if start.astimezone(ZoneInfo("Asia/Bangkok")).date().isoformat()!=day:continue
        accepted.append(r)
    return {"status":"ok","source":URL,"date":day,"returnedRecords":len(items),"confirmedBangkokMatches":len(accepted),"fieldPresence":{f:sum(bool(r.get(f,"").strip()) for r in accepted) for f in FIELDS},"relationPresence":{n:sum(r.find(n) is not None for r in accepted) for n in RELATIONS},"relationFieldPresence":{n:{f:sum(len(r.findall(n))==1 and bool(r.find(n).get(f,"").strip()) for r in accepted) for f in fields.split()} for n,fields in RELATIONS.items()},"validatedFieldCounts":dict(Counter(k for r in accepted for k in validated_fields(r))),"rejected":dict(rejected),"scope":"capability_only_no_match_import"}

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
    match=ET.fromstring('<VolleyballMatch No="9" NoTournament="10" NoTeamA="11" NoTeamB="12" NoPool="13" Status="25" ResultType="0" Format="1" NbSets="3" MatchPointsA="3" MatchPointsB="0" PointsTeamASet1="25" PointsTeamBSet1="20" PointsTeamASet2="26" PointsTeamBSet2="24" PointsTeamASet3="25" PointsTeamBSet3="0"><TeamA No="11" NoTournament="10" Name="Alpha"/><TeamB No="12" NoTournament="10" Name="Beta"/><Tournament No="10" Gender="0" Name="League" Season="2026"/><Pool No="13" NoTournament="10" Name="Pool A" RoundName="Final"/></VolleyballMatch>')
    assert validated_fields(match)=={"teamA","teamB","competition","gender","season","pool","round","status","finalSetTotal","completeRegulationSetScores"}
    for key,value in (("PointsTeamASet1","24"),("PointsTeamASet4","25"),("NbSets","4"),("Status","5"),("ResultType","1"),("ResultType","2"),("ResultType","3"),("ResultType",""),("PointsTeamBSet4","0")):
        copy=ET.fromstring(ET.tostring(match));copy.set(key,value)
        assert "completeRegulationSetScores" not in validated_fields(copy)
    # Missing ResultType is not evidence of a normally finished match.
    copy=ET.fromstring(ET.tostring(match));del copy.attrib["ResultType"]
    assert "finalSetTotal" not in validated_fields(copy)
    # Valid seven-set format: four wins, all sets played to at least 15.
    seven=ET.fromstring(ET.tostring(match))
    seven.attrib.update(Format="2",NbSets="7",MatchPointsA="4",MatchPointsB="3")
    for i in range(1,8):
        seven.set(f"PointsTeamASet{i}","15" if i%2 else "12")
        seven.set(f"PointsTeamBSet{i}","12" if i%2 else "15")
    assert "completeRegulationSetScores" in validated_fields(seven)
    match.find("Tournament").set("Gender","2")
    assert "gender" not in validated_fields(match)
    match.find("Pool").set("NoTournament","999")
    assert "round" not in validated_fields(match)
    match.set("DeletedDT","2026-12-08T00:00:00Z")
    assert not validated_fields(match)
    deleted=b'<VolleyballMatches NbItems="1"><VolleyballMatch No="1" DateTimeUtc="2026-12-08T10:00:00Z" DeletedDT="2026-12-08T12:00:00Z"/></VolleyballMatches>'
    assert summarize(deleted,d)["confirmedBangkokMatches"]==0
    assert summarize(deleted,d)["rejected"]=={"deleted_match":1}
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
