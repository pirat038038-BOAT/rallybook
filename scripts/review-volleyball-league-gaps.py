"""Offline identity review for the next highest-priority volleyball league gaps.
Read retained snapshots only; no classifications, imports, or network calls.
"""
import datetime as dt
import gzip
import json
from pathlib import Path
from collections import Counter
from zoneinfo import ZoneInfo

ROOT=Path(__file__).resolve().parents[1]
TZ=ZoneInfo("Asia/Bangkok")
TARGETS={
    ("Israel","Israel. Premier League"),
    ("Kazakhstan","Kazakhstan. National League"),
    ("Belarus","Belarus. Liga Pro"),
}
def instant(value):
    try:
        t=dt.datetime.fromisoformat(value.replace("Z","+00:00"))
        return t if t.utcoffset() is not None else None
    except (TypeError,ValueError,AttributeError):return None

def preview(doc,day,now):
    if doc.get("sport")!="volleyball" or doc.get("date")!=day:return []
    rows=doc.get("matches")
    if not isinstance(rows,list):return []
    rows=[r for r in rows if isinstance(r,dict) and isinstance(r.get("id"),str)]
    counts=Counter(r["id"] for r in rows)
    groups={}
    for r in rows:
        scope=(r.get("country"),r.get("competition"))
        if scope not in TARGETS or r.get("provider")!="Betapilive":continue
        if r.get("gender") in ("men","women","mixed"):continue
        entry=groups.setdefault(scope,{"country":scope[0],"competition":scope[1],"missingGender":0,"eligibleIdentity":0,"rejections":Counter(),"candidates":[]})
        entry["missingGender"]+=1
        start=instant(r.get("start"));at=instant(r.get("checkedAt"))
        ids=[r.get(k) for k in ("aId","bId")]
        reason=None
        if counts[r["id"]]!=1:reason="duplicate_id"
        elif r.get("sourceConflicts"):reason="source_conflict"
        elif r.get("status") not in ("scheduled","live","completed"):reason="status"
        elif r.get("kickoffConfirmed") is False or r.get("timeValid") is False:reason="unconfirmed_time"
        elif not start or start.astimezone(TZ).date().isoformat()!=day or r.get("date")!=day:reason="date_mismatch"
        elif not at or at>now:reason="invalid_observation"
        elif not all(type(v) is str and v.strip() and v not in ("0","-1","-2","unknown","undefined") for v in ids) or ids[0]==ids[1]:reason="invalid_team_ids"
        elif not str(r.get("source","")).startswith("https://stats.betapilive.com/volleyball/match/"):reason="invalid_source"
        elif r.get("discipline") not in ("teams","indoor"):reason="discipline"
        if reason:entry["rejections"][reason]+=1;continue
        entry["eligibleIdentity"]+=1
        entry["candidates"].append({k:r.get(k) for k in ("id","a","b","aId","bId","start","date","country","competition","source","status","discipline","countryBasis")})
    return [groups[k] for k in sorted(groups)]

def self_test():
    day="2026-12-09";now=dt.datetime(2026,12,9,7,tzinfo=dt.timezone.utc)
    r={"id":"m","provider":"Betapilive","country":"Israel","competition":"Israel. Premier League","a":"Alpha","b":"Beta","aId":"1","bId":"2","source":"https://stats.betapilive.com/volleyball/match/m","status":"scheduled","discipline":"teams","date":day,"start":"2026-12-09T12:00:00Z","checkedAt":"2026-12-09T06:00:00Z"}
    def run(rows):return preview({"sport":"volleyball","date":day,"matches":rows},day,now)
    assert run([r])[0]["eligibleIdentity"]==1
    assert run([r,r])[0]["rejections"]["duplicate_id"]==2
    for patch in ({"sourceConflicts":["x"]},{"status":"postponed"},{"timeValid":False},{"aId":"2"},{"date":"2026-12-10"},{"checkedAt":"2026-12-10T00:00:00Z"}):
        assert run([dict(r,**patch)])[0]["eligibleIdentity"]==0,patch
    assert run([dict(r,gender="men")])==[]
    assert run([dict(r,competition="Other")])==[]
    print("PASS league gap identity diagnostics")

if __name__=="__main__":
    self_test()
    now=dt.datetime.now(dt.timezone.utc)
    day="2026-12-09"
    path=ROOT/"dist/sports-daily/volleyball"/(day+".json.gz")
    if path.exists():
        with gzip.open(path,"rt",encoding="utf-8") as f:doc=json.load(f)
        print("VOLLEYBALL_NEXT_LEAGUE_REVIEW "+json.dumps({"date":day,"groups":preview(doc,day,now)},ensure_ascii=False))
    else:print("VOLLEYBALL_NEXT_LEAGUE_REVIEW snapshot unavailable")
