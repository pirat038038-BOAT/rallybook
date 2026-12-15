"""V6.48 historical A/B observation series. Never infer official open/close.

Series identities isolate source, event, bookmaker, phase, period, evidence
URL, ordered external team binding and observation basis.
"""
import hashlib
import json
from collections import defaultdict
from volleyball_source_integration_v2 import _stamp

def series_id(group_key):
    # V6.47 key: match, source, observation datetime, then identity fields.
    identity=group_key[:2]+group_key[3:]
    return hashlib.sha256(json.dumps(identity,ensure_ascii=False,separators=(",",":")).encode("utf-8")).hexdigest()

def summarize(rows):
    groups=defaultdict(list)
    for row in rows:groups[row["seriesId"]].append(row)
    result=[]
    for key,items in groups.items():
        by_time=defaultdict(set)
        for r in items:by_time[_stamp(r["checkedAt"])].add((r["priceA"],r["priceB"]))
        # Conflicts cannot become arbitrary first/last points.
        points=[(t,*next(iter(p))) for t,p in sorted(by_time.items()) if len(p)==1]
        conflicts=sum(len(p)!=1 for p in by_time.values())
        meta=items[0]
        entry={k:meta[k] for k in ("id","key","country","gender","league","season","date","teamA","teamB","sourceId","provider","bookmaker","phase","period")}
        entry.update(seriesId=key,observations=len(points),conflictingTimes=conflicts,
                     firstObservedAt=None,lastObservedAt=None,firstPriceA=None,firstPriceB=None,lastPriceA=None,lastPriceB=None,
                     changeA=None,changeB=None,minPriceA=None,maxPriceA=None,minPriceB=None,maxPriceB=None,changes=0)
        if points:
            first,last=points[0],points[-1]
            entry.update(firstObservedAt=first[0].isoformat(),lastObservedAt=last[0].isoformat(),
                firstPriceA=first[1],firstPriceB=first[2],lastPriceA=last[1],lastPriceB=last[2],
                minPriceA=min(p[1] for p in points),maxPriceA=max(p[1] for p in points),
                minPriceB=min(p[2] for p in points),maxPriceB=max(p[2] for p in points),
                changes=sum(a[1:]!=b[1:] for a,b in zip(points,points[1:])))
            if len(points)>=2:
                entry.update(changeA=round(last[1]-first[1],6),changeB=round(last[2]-first[2],6))
        result.append(entry)
    return sorted(result,key=lambda r:(r["lastObservedAt"] or "",r["id"],r["seriesId"]),reverse=True)
