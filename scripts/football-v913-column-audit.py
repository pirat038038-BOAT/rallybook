"""Measure stored canonical football columns after enrichment; no provider calls."""
import argparse
import collections
import datetime as dt
import gzip
import json
import math
import re
from pathlib import Path
from zoneinfo import ZoneInfo

ROOT=Path(__file__).resolve().parents[1]
TZ=ZoneInfo("Asia/Bangkok")
PLACEHOLDERS={"unknown","tbd","tba","none","null","-","—","n/a","ยังไม่ยืนยันรายการ","ไม่ระบุ","ไม่มีข้อมูล"}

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

def stored_team_totals(s):
    """Stored overall counts only; no audit-time imputation or split mixing."""
    overall=obj(obj(s.get("views")).get("overall"))
    def read(key,*aliases,signed=False):
        values=[v for v in [s.get(key),*(overall.get(k) for k in (key,*aliases))] if v is not None]
        if not values or any(not number(v) or int(v)!=v or abs(v)>1000000 or (not signed and v<0) for v in values):
            return None
        return int(values[0]) if all(v==values[0] for v in values) else None
    p=read("played")
    w,d,l=(read(k) for k in ("wins","draws","losses"))
    if p is not None and (sum(v for v in (w,d,l) if v is not None)>p or all(v is not None for v in (w,d,l)) and w+d+l!=p):
        p=None
    gf=read("goalsFor","for");ga=read("goalsAgainst","against")
    gd=read("goalDifference","difference",signed=True)
    if gf is not None and ga is not None and gd is not None and gd!=gf-ga:
        gf=ga=gd=None
    return dict(played=p,goalsFor=gf,goalsAgainst=ga,goalDifference=gd)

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
        if not isinstance(r,dict) or not text(r.get("id")) or ids[r["id"]]!=1 or r.get("date")!=day or r.get("supplemental"):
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
            add(k,not conflict and not (k=="round" and r.get("roundConflict")) and text(r.get(k)))
        add("gender",not conflict and not r.get("genderConflict") and r.get("gender") in ("men","women","mixed"))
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
            h=obj(f.get("footballHalves"))
            valid=not conflict and not r.get("periodScoreConflict") and r.get("provider")=="ESPN" and r.get("kickoffConfirmed") is not False and h.get("id")==r["id"] and h.get("teamIds")==[str(x) for x in team_ids] and h.get("start")==r.get("start") and h.get("basis")=="ESPN explicit period IDs, regulation final" and h.get("periods")==[1,2] and str(h.get("source","")).startswith(("https://site.api.espn.com/","https://www.espn.com/")) and stamp(h.get("checkedAt")) and start and start<=stamp(h.get("checkedAt"))<=now and isinstance(h.get("scores"),list) and len(h["scores"])==2 and all(isinstance(p,list) and len(p)==2 and all(type(x) is int and 0<=x<=100 for x in p) for p in h["scores"]) and pair(r.get("score")) and pair(h.get("final")) and [sum(p) for p in h["scores"]]==list(map(int,r["score"]))==list(map(int,h["final"]))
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
            for k,v in stored_team_totals(s).items():
                add(k+side,not conflict and v is not None)
            records=f.get("records")
            archive=records[i] if isinstance(records,list) and len(records)==2 else None
            add("archiveForm"+side,not conflict and isinstance(archive,list) and len(archive)==3 and all(count(v) for v in archive) and sum(archive)>0)
        h=obj(f.get("footballHistoryWindows"))
        teams=seq(h.get("teams"))
        history_bound=not conflict and h.get("basis")=="canonical_completed_archive_before_fixture_date" and h.get("cutoffDate")==day and len(teams)==2
        def sample(w,n):
            v=obj(obj(w).get(str(n)))
            return all(type(v.get(k)) is int and v[k]>=0 for k in ("played","wins","draws","losses")) and v["played"]<=n and v["played"]==sum(v[k] for k in ("wins","draws","losses")) and v.get("complete") is (v["played"]==n) and v["played"]==n
        for n in (5,10,15,20,25):
            for i,side in enumerate(("A","B")):
                for scope in ("overall","home","away"):
                    add("history"+side+scope.title()+str(n),history_bound and sample(obj(teams[i]).get(scope),n))
            add("h2h"+str(n),history_bound and sample(h.get("h2h"),n))
        scoped=obj(f.get("footballH2HScopes"))
        scopes=obj(scoped.get("scopes"))
        scoped_bound=(not conflict and not r.get("genderConflict") and r.get("kickoffConfirmed") is not False
            and scoped.get("basis")=="independently_bound_completed_archive_before_fixture_date"
            and scoped.get("cutoffDate")==day and scoped.get("perspective")=="A"
            and scoped.get("provider")==r.get("provider") and scoped.get("ids")==team_ids
            and scoped.get("start")==r.get("start") and isinstance(f.get("keys"),list)
            and len(f["keys"])==2 and f["keys"][0]!=f["keys"][1] and scoped.get("keys")==f["keys"])
        def archive_all(scope):
            v=obj(obj(scopes.get(scope)).get("all"))
            return v if v.get("archiveOnly") is True and all(type(v.get(k)) is int and v[k]>=0 for k in ("played","wins","draws","losses")) and v["played"]==sum(v[k] for k in ("wins","draws","losses")) else {}
        totals=[archive_all(s) for s in ("overall","home","away")]
        consistent=all(totals) and all(totals[0][k]==totals[1][k]+totals[2][k] for k in ("played","wins","draws","losses"))
        for i,scope in enumerate(("overall","home","away")):
            for n in (5,10,15,20,25):
                add("h2h"+scope.title()+str(n),scoped_bound and consistent and totals[i]["played"]>=n and sample(scopes.get(scope),n))
            add("h2h"+scope.title()+"ArchiveAll",scoped_bound and consistent and totals[i]["played"]>0)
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

def read(p):
    return json.loads(gzip.decompress(p.read_bytes()))
def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--date",default=dt.datetime.now(TZ).date().isoformat())
    a=p.parse_args();day=dt.date.fromisoformat(a.date).isoformat()
    board=read(ROOT/"dist/sports-daily/football"/(day+".json.gz"))
    if board.get("date")!=day or board.get("sport")!="football":raise ValueError("Board identity mismatch")
    path=ROOT/"dist/sports-detail/football/form"/(day+".json.gz")
    forms=read(path).get("matches",{}) if path.exists() else {}
    report=measure(board["matches"],forms,day,dt.datetime.now(TZ))
    report["sourceAttemptedAt"]=board.get("attemptedAt")
    report["formFilePresent"]=path.exists()
    report["apiRequests"]=0
    print(json.dumps(report,ensure_ascii=False))
if __name__=="__main__":main()
