"""OpenFootball CC0 source staging; never overwrite canonical fixtures or odds."""
import datetime as dt
import json
import os
import re
import sys
import tempfile
from pathlib import Path
from urllib.request import Request, build_opener, HTTPRedirectHandler

ROOT=Path(__file__).resolve().parents[1]
FILES=("de.1","en.1","en.2","es.1","fr.1","it.1","nl.1","pt.1")
SEASON="2026-27"
BASE="https://raw.githubusercontent.com/openfootball/football.json/"
DEST=ROOT/"data/openfootball/2026-27.json"

class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self,*args,**kwargs):return None

def label(v):
    return isinstance(v,str) and 0<len(v.strip())<=160 and not re.search(r"[\x00-\x1f<>]",v)

def score(v):
    return isinstance(v,list) and len(v)==2 and all(type(x) is int and 0<=x<=99 for x in v)

def normalize(code,doc):
    if code not in FILES or not isinstance(doc,dict) or not label(doc.get("name")) or not isinstance(doc.get("matches"),list) or not 1<=len(doc["matches"])<=2000:
        raise ValueError("invalid league")
    rows=[];seen=set()
    for r in doc["matches"]:
        if not isinstance(r,dict) or not all(label(r.get(k)) for k in ("date","team1","team2")):raise ValueError("invalid identity")
        date=dt.date.fromisoformat(r["date"])
        if date.isoformat()!=r["date"] or not dt.date(2026,7,1)<=date<=dt.date(2027,7,31):raise ValueError("invalid season date")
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

def snapshot(revision,docs):
    if not re.fullmatch(r"[0-9a-f]{40}",revision) or set(docs)!=set(FILES):raise ValueError("invalid revision or missing league")
    leagues=[normalize(f,docs[f]) for f in FILES]
    return {"schemaVersion":1,"source":"OpenFootball football.json","license":"CC0-1.0","sourceRevision":revision,"season":SEASON,"mode":"staging_only","kickoffTimezoneVerified":False,"canonicalImport":False,"sourceRows":sum(l["sourceRows"] for l in leagues),"withFullTimeScore":sum(l["withFullTimeScore"] for l in leagues),"leagues":leagues}

def fetch(revision,code):
    if not re.fullmatch(r"[0-9a-f]{40}",revision) or code not in FILES:raise ValueError("invalid source path")
    req=Request(BASE+revision+"/"+SEASON+"/"+code+".json",headers={"Accept":"application/json","User-Agent":"Rallybook-OpenFootball/1"})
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
    print("PASS OpenFootball staging validation and atomic retention")

if __name__=="__main__":
    if sys.argv[1:]==["--self-test"]:self_test()
    elif sys.argv[1:]==["--check-staged"]:
        d=json.loads(DEST.read_text(encoding="utf-8"))
        docs={l["code"]:{"name":l["name"],"matches":[{"date":r["sourceDate"],"time":r["sourceTime"],"team1":r["home"],"team2":r["away"],"round":r["round"],"score":{"ft":r["ft"],"ht":r["ht"]}} for r in l["matches"]]} for l in d["leagues"]}
        assert d==snapshot(d["sourceRevision"],docs)
        print(json.dumps({k:d[k] for k in ("sourceRevision","sourceRows","withFullTimeScore","canonicalImport")}))
    elif len(sys.argv)==3 and sys.argv[1]=="--refresh":
        revision=sys.argv[2]
        d=snapshot(revision,{f:fetch(revision,f) for f in FILES})
        save_atomic(DEST,d)
        print(json.dumps({k:d[k] for k in ("sourceRevision","sourceRows","withFullTimeScore","canonicalImport")}))
    else:raise SystemExit("Specify --self-test, --check-staged or --refresh REVISION")
