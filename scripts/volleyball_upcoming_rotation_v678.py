"""Bounded public volleyball schedule rotation; no extra network requests."""
from collections import defaultdict
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo
import re
import json

TZ=ZoneInfo("Asia/Bangkok")
HORIZON=7
BASE="https://scores24.live/en/volleyball/"

def stamp(value):
    try:
        t=datetime.fromisoformat(value.replace("Z","+00:00"))
        return t if t.utcoffset() is not None else None
    except (ValueError,TypeError,AttributeError,OverflowError):
        return None

def choose(jobs,today,ahead,now,observations=None):
    """Reuse one D+2 board slot, leaving D0/D+1 and all other jobs intact."""
    original=("scores24","volleyball",None,None,today+timedelta(days=2))
    if ahead!=2 or original not in jobs or jobs.count(original)!=1:
        return jobs,None
    records=observations if isinstance(observations,dict) else {}
    cycle=int(now.timestamp()//3600)%6
    candidates=[today+timedelta(days=2+(cycle+n)%6) for n in range(6)]
    def age(day):
        r=records.get(day.isoformat())
        t=stamp(r.get("attemptedAt")) if isinstance(r,dict) else None
        return t.timestamp() if t is not None and t<=now else float("-inf")
    selected=min(candidates,key=age)
    replacement=(*original[:4],selected)
    if replacement!=original and replacement in jobs:return jobs,None
    output=list(jobs);output[output.index(original)]=replacement
    return output,selected

def board_report(report):
    day=report.get("date")
    return (report.get("provider")=="Scores24" and isinstance(day,str)
            and report.get("source")==BASE+day and report.get("scope")=="board")

def observations(previous,reports,today,now):
    """Keep real attempts and last usable source observation separate."""
    days={(today+timedelta(days=n)).isoformat() for n in range(HORIZON+1)}
    old=previous if isinstance(previous,dict) else {}
    out={k:dict(v) for k,v in old.items() if k in days and isinstance(v,dict)}
    for r in reports:
        if not isinstance(r,dict) or r.get("provider")!="Scores24" or r.get("date") not in days:continue
        day=r["date"];entry=out.setdefault(day,{})
        status=r.get("status")
        deferred=status=="deferred" or (status=="failed" and str(r.get("error","")).startswith(("Deferred to next hourly update","Source frequency limit","Conservative source request budget","Source returned HTTP 429")))
        if deferred:
            entry.update(status="deferred",deferredAt=now.isoformat())
            continue
        if status not in ("ok","partial","failed"):continue
        entry.update(status=status,attemptedAt=now.isoformat())
        t=stamp(r.get("checkedAt"));prior=stamp(entry.get("lastUsableAt"));n=r.get("matches")
        if (board_report(r) and not r.get("retainedObservation") and t is not None and t<=now
            and (prior is None or t>=prior) and type(n) is int
            and (status=="ok" and n>=0 or status=="partial" and n>0)):
            entry.update(lastUsableAt=r["checkedAt"],lastUsableStatus=status,lastUsableRows=n)
    return dict(sorted(out.items()))

def future_rows(rows,days,today,now,reports,prior_dates):
    """Extend the archive only for exact, observed, non-conflicting fixtures."""
    base={d.isoformat() for d in days}
    verified={}
    for r in reports:
        if not isinstance(r,dict) or not board_report(r) or r.get("status") not in ("ok","partial") or r.get("retainedObservation"):continue
        t=stamp(r.get("checkedAt"))
        if t is not None and t<=now and type(r.get("matches")) is int and r["matches"]>0:
            verified[(r["date"],r["checkedAt"])]=r
    seen=defaultdict(set);identities=defaultdict(set)
    for r in rows:
        if isinstance(r,dict) and isinstance(r.get("id"),str) and isinstance(r.get("date"),str):
            seen[r["id"]].add(r["date"])
            identities[r["id"]].add(json.dumps([r.get(k) for k in ("date","start","aId","bId","a","b","competition","status")],sort_keys=True))
    result=[];extra=set();rejected=0
    for r in rows:
        if not isinstance(r,dict):continue
        if r.get("date") in base:
            result.append(r);continue
        if r.get("provider")!="Scores24":continue
        try:day=date.fromisoformat(r["date"])
        except (KeyError,TypeError,ValueError):continue
        if not today<day<=today+timedelta(days=HORIZON):continue
        mid=r.get("id");t=stamp(r.get("start"));proof=r.get("fixtureBoardObservation")
        ids=[r.get(k) for k in ("aId","bId")]
        names=[r.get(k) for k in ("a","b")]
        if (not isinstance(mid,str) or not re.fullmatch(r"scores24-volleyball-[A-Za-z0-9_-]{1,120}",mid)
            or t is None or t<=now or t.astimezone(TZ).date()!=day or r.get("status")!="scheduled"
            or r.get("sourceConflicts") or r.get("kickoffConfirmed") is False
            or not all(isinstance(x,str) and x.strip() and x.strip().casefold() not in ("0","-1","-2","unknown","null","none") for x in ids) or ids[0]==ids[1]
            or not all(isinstance(x,str) and x.strip() and x.strip().casefold() not in ("tbd","tba","unknown","bye","-","n/a","null","none") for x in names)
            or not isinstance(proof,dict) or proof.get("provider")!="Scores24"
            or proof.get("source")!=BASE+str(proof.get("date"))
            or proof.get("date") not in (day.isoformat(),(day-timedelta(days=1)).isoformat())
            or proof.get("checkedAt")!=r.get("checkedAt")
            or (proof.get("date"),proof.get("checkedAt")) not in verified
            or seen[mid]!={day.isoformat()} or len(identities[mid])!=1 or prior_dates is None or prior_dates.get(mid,set())-{day.isoformat()}):
            rejected+=1;continue
        result.append(r);extra.add(day)
    return result,extra,rejected
