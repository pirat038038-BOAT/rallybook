"""Coverage history: latest successful snapshot per Thai-local hour."""
from collections import defaultdict
from datetime import timedelta, timezone
from volleyball_freshness import parse_stamp

TH=timezone(timedelta(hours=7))
SCOPES=("all","indoor","beach")

def snapshot_history(previous, coverage, by_discipline, now, days=90):
    if now.tzinfo is None or days<1:
        raise ValueError("Invalid history clock or retention")
    now=now.astimezone(timezone.utc)
    cutoff=now-timedelta(days=days)
    rows={}
    def add(row):
        try:
            stamp=parse_stamp(row["observed_at"])
            scope=row["scope"]
            n,k=row["eligible"],row["covered"]
            if scope not in SCOPES or type(n) is not int or type(k) is not int or not 0<=k<=n or not cutoff<=stamp<=now:
                return
        except (KeyError,TypeError,ValueError,AttributeError):
            return
        hour=stamp.astimezone(TH).replace(minute=0,second=0,microsecond=0).isoformat()
        key=(scope,hour)
        if key not in rows or stamp>=parse_stamp(rows[key]["observed_at"]):
            rows[key]=dict(scope=scope,hour=hour,observed_at=stamp.isoformat(),
                eligible=n,covered=k,coverage_pct=100*k/n if n else None)
    for row in previous: add(row)
    for scope in SCOPES:
        c=coverage if scope=="all" else by_discipline[scope]
        add(dict(scope=scope,observed_at=now.isoformat(),eligible=c["eligible"],covered=c["covered"]))
    return sorted(rows.values(),key=lambda r:(r["hour"],r["scope"]))

def rollup(rows, frequency):
    if frequency not in ("day","month"):
        raise ValueError("Unsupported frequency")
    groups=defaultdict(lambda:[0,0,0])
    for r in rows:
        period=r["hour"][:10 if frequency=="day" else 7]
        g=groups[(r["scope"],period)]
        g[0]+=r["eligible"]
        g[1]+=r["covered"]
        g[2]+=1
    return [dict(scope=scope,period=period,eligible=n,covered=k,snapshots=s,
                 coverage_pct=100*k/n if n else None)
            for (scope,period),(n,k,s) in sorted(groups.items())]
