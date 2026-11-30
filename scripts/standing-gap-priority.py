"""Prioritize missing current-day table fields without creating fabricated standings."""
from collections import defaultdict

def missing_fields(row):
    standings=row.get("standings") or []
    missing=[]
    for i,side in enumerate(("A","B")):
        s=(standings[i] if i<len(standings) else None) or {}
        overall=(s.get("views") or {}).get("overall") or {}
        for k in ("rank","wins","losses","points"):
            v=overall.get(k) if k in ("wins","losses") else s.get(k)
            if v is None and s.get(k) is None: missing.append(k+side)
    return missing

def priorities(rows, today):
    scores=defaultdict(int)
    for row in rows:
        if row.get("date")!=today: continue
        fields=missing_fields(row)
        if not fields: continue
        keys={c.get("tableKey") for c in row.get("sourceContexts",[]) if c.get("tableEligible") is not False and c.get("tableKey")}
        for key in keys: scores[key]+=len(fields)
    return dict(scores)

def order_jobs(jobs, scores):
    # Round-robin across sports. Prioritize today’s gaps within each sport.
    lanes=defaultdict(list)
    for key,ctx in jobs:
        lanes[ctx["sport"]].append((key,ctx))
    for lane in lanes.values():
        lane.sort(key=lambda item:(-scores.get(item[0],0),item[1].get("provider")!="ESPN",item[0]))
    sports=sorted(lanes,key=lambda s:(-scores.get(lanes[s][0][0],0),s))
    return [lanes[s][i] for i in range(max(map(len,lanes.values()),default=0)) for s in sports if i<len(lanes[s])]
