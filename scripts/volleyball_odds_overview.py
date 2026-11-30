"""Hourly aggregate prices using only complete, same-instant bookmaker pairs."""
from collections import defaultdict
from statistics import median
from volleyball_odds import MARKETS
from volleyball_freshness import parse_stamp

def aggregate_history(quotes):
    snapshots=defaultdict(dict)
    for q in quotes:
        key=tuple(q[k] for k in ("match_id","market","period","line","phase","bookmaker","observed_at"))
        snapshots[key][q["side"]]=q["decimal"]
    hourly={}
    for key,prices in snapshots.items():
        if set(prices)!=set(MARKETS[key[1]]): continue
        stamp=parse_stamp(key[-1])
        hour=stamp.replace(minute=0,second=0,microsecond=0).isoformat()
        group=key[:-1]+(hour,)
        if group not in hourly or stamp>hourly[group][0]:
            hourly[group]=(stamp,prices)
    buckets=defaultdict(list)
    for key,(_,prices) in hourly.items():
        buckets[key[:5]+(key[-1],)].append(prices)
    result=[]
    for key,books in sorted(buckets.items(),key=lambda item: tuple(str(v) for v in item[0])):
        for side in MARKETS[key[1]]:
            vals=[b[side] for b in books]
            result.append(dict(zip(("match_id","market","period","line","phase","observed_at"),key),
                               side=side,decimal=round(median(vals),4),book_count=len(vals),
                               minimum=min(vals),maximum=max(vals)))
    return result
