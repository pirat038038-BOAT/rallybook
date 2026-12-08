"""OpenFootball CC0 source staging; never overwrite canonical fixtures or odds."""
import datetime as dt
import json
import os
import re
import sys
import tempfile
from pathlib import Path
from zoneinfo import ZoneInfo
from urllib.request import Request, build_opener, HTTPRedirectHandler

ROOT=Path(__file__).resolve().parents[1]
FILES=("de.1","en.1","en.2","es.1","fr.1","it.1","nl.1","pt.1")
SEASON="2026-27"
SUPPORTED_SEASONS=("2017-18","2018-19","2019-20","2020-21","2021-22","2022-23","2023-24","2024-25","2025-26",SEASON)
# The pinned upstream 2017/18 folder lacks en.2, nl.1 and pt.1.
# This is an explicit historical availability exception, not permission
# to silently accept incomplete files in any other season.
def season_files(season):
    if season not in SUPPORTED_SEASONS:raise ValueError("unsupported season")
    return ("de.1","en.1","es.1","fr.1","it.1") if season=="2017-18" else FILES

def season_bounds(season):
    if season not in SUPPORTED_SEASONS:raise ValueError("unsupported season")
    year=int(season[:4])
    return dt.date(year,7,1),dt.date(year+1,7,31)
BASE="https://raw.githubusercontent.com/openfootball/football.json/"
DEST=ROOT/"data/openfootball/2026-27.json"

class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self,*args,**kwargs):return None

def label(v):
    return isinstance(v,str) and 0<len(v.strip())<=160 and not re.search(r"[\x00-\x1f<>]",v)

def score(v):
    return isinstance(v,list) and len(v)==2 and all(type(x) is int and 0<=x<=99 for x in v)

def normalize(code,doc,season=SEASON):
    lower,upper=season_bounds(season)
    # Retained 2019/20 Serie A source includes ten fixtures on Aug 1-2, 2020.
    # Keep the exception limited to the observed league and season.
    if season=="2019-20" and code=="it.1":upper=dt.date(2020,8,2)
    if code not in season_files(season) or not isinstance(doc,dict) or not label(doc.get("name")) or not isinstance(doc.get("matches"),list) or not 1<=len(doc["matches"])<=2000:
        raise ValueError("invalid league")
    rows=[];seen=set()
    for r in doc["matches"]:
        if not isinstance(r,dict) or not all(label(r.get(k)) for k in ("date","team1","team2")):raise ValueError("invalid identity")
        date=dt.date.fromisoformat(r["date"])
        if date.isoformat()!=r["date"] or not lower<=date<=upper:raise ValueError("invalid season date")
        h,a=r["team1"].strip(),r["team2"].strip()
        key=(date.isoformat(),h.casefold(),a.casefold())
        if h.casefold()==a.casefold() or key in seen:raise ValueError("duplicate or self match")
        seen.add(key)
        clock=r.get("time")
        if not isinstance(clock,str) or not re.fullmatch(r"(?:[01]\d|2[0-3]):[0-5]\d",clock):clock=None
        sc=r.get("score");sc=sc if isinstance(sc,dict) else {}
        rows.append({"sourceDate":date.isoformat(),"sourceTime":clock,"home":h,"away":a,"round":r["round"] if label(r.get("round")) else None,"ft":sc.get("ft") if score(sc.get("ft")) else None,"ht":sc.get("ht") if score(sc.get("ht")) and score(sc.get("ft")) and all(x<=y for x,y in zip(sc["ht"],sc["ft"])) else None})
    rows.sort(key=lambda r:(r["sourceDate"],r["home"],r["away"]))
    return {"code":code,"name":doc["name"],"sourceRows":len(rows),"withFullTimeScore":sum(r["ft"] is not None for r in rows),"matches":rows}

def snapshot(revision,docs,season=SEASON):
    season_bounds(season)
    if not re.fullmatch(r"[0-9a-f]{40}",revision) or set(docs)!=set(season_files(season)):raise ValueError("invalid revision or missing league")
    leagues=[normalize(f,docs[f],season) for f in season_files(season)]
    return {"schemaVersion":1,"source":"OpenFootball football.json","license":"CC0-1.0","sourceRevision":revision,"season":season,"mode":"staging_only","kickoffTimezoneVerified":False,"canonicalImport":False,"sourceRows":sum(l["sourceRows"] for l in leagues),"withFullTimeScore":sum(l["withFullTimeScore"] for l in leagues),"leagues":leagues}

def fetch(revision,code,season=SEASON):
    season_bounds(season)
    if not re.fullmatch(r"[0-9a-f]{40}",revision) or code not in season_files(season):raise ValueError("invalid source path")
    req=Request(BASE+revision+"/"+season+"/"+code+".json",headers={"Accept":"application/json","User-Agent":"Rallybook-OpenFootball/1"})
    with build_opener(NoRedirect()).open(req,timeout=20) as response:
        raw=response.read(2_000_001)
        if len(raw)>2_000_000:raise ValueError("source size")
        return json.loads(raw)

def save_atomic(path,doc):
    raw=(json.dumps(doc,ensure_ascii=False,separators=(",",":"))+"\n").encode()
    if len(raw)>4*1024*1024:raise ValueError("snapshot size")
    path.parent.mkdir(parents=True,exist_ok=True)
    if path.exists():
        previous=json.loads(path.read_text(encoding="utf-8"))
        # Do not rotate away a complete snapshot on an unexpectedly smaller source.
        old={l["code"]:l["sourceRows"] for l in previous["leagues"]}
        if any(l["sourceRows"]<old.get(l["code"],0) for l in doc["leagues"]):raise ValueError("source row regression")
        if previous==doc:return
    temp=None
    try:
        with tempfile.NamedTemporaryFile(dir=path.parent,delete=False) as f:
            temp=Path(f.name);f.write(raw)
        os.replace(temp,path)
    finally:
        if temp and temp.exists():temp.unlink()

def latest_revision():
    # Resolve the public source once, then pin every league to the same commit.
    req=Request("https://api.github.com/repos/openfootball/football.json/commits/master",headers={"Accept":"application/vnd.github+json","User-Agent":"Rallybook-OpenFootball/1"})
    with build_opener(NoRedirect()).open(req,timeout=15) as response:
        raw=response.read(500001)
        if len(raw)>500000:raise ValueError("revision response size")
        doc=json.loads(raw)
    revision=doc.get("sha") if isinstance(doc,dict) else None
    if not isinstance(revision,str) or not re.fullmatch(r"[0-9a-f]{40}",revision):raise ValueError("invalid revision")
    return revision

def protect_results(previous,current):
    # A source correction or disappearing historical score is review work,
    # not a reason to silently erase a previously staged result.
    old={l["code"]:l for l in previous["leagues"]}
    for l in current["leagues"]:
        p=old[l["code"]]
        if l["sourceRows"]<p["sourceRows"]:raise ValueError("source row regression")
        def identity(r):return (r["sourceDate"],r["home"].casefold(),r["away"].casefold())
        rows={identity(r):r for r in l["matches"]}
        for r in p["matches"]:
            if not score(r.get("ft")):continue
            new=rows.get(identity(r))
            if new is None or new.get("ft")!=r["ft"] or (score(r.get("ht")) and new.get("ht")!=r["ht"]):
                raise ValueError("historical score changed or missing")

def write_health(path,doc):
    path.parent.mkdir(parents=True,exist_ok=True)
    tmp=None
    try:
        with tempfile.NamedTemporaryFile(dir=path.parent,delete=False) as f:
            tmp=Path(f.name);f.write((json.dumps(doc,separators=(",",":"))+"\n").encode())
        os.replace(tmp,path)
    finally:
        if tmp and tmp.exists():tmp.unlink()

def refresh_due(dest,health_path,now,resolve=latest_revision,load=fetch):
    # Once per Bangkok day within the EXISTING hourly job. No sports API
    # keys or quota; no automatic backfill of historical seasons.
    today=now.astimezone(ZoneInfo("Asia/Bangkok")).date()
    if not dt.date(2026,7,1)<=today<dt.date(2027,7,1):
        return {"status":"season_rollover_required","requests":0}
    try:health=json.loads(health_path.read_text(encoding="utf-8"))
    except (OSError,ValueError):health={}
    if isinstance(health,dict) and health.get("attemptDate")==today.isoformat():
        return {"status":"already_attempted_today","requests":0,"lastStatus":health.get("status")}
    report={"attemptDate":today.isoformat(),"checkedAt":now.isoformat(),"season":SEASON,"requests":0,"canonicalImport":False}
    try:
        previous=json.loads(dest.read_text(encoding="utf-8"))
        if previous.get("season")!=SEASON or previous.get("canonicalImport") is not False or previous.get("source")!="OpenFootball football.json":raise ValueError("invalid prior snapshot")
        old_revision=previous["sourceRevision"]
        if not re.fullmatch(r"[0-9a-f]{40}",old_revision):raise ValueError("invalid prior revision")
        # Validate the complete existing snapshot even if upstream is unchanged.
        docs={l["code"]:{"name":l["name"],"matches":[{"date":x["sourceDate"],"time":x["sourceTime"],"team1":x["home"],"team2":x["away"],"round":x["round"],"score":{"ft":x["ft"],"ht":x["ht"]}} for x in l["matches"]]} for l in previous["leagues"]}
        if previous!=snapshot(old_revision,docs):raise ValueError("invalid prior snapshot")
        report.update(retainedRevision=old_revision,sourceRows=previous["sourceRows"],withFullTimeScore=previous["withFullTimeScore"])
        report["requests"]+=1
        revision=resolve()
        if not isinstance(revision,str) or not re.fullmatch(r"[0-9a-f]{40}",revision):raise ValueError("invalid revision")
        report["observedRevision"]=revision
        if revision==old_revision:report["status"]="unchanged_revision"
        else:
            new_docs={}
            for code in FILES:
                report["requests"]+=1
                new_docs[code]=load(revision,code,SEASON)
            current=snapshot(revision,new_docs)
            protect_results(previous,current)
            save_atomic(dest,current)
            report.update(status="updated_staging",retainedRevision=revision,sourceRows=current["sourceRows"],withFullTimeScore=current["withFullTimeScore"])
    except (OSError,ValueError,TypeError,KeyError,AttributeError,OverflowError):
        report["status"]="retained_previous_on_failure"
    write_health(health_path,report)
    return report

def self_test():
    fixture={"date":"2026-08-21","time":"20:00","team1":"A","team2":"B","round":"Matchday 1","score":{"ht":[1,0],"ft":[3,0]}}
    d={"name":"Test","matches":[fixture]}
    docs={f:d for f in FILES}
    x=snapshot("a"*40,docs)
    assert x["sourceRows"]==8 and x["withFullTimeScore"]==8 and x["canonicalImport"] is False
    assert x["leagues"][0]["matches"][0]["sourceTime"]=="20:00"
    assert "kickoffUtc" not in x["leagues"][0]["matches"][0]
    assert normalize(FILES[0],{"name":"Test","matches":[{**fixture,"score":{"ft":[True,0]}}]})["withFullTimeScore"]==0
    for bad in ({"name":"Test","matches":[fixture,fixture]},{"name":"Test","matches":[]},{"name":"Test","matches":[{**fixture,"date":"2025-01-01"}]}):
        try:normalize(FILES[0],bad)
        except ValueError:pass
        else:raise AssertionError("accepted invalid input")
    with tempfile.TemporaryDirectory() as tmp:
        p=Path(tmp)/"snapshot.json";save_atomic(p,x)
        larger=json.loads(json.dumps(x));larger["leagues"][0]["sourceRows"]=2
        save_atomic(p,larger)
        old=p.read_bytes()
        try:save_atomic(p,x)
        except ValueError:pass
        else:raise AssertionError("accepted shrinking source")
        assert p.read_bytes()==old
    for season in SUPPORTED_SEASONS:
        historical={**fixture,"date":season[:4]+"-08-21"}
        hist=snapshot("a"*40,{f:{"name":"Test","matches":[historical]} for f in season_files(season)},season)
        assert hist["season"]==season and hist["sourceRows"]==len(season_files(season))
        if season!=SEASON:
            try:normalize(FILES[0],{"name":"Test","matches":[fixture]},season)
            except ValueError:pass
            else:raise AssertionError("accepted wrong season date")
    early={"name":"Test","matches":[{**fixture,"date":"2017-08-21"}]}
    early_docs={f:early for f in season_files("2017-18")}
    assert len(snapshot("a"*40,early_docs,"2017-18")["leagues"])==5
    for bad_docs,bad_season in (({**early_docs,"en.2":early},"2017-18"),({k:v for k,v in early_docs.items() if k!="de.1"},"2017-18"),(early_docs,"2018-19")):
        try:snapshot("a"*40,bad_docs,bad_season)
        except ValueError:pass
        else:raise AssertionError("accepted invalid season league scope")
    late={"name":"Serie A","matches":[{**fixture,"date":"2020-08-02"}]}
    assert normalize("it.1",late,"2019-20")["sourceRows"]==1
    for code,season,day in (("en.1","2019-20","2020-08-02"),("it.1","2019-20","2020-08-03"),("it.1","2020-21","2021-08-02")):
        try:normalize(code,{"name":"Test","matches":[{**fixture,"date":day}]},season)
        except ValueError:pass
        else:raise AssertionError("accepted unobserved season extension")
    try:season_bounds("../../etc")
    except ValueError:pass
    else:raise AssertionError("accepted invalid season")
    with tempfile.TemporaryDirectory() as tmp:
        p=Path(tmp)/"2026-27.json";health=Path(tmp)/"health.json"
        save_atomic(p,x)
        stamp=dt.datetime(2026,12,8,16,tzinfo=dt.timezone.utc)
        calls=[]
        def revision():calls.append("revision");return "a"*40
        def loader(rev,code,season):calls.append(code);return docs[code]
        assert refresh_due(p,health,stamp,revision,loader)["status"]=="unchanged_revision"
        assert calls==["revision"]
        assert refresh_due(p,health,stamp,revision,loader)["requests"]==0
        next_day=stamp+dt.timedelta(hours=2)
        result=refresh_due(p,health,next_day,lambda:"b"*40,loader)
        assert result["status"]=="updated_staging" and result["requests"]==9
        assert json.loads(p.read_text())["sourceRevision"]=="b"*40
        old=p.read_bytes()
        def broken(rev,code,season):raise OSError("private transport error")
        result=refresh_due(p,health,next_day+dt.timedelta(days=1),lambda:"c"*40,broken)
        assert result["status"]=="retained_previous_on_failure" and result["requests"]==2
        assert p.read_bytes()==old and "private transport error" not in health.read_text()
        def lost_scores(rev,code,season):return {"name":"Test","matches":[{**fixture,"score":{}}]}
        result=refresh_due(p,health,next_day+dt.timedelta(days=2),lambda:"d"*40,lost_scores)
        assert result["status"]=="retained_previous_on_failure" and p.read_bytes()==old
        assert refresh_due(p,health,dt.datetime(2027,7,1,tzinfo=dt.timezone.utc),revision,loader)["status"]=="season_rollover_required"
    print("PASS OpenFootball daily revision check, bounded refresh and last-good retention")

def check_staged(season):
    season_bounds(season)
    d=json.loads((DEST.parent/(season+".json")).read_text(encoding="utf-8"))
    docs={l["code"]:{"name":l["name"],"matches":[{"date":r["sourceDate"],"time":r["sourceTime"],"team1":r["home"],"team2":r["away"],"round":r["round"],"score":{"ft":r["ft"],"ht":r["ht"]}} for r in l["matches"]]} for l in d["leagues"]}
    assert d==snapshot(d["sourceRevision"],docs,season)
    return {k:d[k] for k in ("season","sourceRevision","sourceRows","withFullTimeScore","canonicalImport")}

if __name__=="__main__":
    if sys.argv[1:]==["--self-test"]:self_test()
    elif len(sys.argv) in (2,3) and sys.argv[1]=="--check-staged":
        print(json.dumps(check_staged(sys.argv[2] if len(sys.argv)==3 else SEASON)))
    elif sys.argv[1:]==["--check-all-staged"]:
        print(json.dumps([check_staged(season) for season in SUPPORTED_SEASONS]))
    elif sys.argv[1:]==["--refresh-if-due"]:
        print(json.dumps(refresh_due(DEST,DEST.parent/"refresh-health.json",dt.datetime.now(dt.timezone.utc))))
    elif len(sys.argv) in (3,4) and sys.argv[1]=="--refresh":
        revision=sys.argv[2];season=sys.argv[3] if len(sys.argv)==4 else SEASON
        season_bounds(season)
        d=snapshot(revision,{f:fetch(revision,f,season) for f in season_files(season)},season)
        save_atomic(DEST.parent/(season+".json"),d)
        print(json.dumps({k:d[k] for k in ("season","sourceRevision","sourceRows","withFullTimeScore","canonicalImport")}))
    else:raise SystemExit("Specify --self-test, --check-staged [SEASON], --check-all-staged or --refresh REVISION [SEASON]")
