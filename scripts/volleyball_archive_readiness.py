"""Read-only archive diagnostics. No database writes, provider requests or rights inference."""
import argparse
from collections import Counter, defaultdict
from datetime import date, datetime, timedelta, timezone
import json
from pathlib import Path
from volleyball_archive_import_v3 import read_archive, verified_sets, _number, _external
from volleyball_source_integration_v2 import _stamp

def classify(row, day, now):
    if not isinstance(row,dict):return "invalid_row"
    if row.get("sourceConflicts"):return "source_conflict"
    if not isinstance(row.get("id"),str) or not row["id"]:return "missing_id"
    if row.get("status") not in ("scheduled","completed"):return "unsupported_status"
    if row.get("gender") not in ("men","women") or row.get("discipline") not in ("teams","beach"):return "missing_scope"
    try:
        start=_stamp(row.get("start"));observed=_stamp(row.get("checkedAt"))
        if observed>now or row.get("date")!=day or (start+timedelta(hours=7)).date().isoformat()!=day:return "invalid_date"
        a,b=(_external(row.get(k)) for k in ("aId","bId"))
        if a==b or any(v.strip().lower() in ("0","-1","-2","none","null","unknown","undefined") for v in (a,b)):return "invalid_team_ids"
    except (TypeError,ValueError,AttributeError):return "invalid_identity_or_timestamp"
    if row["status"]=="scheduled":return "scheduled_metadata_candidate"
    try:
        if start>observed:raise ValueError()
        score=row.get("score")
        if not isinstance(score,list) or len(score)!=2:raise ValueError()
        h,a=map(_number,score)
        discipline="indoor" if row["discipline"]=="teams" else "beach"
        target=3 if discipline=="indoor" else 2
        if max(h,a)!=target or not 0<=min(h,a)<target or row.get("winner") not in (None,1 if h>a else 2):raise ValueError()
    except (TypeError,ValueError):return "invalid_final_result"
    try:
        parts=verified_sets(row.get("periodScores"),h,a,discipline)
    except ValueError:return "final_valid_sets_conflicting_or_partial"
    return "final_valid_complete_sets" if parts else "final_valid_sets_missing"

def report(doc, now):
    if doc.get("sport")!="volleyball" or not isinstance(doc.get("matches"),list):raise ValueError("Invalid archive")
    day=doc["date"]
    if date.fromisoformat(day).isoformat()!=day:raise ValueError("Invalid archive day")
    now=_stamp(now)
    rows=doc["matches"]
    identities=Counter((r.get("provider"),r.get("id")) for r in rows if isinstance(r,dict) and isinstance(r.get("provider"),str) and isinstance(r.get("id"),str))
    counts=Counter();providers=defaultdict(Counter)
    for r in rows:
        provider=r.get("provider") if isinstance(r,dict) else None
        provider=provider if isinstance(provider,str) and provider else "unknown"
        mid=r.get("id") if isinstance(r,dict) else None
        if isinstance(mid,str) and identities[(provider,mid)]>1:status="duplicate_provider_id"
        else:status=classify(r,day,now)
        counts[status]+=1;providers[provider][status]+=1
    return {"date":day,"matches":len(rows),"counts":dict(counts),
            "byProvider":{k:dict(v) for k,v in sorted(providers.items())},
            "scope":"Archive shape and result validation only; not permission, reviewed mapping or import eligibility."}

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("archive",type=Path)
    p.add_argument("--now",default=datetime.now(timezone.utc).isoformat())
    a=p.parse_args()
    print(json.dumps(report(read_archive(a.archive),a.now),ensure_ascii=False,sort_keys=True))

if __name__=="__main__":main()
