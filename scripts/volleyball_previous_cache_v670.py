"""Closed volleyball season cache retention; no provider calls."""
from datetime import datetime, timedelta, timezone
import re
from urllib.parse import urlsplit, parse_qs

RETRY_FIELD = "volleyballRetryAttemptedAt"

def stamp(value, now):
    try:
        t = datetime.fromisoformat(value.replace("Z", "+00:00"))
        return t if t.utcoffset() is not None and t <= now else None
    except (ValueError, TypeError, AttributeError):
        return None

def season(value):
    if not isinstance(value, str):
        return None
    m = re.fullmatch(r"(20\d{2}|\d{2})(?:[/\-](20\d{2}|\d{2}))?", value.strip())
    if not m:
        return None
    a = int(m[1])
    a += 2000 if a < 100 else 0
    b = int(m[2]) if m[2] else a
    b += 2000 if b < 100 else 0
    return (a, b) if b in (a, a+1) else None

def volleyball_key(key):
    return bool(re.fullmatch(r"ESPN\|volleyball/(?:womens|mens)-college-volleyball\|20\d{2}|Scores24\|volleyball\|[A-Za-z0-9_-]+", key))

def scope(key, doc, now):
    if not isinstance(doc, dict) or not stamp(doc.get("checkedAt"), now):
        return None
    prior = season(doc.get("season"))
    source = doc.get("source")
    if not prior or not isinstance(source, str):
        return None
    try:
        url = urlsplit(source)
    except ValueError:
        return None
    if url.scheme != "https" or url.fragment or url.username or url.password:
        return None
    q = parse_qs(url.query)
    if key.startswith("ESPN|"):
        _, feed, year = key.split("|")
        year = int(year)
        if (url.netloc != "site.api.espn.com" or url.path != f"/apis/v2/sports/{feed}/standings"
                or q.get("season") != [str(year-1)] or prior != (year-1, year-1)
                or doc.get("currentSeason")):
            return None
        end = stamp(doc.get("end"), now)
        if end is None and isinstance(doc.get("end"), str) and re.fullmatch(r"20\d{2}-\d{2}-\d{2}", doc["end"]):
            end = stamp(doc["end"]+"T23:59:59.999999+00:00", now)
        if not end or end.year not in (year-1, year) or end >= stamp(doc["checkedAt"], now):
            return None
        current = (year, year)
    else:
        slug = key.split("|")[2]
        current = season(doc.get("currentSeason"))
        if (url.netloc != "scores24.live" or url.path != f"/en/volleyball/l-{slug}/standings"
                or len(q.get("season", [])) != 1 or season(q["season"][0]) != prior
                or not current or prior != tuple(v-1 for v in current)
                or doc.get("fixtureYears") != [str(v) for v in (current if current[0] != current[1] else current[:1])]):
            return None
    return current, prior

def unique_ranks(doc):
    teams = doc.get("teams")
    if not isinstance(teams, dict):
        return {}
    out = {}
    for tid, values in teams.items():
        if not isinstance(tid, str) or not tid.strip() or not isinstance(values, list) or len(values) != 1:
            continue
        row = values[0]
        if (isinstance(row, list) and len(row) == 2 and type(row[0]) is int
                and 0 < row[0] < 1000000 and isinstance(row[1], str) and row[1].strip()):
            out[tid] = tuple(row)
    return out

def decision(key, old, new, now):
    """Retain unchanged observations and reject partial same-season replacements.

    Do not merge timestamps or ranks across seasons. A full corrected table
    receives its actual new observation timestamp.
    """
    if not volleyball_key(key):
        raise ValueError("Not a supported volleyball cache key")
    new_scope = scope(key, new, now)
    incoming = unique_ranks(new) if new_scope else {}
    if not incoming:
        return "invalid_response"
    old_scope = scope(key, old, now)
    prior = unique_ranks(old) if old_scope else {}
    if not prior:
        return "replace"
    if stamp(new["checkedAt"], now) < stamp(old["checkedAt"], now):
        return "newer_cache_retained"
    if new_scope != old_scope:
        return "replace" if new_scope[0] > old_scope[0] else "older_season_retained"
    if any(tid not in incoming or incoming[tid][1] != rank[1] for tid, rank in prior.items()):
        return "partial_retained"
    if incoming == prior and new.get("teams") == old.get("teams"):
        return "unchanged_retained"
    return "replace"

def retry_due(doc, now):
    doc = doc if isinstance(doc, dict) else {}
    times = [stamp(doc.get(k), now) for k in ("checkedAt", RETRY_FIELD)]
    last = max((t for t in times if t), default=datetime.min.replace(tzinfo=timezone.utc))
    return now-last >= timedelta(days=7)

def espn_retry_key(keys, cache, now):
    candidates = [k for k in keys if k.startswith("ESPN|") and volleyball_key(k)
                  and k in cache and retry_due(cache[k], now)]
    return min(candidates, default=None)
