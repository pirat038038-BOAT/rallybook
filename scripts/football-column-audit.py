"""Measure stored canonical football columns after enrichment; no provider calls."""
import argparse
import collections
import copy
import runpy
import datetime as dt
import gzip
import json
import math
import re
from pathlib import Path
from zoneinfo import ZoneInfo

ROOT=Path(__file__).resolve().parents[1]
TZ=ZoneInfo("Asia/Bangkok")
PLACEHOLDERS={"unknown","tbd","tba","none","null","-","ยังไม่ยืนยันรายการ","ไม่ระบุ","ไม่มีข้อมูล"}

def text(v):
    return isinstance(v,str) and bool(v.strip()) and v.strip().casefold() not in PLACEHOLDERS
def number(v):
    return type(v) in (int,float) and math.isfinite(v)
def count(v):
    return number(v) and 0<=v<1e9 and int(v)==v
def stamp(v):
    try:
        t=dt.datetime.fromisoformat(v)
        return t if t.utcoffset() is not None else None
    except (ValueError,TypeError):return None
def pair(v):
    return isinstance(v,list) and len(v)==2 and all(count(x) or isinstance(x,str) and re.fullmatch(r"[0-9]{1,6}",x) for x in v)
def obj(v):
    return v if isinstance(v,dict) else {}
def seq(v):
    return v if isinstance(v,list) else []
def getside(v,i):
    return v[i] if isinstance(v,list) and len(v)==2 and isinstance(v[i],dict) else {}
def price(v):
    return number(v) and 1<v<100000

def measure(rows,forms,day,now):
    if not isinstance(rows,list):raise ValueError("Expected list of canonical rows")
    forms=obj(forms)
    if not isinstance(now,dt.datetime) or now.utcoffset() is None:raise ValueError("Expected timezone-aware audit time")
    columns=collections.defaultdict(lambda:{"eligible":0,"available":0})
    reasons=collections.Counter()
    by_provider=collections.defaultdict(lambda:collections.defaultdict(lambda:{"eligible":0,"available":0}))
    provider_rows=collections.Counter()
    def add(k,ok):
        for counters in (columns,by_provider[provider]):
            counters[k]["eligible"]+=1
            counters[k]["available"]+=int(bool(ok))
    ids=collections.Counter(r["id"] for r in rows if isinstance(r,dict) and text(r.get("id")))
    for r in rows:
        if not isinstance(r,dict) or not text(r.get("id")) or ids[r["id"]]!=1 or r.get("date")!=day:
            reasons["invalid_or_duplicate"]+=1
            continue
        provider=r.get("provider") if text(r.get("provider")) else "Unspecified"
        provider_rows[provider]+=1
        conflict=bool(r.get("sourceConflicts"))
        start=stamp(r.get("start"))
        local=start.astimezone(TZ) if start else None
        add("date",r.get("date")==day)
        add("time",not conflict and r.get("kickoffConfirmed") is not False and local and local.date().isoformat()==day and r.get("time")==local.strftime("%H:%M"))
        for k in ("country","competition","round","a","b"):
            add(k,not conflict and text(r.get(k)))
        add("gender",not conflict and r.get("gender") in ("men","women","mixed"))
        add("discipline",not conflict and r.get("discipline")=="teams")
        add("status",r.get("status") in ("scheduled","live","completed","postponed","cancelled","abandoned"))
        add("source",text(r.get("provider")) and str(r.get("source","")).startswith("https://") and stamp(r.get("checkedAt")) and stamp(r.get("checkedAt"))<=now)
        if r.get("status") in ("live","completed"):
            add("score",not conflict and pair(r.get("score")))
        f=forms.get(r["id"],{})
        team_ids=[r.get("aId"),r.get("bId")]
        if not all((text(v) or type(v) is int and v>0) for v in team_ids) or team_ids[0]==team_ids[1] or not start or not isinstance(f,dict) or f.get("ids")!=team_ids or f.get("start")!=r.get("start"):f={}
        if r.get("status")=="completed":
            add("winner",not conflict and type(r.get("winner")) in (int,str) and r.get("winner") in (1,2,"draw") and pair(r.get("score")))
            meta=obj(r.get("matchMetadata"));h=obj(meta.get("regulationHalves"))
            valid=not conflict and not r.get("periodScoreConflict") and h.get("basis")=="ESPN explicit period IDs, regulation final" and h.get("periods")==[1,2] and isinstance(h.get("scores"),list) and len(h["scores"])==2 and all(pair(p) for p in h["scores"]) and pair(r.get("score")) and [sum(map(int,p)) for p in h["scores"]]==list(map(int,r["score"]))
            if not valid:
                h=obj(f.get("footballHalves"))
                valid=not conflict and not r.get("periodScoreConflict") and r.get("provider")=="ESPN" and h.get("basis")=="ESPN explicit period IDs, regulation final" and str(h.get("source","")).startswith(("https://site.api.espn.com/","https://www.espn.com/")) and stamp(h.get("checkedAt")) and stamp(h.get("checkedAt"))<=now and isinstance(h.get("scores"),list) and len(h["scores"])==2 and all(pair(p) for p in h["scores"]) and pair(r.get("score")) and [sum(map(int,p)) for p in h["scores"]]==list(map(int,r["score"]))
            add("verifiedFirstHalf",valid);add("verifiedSecondHalf",valid)

        for i,side in enumerate(("A","B")):
            s=getside(r.get("standings"),i)
            overall=obj(obj(s.get("views")).get("overall"))
            prev=getside(f.get("previous"),i)
            add("rank"+side,not conflict and count(s.get("rank")) and s["rank"]>0)
            add("previousRank"+side,not conflict and count(prev.get("rank")) and prev["rank"]>0 and text(prev.get("season")) and str(prev.get("source","")).startswith("https://"))
            add("points"+side,not conflict and number(s.get("points")))
            for k in ("wins","draws","losses"):
                v=overall.get(k) if overall.get(k) is not None else s.get(k)
                add(k+side,not conflict and count(v))
            records=f.get("records")
            archive=records[i] if isinstance(records,list) and len(records)==2 else None
            add("archiveForm"+side,not conflict and isinstance(archive,list) and len(archive)==3 and all(count(v) for v in archive) and sum(archive)>0)
        if r.get("status") not in ("cancelled","postponed","abandoned","walkover"):
            info=obj(r.get("priceInfo"))
            prices=seq(r.get("prices"))
            add("priceA",not conflict and bool(info) and len(prices)==2 and price(prices[0]))
            add("priceB",not conflict and bool(info) and len(prices)==2 and price(prices[1]))
            add("priceX",not conflict and price(info.get("draw")))
            if r.get("status") in ("scheduled","live"):
                t=stamp(info.get("checkedAt"))
                historical=str(info.get("phase","")).lower() in ("open","opening","previous","close","closing","final") or str(info.get("observationBasis","")).lower()=="last_price_change"
                recent=not conflict and t and t<=now and now-t<=dt.timedelta(hours=1) and not historical
                for i,side in enumerate(("A","B")):
                    add("price"+side+"RecentlyChecked",recent and len(prices)==2 and price(prices[i]))
                add("priceXRecentlyChecked",recent and price(info.get("draw")))
            for field,keys in (("doubleChanceQuote",("1X","12","X2")),("asianHandicapQuote",("A","B")),("goalsTotalQuote",("Over","Under"))):
                q=obj(r.get(field));t=stamp(q.get("checkedAt"))
                valid=not conflict and q.get("provider") in ("MoviOdds","API-Football") and text(q.get("bookmaker")) and t and t<=now and all(price(obj(q.get("prices")).get(k)) for k in keys) and q.get("period") in ("match","match-inplay") and (q.get("period")=="match-inplay")== (q.get("stage")=="inplay")
                if field!="doubleChanceQuote":valid=valid and number(q.get("line")) and (field!="goalsTotalQuote" or q["line"]>=0)
                add(field,valid)
                if r.get("status") in ("scheduled","live"):
                    active=(q.get("stage")=="prematch" and r.get("status")=="scheduled" and start and start>now) or (q.get("stage")=="inplay" and r.get("status")=="live")
                    add(field+"Fresh",valid and active and now-t<=dt.timedelta(hours=1))
    def summary(values):
        return {k:{**v,"missing":v["eligible"]-v["available"],"coveragePct":round(v["available"]*100/v["eligible"],2)} for k,v in sorted(values.items())}
    return {"date":day,"checkedAt":now.isoformat(),"inputRows":len(rows),"excluded":dict(reasons),
            "evaluatedRows":len(rows)-sum(reasons.values()),
            "basis":"Canonical stored rows and bound archived form only; browser supplements excluded. Standings include all fixtures, some leagues/cups may not publish tables. Score denominators depend on status. Stored market availability is separate from active freshness. AI not measured.",
            "columns":summary(columns),
            "providerBasis":"Grouped by canonical fixture provider, not the provider supplying a particular field. RecentlyChecked means a nonhistorical observation checked in the last hour, not proof of a current executable price.",
            "byFixtureProvider":{p:{"rows":provider_rows[p],"columns":summary(v)} for p,v in sorted(by_provider.items())}}

def type_recovery_preview(rows):
    """Measure possible exact type recovery on retained rows; never persist changes."""
    rules=runpy.run_path(str(ROOT/"scripts/football-daily-field-recovery.py"))
    totals=collections.defaultdict(lambda:{"rows":0,"genderRecovered":0,"disciplineRecovered":0})
    ids=collections.Counter(r["id"] for r in rows if isinstance(r,dict) and text(r.get("id")))
    for r in rows:
        if not isinstance(r,dict) or not text(r.get("id")) or ids[r["id"]]!=1:
            continue
        provider=r.get("provider") if text(r.get("provider")) else "Unspecified"
        c=totals[provider];c["rows"]+=1
        if not rules["eligible"](r):continue
        candidate=copy.deepcopy(r)
        if not isinstance(candidate.get("fieldEvidence",{}),dict):continue
        rules["recover_verified_competition_type"](candidate)
        for k in ("gender","discipline"):
            if not r.get(k) and rules["field_value"](candidate,k) and rules["valid_evidence"]((candidate.get("fieldEvidence") or {}).get(k)):
                c[k+"Recovered"]+=1
    return {"mode":"read_only_candidate_preview","apiRequests":0,"byFixtureProvider":dict(sorted(totals.items()))}

ROUND_CODES={"soccer/eng.1":"PL","soccer/eng.2":"ELC","soccer/esp.1":"PD","soccer/ger.1":"BL1","soccer/ita.1":"SA","soccer/fra.1":"FL1","soccer/ned.1":"DED","soccer/por.1":"PPL","soccer/bra.1":"BSA","soccer/uefa.champions":"CL","soccer/fifa.world":"WC","soccer/uefa.euro":"EC"}
ROUND_LABEL=re.compile(r"(?:(?:Matchweek|League stage matchday|Group stage matchday) (?:[1-9]|[1-9][0-9]|100)|Round of (?:16|32)|Quarter-finals|Semi-finals|Final|Third place)")

def round_recovery_preview(rows,doc,day,now):
    """Read-only projection of exact Football-Data.org round evidence."""
    import unicodedata
    def name(v):
        return " ".join(unicodedata.normalize("NFKC",v).casefold().split()) if text(v) else ""
    def fresh(v):
        t=stamp(v)
        return bool(t and dt.timedelta(0)<=now-t<=dt.timedelta(days=1))
    def key(r,code):
        t=stamp(r.get("start"));a,b=name(r.get("a")),name(r.get("b"))
        return (code,t,a,b) if code and t and t.astimezone(TZ).date().isoformat()==day and r.get("date")==day and a and b and a!=b else None
    result={"mode":"read_only_candidate_preview","apiRequests":0,"sourceRows":0,"sourceRowsWithRound":0,"exactCandidates":0,"recoverableRounds":0,"reasons":{}}
    if not isinstance(doc,dict) or doc.get("provider")!="Football-Data.org" or doc.get("enabled") is not True or not fresh(doc.get("checkedAt")) or not isinstance(doc.get("matches"),list) or not isinstance(doc.get("dateFrom"),str) or not isinstance(doc.get("dateTo"),str) or not doc["dateFrom"]<=day<=doc["dateTo"]:
        result["status"]="unavailable_or_stale";return result
    sources=collections.defaultdict(list);targets=collections.defaultdict(list)
    reasons=collections.Counter()
    source_ids=collections.Counter(q["sourceMatchId"] for q in doc["matches"] if isinstance(q,dict) and type(q.get("sourceMatchId")) is int)
    canonical_ids=collections.Counter(r["id"] for r in rows if isinstance(r,dict) and text(r.get("id")))
    for q in doc["matches"]:
        if not isinstance(q,dict) or q.get("date")!=day:continue
        result["sourceRows"]+=1
        if isinstance(q.get("round"),str) and ROUND_LABEL.fullmatch(q["round"]):result["sourceRowsWithRound"]+=1
        mid=q.get("sourceMatchId")
        code=q.get("competitionCode")
        k=key(q,code) if isinstance(code,str) and code in ROUND_CODES.values() else None
        if not k or type(mid) is not int or mid<=0 or source_ids[mid]!=1 or q.get("source")!="https://www.football-data.org/" or not fresh(q.get("checkedAt")):continue
        sources[k].append(q)
    for r in rows:
        if not isinstance(r,dict) or not text(r.get("id")) or canonical_ids[r["id"]]!=1 or r.get("sourceConflicts") or r.get("supplemental") or r.get("kickoffConfirmed") is False or r.get("gender") in ("women","mixed"):continue
        codes={ROUND_CODES[c["feed"]] for c in seq(r.get("sourceContexts")) if isinstance(c,dict) and c.get("provider")=="ESPN" and c.get("tableEligible") is not False and isinstance(c.get("feed"),str) and c["feed"] in ROUND_CODES}
        k=key(r,next(iter(codes))) if len(codes)==1 else None
        if k:targets[k].append(r)
    for k,group in targets.items():
        if len(group)!=1 or len(sources[k])>1:
            reasons["ambiguous_identity"]+=len(group);continue
        r=group[0]
        if text(r.get("round")):continue
        if not sources[k]:
            reasons["no_exact_source"]+=1;continue
        result["exactCandidates"]+=1
        q=sources[k][0]
        if not isinstance(q.get("round"),str) or not ROUND_LABEL.fullmatch(q["round"]):
            reasons["source_round_missing"]+=1;continue
        result["recoverableRounds"]+=1
    result["status"]="checked"
    result["reasons"]=dict(reasons)
    return result

def read(p):
    return json.loads(gzip.decompress(p.read_bytes()))
def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--date",default=dt.datetime.now(TZ).date().isoformat())
    p.add_argument("--write",action="store_true")
    a=p.parse_args();day=dt.date.fromisoformat(a.date).isoformat()
    board=read(ROOT/"dist/sports-daily/football"/(day+".json.gz"))
    if board.get("date")!=day or board.get("sport")!="football":raise ValueError("Board identity mismatch")
    path=ROOT/"dist/sports-detail/football/form"/(day+".json.gz")
    forms=read(path).get("matches",{}) if path.exists() else {}
    report=measure(board["matches"],forms,day,dt.datetime.now(TZ))
    report["sourceAttemptedAt"]=board.get("attemptedAt")
    report["typeRecoveryPreview"]=type_recovery_preview(board["matches"])
    fd=ROOT/"dist/football-data-matches.json"
    try:
        fd_doc=json.loads(fd.read_text(encoding="utf-8")) if fd.exists() else {}
    except (OSError,ValueError):fd_doc={}
    report["roundRecoveryPreview"]=round_recovery_preview(board["matches"],fd_doc,day,dt.datetime.now(TZ))
    if a.write:
        out=ROOT/"dist/sports-daily/football-column-coverage.json"
        tmp=out.with_suffix(".tmp")
        tmp.write_text(json.dumps(report,ensure_ascii=False,separators=(",",":")),encoding="utf-8")
        tmp.replace(out)
    print(json.dumps(report,ensure_ascii=False))
if __name__=="__main__":main()
