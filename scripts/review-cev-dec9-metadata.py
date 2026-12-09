"""Offline review of official CEV fixture metadata against existing daily rows.
No network calls, data mutations, or unreviewed alias bindings.
"""
import datetime as dt
import gzip
import json
import re
import unicodedata
from collections import Counter
from pathlib import Path
from zoneinfo import ZoneInfo

ROOT=Path(__file__).resolve().parents[1]
DAY="2026-12-09"
TZ=ZoneInfo("Asia/Bangkok")
SCOPES={"CEV Champions League":("1947","CLVM"),"CEV Cup":("1949","CCM"),"CEV Challenge Cup":("1951","CHCM")}
def instant(value):
    try:
        t=dt.datetime.fromisoformat(value.replace("Z","+00:00"))
        return t.astimezone(dt.timezone.utc) if t.utcoffset() is not None else None
    except (ValueError,TypeError,AttributeError):return None

def norm(value):
    if not isinstance(value,str):return ""
    return "".join(c for c in unicodedata.normalize("NFC",value).casefold() if c.isalnum())

def preview(doc,manifest,now):
    if doc.get("date")!=DAY or doc.get("sport")!="volleyball" or (manifest.get("date"),manifest.get("season"),manifest.get("gender"))!=(DAY,"2027","men"):
        raise ValueError("Unexpected scope")
    rows=doc["matches"];fixtures=manifest["fixtures"]
    counts=Counter(r["id"] for r in rows)
    official=Counter(f["officialMatchId"] for f in fixtures)
    result=[]
    for f in fixtures:
        fid=f["officialMatchId"];competition=f["competition"];start=instant(f["startUtc"])
        scope=SCOPES.get(competition)
        if not scope or official[fid]!=1 or not re.fullmatch(r"[0-9]+",fid) or not re.fullmatch(r"https://www-old\.cev\.eu/Competition-Area/MatchPage\.aspx\?CID=[0-9]+&ID="+scope[0]+r"&PID=[0-9]+&mID="+fid,f["officialSource"]) or not re.fullmatch(scope[1]+r" [0-9]+",f["officialMatchCode"]) or not start or start.astimezone(TZ).date().isoformat()!=DAY:
            raise ValueError("Invalid reviewed fixture")
        if "venueLocalStart" in f or "venueTimeZone" in f:
            try:
                venue=dt.datetime.fromisoformat(f["venueLocalStart"])
                if venue.tzinfo is not None or venue.replace(tzinfo=ZoneInfo(f["venueTimeZone"])).astimezone(dt.timezone.utc)!=start:
                    raise ValueError("Inconsistent reviewed venue timezone")
            except (KeyError,ValueError,TypeError) as exc:
                raise ValueError("Invalid reviewed venue time") from exc
        if len(f["teams"])!=2 or not all(norm(t) for t in f["teams"]) or norm(f["teams"][0])==norm(f["teams"][1]):raise ValueError("Invalid reviewed teams")
        accepted=[];candidates=[]
        for r in rows:
            if r.get("provider")!="Betapilive" or r.get("competition")!=competition or r.get("country")!="Europe" or r.get("discipline") not in ("teams","indoor") or r.get("date")!=DAY or counts[r["id"]]!=1 or r.get("sourceConflicts") or r.get("status") not in ("scheduled","live","completed") or r.get("kickoffConfirmed") is False or r.get("timeValid") is False or r.get("gender") not in (None,"","unknown","men"):continue
            if instant(r.get("start"))!=start or not isinstance(r.get("source"),str) or not r["source"].startswith("https://stats.betapilive.com/volleyball/match/"):continue
            observed=instant(r.get("checkedAt"))
            if not observed or observed>now:continue
            ids=[r.get(k) for k in ("aId","bId")]
            if any(type(v) not in (str,int) or not str(v).strip() or str(v).strip() in ("0","-1","-2") for v in ids) or str(ids[0])==str(ids[1]):continue
            a,b=norm(r.get("a")),norm(r.get("b"))
            if not a or not b or a==b:continue
            # Only existing local rows from the repository; no external API data.
            candidates.append({k:r.get(k) for k in ("id","a","b","aId","bId","start","competition","gender","round","provider","discipline","country","source")})
            if (a,b)==tuple(norm(t) for t in f["teams"]):accepted.append(r["id"])
        result.append({"officialMatchId":fid,"officialMatchCode":f["officialMatchCode"],"officialTeams":f["teams"],"round":f["round"],"sameScopeTimeRows":candidates,"uniqueExactNameCandidate":accepted[0] if len(accepted)==1 else None})
    # Reviewed exact source bindings are separate from name heuristics.
    bindings=Counter(f["reviewedBinding"]["id"] for f in fixtures if isinstance(f.get("reviewedBinding"),dict))
    ready=[]
    for f,report in zip(fixtures,result):
        b=f.get("reviewedBinding")
        if not isinstance(b,dict) or bindings[b["id"]]!=1 or f.get("reviewedDate")!=DAY:continue
        fields=("id","a","b","aId","bId","provider","country","discipline","competition","source")
        if not all(k in b and b[k] for k in fields):continue
        matched=[r for r in report["sameScopeTimeRows"] if all(r.get(k)==b[k] for k in fields)]
        if len(matched)!=1:continue
        r=matched[0]
        if r.get("round") not in (None,"","unknown",f["round"]):continue
        ready.append({"officialMatchId":f["officialMatchId"],"id":b["id"],"genderMissing":r.get("gender") in (None,"","unknown"),"roundMissing":r.get("round") in (None,"","unknown")})
    bound_ids={f["reviewedBinding"]["id"] for f in fixtures if isinstance(f.get("reviewedBinding"),dict)}
    # List remaining metadata gaps independently from time-match candidates.
    # In particular, a disagreement in kickoff time must not hide a row
    # that needs a subsequent identity review.
    unbound=[]
    for r in rows:
        if r.get("provider")!="Betapilive" or r.get("competition") not in SCOPES or r.get("country")!="Europe" or r.get("id") in bound_ids:continue
        if r.get("gender") not in (None,"","unknown") and r.get("round") not in (None,"","unknown"):continue
        unbound.append({k:r.get(k) for k in ("id","a","b","aId","bId","date","start","competition","gender","round","source","status","timeValid","kickoffConfirmed","sourceConflicts")})
    return {"unboundMetadataGaps":unbound,"date":DAY,"officialFixtures":len(result),"uniqueExactNameCandidates":sum(x["uniqueExactNameCandidate"] is not None for x in result),"reviewedBindingMatches":len(ready),"potentialGender":sum(x["genderMissing"] for x in ready),"potentialRound":sum(x["roundMissing"] for x in ready),"reviewedReady":ready,"review":result,"scope":"offline_review_only_no_enrichment"}

def self_test(manifest):
    f=manifest["fixtures"][0]
    r={"id":"sample","provider":"Betapilive","competition":f["competition"],"country":"Europe","discipline":"teams","date":DAY,"a":f["teams"][0],"b":f["teams"][1],"aId":"1","bId":"2","start":f["startUtc"],"source":"https://stats.betapilive.com/volleyball/match/sample","status":"completed","checkedAt":"2026-12-09T03:00:00Z"}
    now=dt.datetime(2026,12,9,5,tzinfo=dt.timezone.utc)
    def run(rows):return preview({"sport":"volleyball","date":DAY,"matches":rows},manifest,now)
    assert run([r])["uniqueExactNameCandidates"]==1
    assert run([r,dict(r,id="duplicate")])["uniqueExactNameCandidates"]==0
    for patch in ({"a":"Other"},{"gender":"women"},{"sourceConflicts":["conflict"]},{"status":"postponed"},{"start":"2026-12-08T17:01:00Z"},{"aId":"2"}):
        assert run([dict(r,**patch)])["uniqueExactNameCandidates"]==0
    sample=dict(r,competition="CEV Cup",a="Unbound A",b="Unbound B")
    assert run([sample])["unboundMetadataGaps"][0]["id"]=="sample"
    assert run([dict(sample,gender="men",round="16th Finals")])["unboundMetadataGaps"]==[]
    import copy
    broken=copy.deepcopy(manifest)
    fixture=next(f for f in broken["fixtures"] if "venueLocalStart" in f)
    fixture["venueLocalStart"]="2026-12-08T00:00:00"
    try:preview({"sport":"volleyball","date":DAY,"matches":[]},broken,now)
    except ValueError:pass
    else:raise AssertionError("Inconsistent venue time accepted")
    print("PASS CEV reviewed fixture preview guards")

if __name__=="__main__":
    manifest=json.loads((ROOT/"data/volleyball-cev-men-20261209-review.json").read_text())
    self_test(manifest)
    path=ROOT/"dist/sports-daily/volleyball"/(DAY+".json.gz")
    if path.exists():
        with gzip.open(path,"rt",encoding="utf-8") as f:doc=json.load(f)
        print("VOLLEYBALL_CEV_DEC9_PREVIEW "+json.dumps(preview(doc,manifest,dt.datetime.now(dt.timezone.utc)),ensure_ascii=False))
    else:print("VOLLEYBALL_CEV_DEC9_PREVIEW snapshot unavailable")
