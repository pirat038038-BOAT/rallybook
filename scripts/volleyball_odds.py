"""Validated price snapshots; never combine bookmakers, lines, periods or phases."""
from collections import defaultdict
from datetime import timedelta
from decimal import Decimal, InvalidOperation
from volleyball_freshness import parse_stamp

MARKETS={
    "match_winner":("A","B"),"set_winner":("A","B"),
    "set_handicap":("A","B"),"point_handicap":("A","B"),
    "total_points":("over","under"),"total_sets":("over","under")
}
LINE_MARKETS={"set_handicap","point_handicap","total_points","total_sets"}

def normalize_quote(q, now, ids):
    if not isinstance(q,dict): return None
    market=q.get("market")
    if q.get("match_id") not in ids or market not in MARKETS or q.get("side") not in MARKETS[market]: return None
    book=q.get("bookmaker")
    price=q.get("decimal")
    if not isinstance(book,str) or not book.strip() or type(price) not in (int,float) or not 1<price<float("inf"): return None
    try: stamp=parse_stamp(q["observed_at"])
    except (KeyError,ValueError,TypeError,AttributeError): return None
    if stamp>now: return None
    phase=q.get("phase") or "unknown"
    if phase not in ("prematch","live","unknown"): return None
    period=q.get("period") or "match"
    if period not in ("match","set1","set2","set3","set4","set5"): return None
    if market=="match_winner" and period!="match": return None
    if market=="set_winner" and period=="match": return None
    line=None
    if market in LINE_MARKETS:
        try:
            n=Decimal(str(q["line"]))
            if not n.is_finite() or abs(n)>1000 or n*4 != (n*4).to_integral_value(): return None
            line="0" if n==0 else str(n.normalize())
        except (KeyError,InvalidOperation,ValueError): return None
    elif q.get("line") is not None: return None
    return dict(match_id=q["match_id"],market=market,side=q["side"],bookmaker=book.strip(),
                observed_at=stamp.isoformat(),decimal=price,phase=phase,period=period,line=line)

def merge_quotes(previous,current,fixtures,now,days=30):
    ids={m["id"] for m in fixtures}
    cutoff=now-timedelta(days=days)
    rows={}
    for q in [*previous,*current]:
        n=normalize_quote(q,now,ids)
        if n is None or parse_stamp(n["observed_at"])<cutoff: continue
        key=tuple(n[k] for k in ("match_id","market","side","bookmaker","observed_at","phase","period","line"))
        rows[key]=n
    return sorted(rows.values(),key=lambda r:(r["observed_at"],r["match_id"],r["market"],r["bookmaker"],r["side"],r["phase"],r["period"],r["line"] or ""))

def latest_pairs(quotes,now,max_minutes=60):
    groups=defaultdict(dict)
    for q in quotes:
        age=(now-parse_stamp(q["observed_at"])).total_seconds()
        if not 0<=age<=max_minutes*60: continue
        key=tuple(q[k] for k in ("match_id","market","bookmaker","phase","period","line","observed_at"))
        groups[key][q["side"]]=q["decimal"]
    latest={}
    for key,sides in groups.items():
        if set(sides)!=set(MARKETS[key[1]]): continue
        group=key[:-1]
        if group not in latest or key[-1]>latest[group]["observed_at"]:
            latest[group]=dict(zip(("match_id","market","bookmaker","phase","period","line","observed_at"),key),prices=sides)
    return list(latest.values())

def eligible_match_prices(fixtures,pairs):
    """Use live pairs for live matches; scheduled matches may have unknown phase."""
    statuses={m["id"]:m.get("status") for m in fixtures}
    return [p for p in pairs if p["market"]=="match_winner" and p["period"]=="match"
            and ((statuses.get(p["match_id"])=="live" and p["phase"]=="live")
                 or (statuses.get(p["match_id"])=="scheduled" and p["phase"] in ("prematch","unknown")))]

def daily_prices(pairs):
    """One coherent pair per match; most recent first, deterministic bookmaker tie."""
    selected={}
    for p in sorted(pairs,key=lambda p:(p["observed_at"],p["bookmaker"])):
        selected[p["match_id"]]=p
    return selected
