"""Daily grouping and fixture-level price coverage for normalized volleyball feeds."""
from collections import defaultdict
from volleyball_freshness import parse_stamp
from datetime import datetime, timezone, timedelta

TH = timezone(timedelta(hours=7))

def daily_groups(fixtures, day, discipline="indoor"):
    groups = defaultdict(list)
    seen = set()
    for m in fixtures:
        if m.get("discipline","indoor") != discipline or m["id"] in seen:
            continue
        stamp = datetime.fromisoformat(m["start_at"].replace("Z","+00:00"))
        if stamp.tzinfo is None:
            raise ValueError("Fixture timestamp must have timezone")
        if stamp.astimezone(TH).date().isoformat() != day:
            continue
        seen.add(m["id"])
        groups[(str(m.get("country") or "Unknown"),str(m.get("league_id") or "Unknown"),str(m.get("source") or "Unknown"))].append(m)
    return [{"country":country,"league_id":league,"source":source,"league_name":rows[0].get("league_name") or league,
             "match_count":len(rows),"matches":sorted(rows,key=lambda m:datetime.fromisoformat(m["start_at"].replace("Z","+00:00")))}
            for (country,league,source),rows in sorted(groups.items())]

def price_coverage(fixtures, odds, now=None, max_minutes=60):
    ids={m["id"] for m in fixtures if m.get("status") in ("scheduled","live")}
    sides=defaultdict(set)
    for o in odds:
        if o.get("match_id") not in ids or o.get("market")!="match_winner":
            continue
        price=o.get("decimal")
        if type(price) not in (int,float) or not 1 < price < float("inf") or not o.get("bookmaker") or not o.get("observed_at"):
            continue
        try:
            stamp=parse_stamp(o["observed_at"])
        except (ValueError, TypeError, AttributeError):
            continue
        if now is not None and not 0 <= (now-stamp).total_seconds() <= max_minutes*60:
            continue
        if o.get("side") in ("A","B"):
            sides[(o["match_id"],o["bookmaker"],stamp)].add(o["side"])
    covered={k[0] for k,v in sides.items() if v=={"A","B"}}
    rate=100*len(covered)/len(ids) if ids else None
    return {"eligible":len(ids),"covered":len(covered),"coverage_pct":rate,"target_met":rate>=80 if rate is not None else None,"missing_ids":sorted(ids-covered)}
