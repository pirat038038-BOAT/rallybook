"""Point-in-time football ranking lookup; never substitute current standings."""
from bisect import bisect_left
from datetime import datetime, timezone

def instant(value):
    dt = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if dt.utcoffset() is None:
        raise ValueError("Timezone required")
    return dt.astimezone(timezone.utc)

def enrich(fixtures, snapshots):
    groups = {}
    for s in snapshots:
        rank = s["rank"]
        if type(rank) is not int or rank < 1:
            raise ValueError("Invalid rank")
        key = (s["league_id"], s["season"], s["team_id"])
        stamp = instant(s["published_at"])
        bucket = groups.setdefault(key, {})
        if stamp in bucket and bucket[stamp] != rank:
            raise ValueError("Conflicting ranking snapshots")
        bucket[stamp] = rank
    index = {k: (sorted(v), v) for k, v in groups.items()}
    output = []
    for fixture in fixtures:
        row = dict(fixture)
        kickoff = instant(row["kickoff"])
        for side in ("home", "away"):
            key = (row["league_id"], row["season"], row[side + "_team_id"])
            stamps, ranks = index.get(key, ([], {}))
            pos = bisect_left(stamps, kickoff) - 1
            row[side + "_rank"] = ranks[stamps[pos]] if pos >= 0 else None
            row[side + "_rank_asof"] = stamps[pos].isoformat() if pos >= 0 else None
        a, b = row["home_rank"], row["away_rank"]
        row["rank_gap"] = b - a if a is not None and b is not None else None
        output.append(row)
    return output
