"""Read-only rank chart adapter for the existing football overlay."""
import json
from math import isfinite
from datetime import datetime

def timestamp(value):
    dt = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if dt.utcoffset() is None:
        raise ValueError("Timezone required")
    return dt

def prematch_prices(entry, start):
    if entry.get("prematchConflict"):
        return None
    p = entry.get("prematch")
    if not isinstance(p, dict) or p.get("start") != start:
        return None
    info = p.get("priceInfo") or {}
    phase = str(info.get("phase") or "").lower()
    if info.get("inPlay") is True or phase in ("live", "inplay", "in_play"):
        return None
    if info.get("inPlay") is not False and phase not in (
            "prematch", "pre_match", "pregame", "open", "opening", "close", "closing"):
        return None
    try:
        if timestamp(info["checkedAt"]) >= timestamp(start):
            return None
    except (KeyError, TypeError, ValueError, AttributeError):
        return None
    values = p.get("prices")
    if not isinstance(values, list) or len(values) != 2 or not all(
            type(v) in (int,float) and isfinite(v) and v > 1 for v in values):
        return None
    return values, info["checkedAt"]

def series(data, provider, team_id):
    if data.get("sport") != "football" or data.get("version") != 1:
        raise ValueError("Expected football overlay version 1")
    team_id = str(team_id)
    points, seen = [], set()
    for entry in data["entries"]:
        mid, src, a, b, start, day, league, country, gender, discipline = json.loads(entry["identity"])
        if src != provider or team_id not in (a,b):
            continue
        if mid in seen or a == b or mid != str(entry["id"]):
            raise ValueError("Ambiguous match identity")
        seen.add(mid)
        kick = timestamp(start)
        side = 0 if team_id == a else 1
        def rank(i):
            v = entry["ranks"][i]
            if not v or entry.get("rankConflicts", [False,False])[i]:
                return None
            n = v.get("rank")
            if type(n) is not int or n < 1:
                return None
            at = timestamp(v["checkedAt"])
            effective = timestamp(v.get("effectiveAt") or v["checkedAt"])
            return v if effective <= at < kick else None
        own, opp = rank(side), rank(1-side)
        scope = lambda v: tuple(v.get(k) for k in ("provider","season","league","scope","group","conference","split"))
        comparable = bool(own and opp and scope(own)==scope(opp) and own.get("season") and (own.get("league") or own.get("scope")))
        odds = prematch_prices(entry, start)
        points.append(dict(match_id=mid,kickoff=start,league=league,country=country,gender=gender,
            venue="home" if side==0 else "away",opponent_id=b if side==0 else a,
            own_rank=own["rank"] if own else None,opponent_rank=opp["rank"] if opp else None,
            rank_gap=opp["rank"]-own["rank"] if comparable else None,
            comparable=comparable,
            odds_a=odds[0][0] if odds else None,
            odds_b=odds[0][1] if odds else None,
            own_odds=odds[0][side] if odds else None,
            opponent_odds=odds[0][1-side] if odds else None,
            odds_asof=odds[1] if odds else None))
    points.sort(key=lambda p:(timestamp(p["kickoff"]),p["match_id"]))
    return {"provider":provider,"team_id":team_id,"points":points,
        "chart":{"bar":{"field":"rank_gap","axis":"left","labels":"center"},
        "lines":[{"field":k,"axis":"right","labels":"above"} for k in ("own_rank","opponent_rank")],
        "reverse_rank_axis":True,"connect_nulls":False,
        "odds_panel":{"axis":"decimal_odds","connect_nulls":False,
                      "lines":[{"field":k,"dash":True,"labels":"above"} for k in ("own_odds","opponent_odds")]}}}

if __name__ == "__main__":
    import argparse, gzip
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("overlay")
    p.add_argument("provider")
    p.add_argument("team_id")
    a=p.parse_args()
    opener=gzip.open if a.overlay.endswith(".gz") else open
    with opener(a.overlay,"rt",encoding="utf-8") as f:
        print(json.dumps(series(json.load(f),a.provider,a.team_id),ensure_ascii=False,indent=2))
