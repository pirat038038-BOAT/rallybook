"""One-request private SportAPI.ai football connectivity check."""
import collections
import datetime as dt
import json
import os
import pathlib
import urllib.error
import urllib.request
from zoneinfo import ZoneInfo

class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None

STATUS_MAP = {
    "Scheduled": "scheduled", "LIVE": "live", "FT": "completed",
    "AET": "completed", "PENS": "completed", "Postponed": "postponed",
    "Cancelled": "cancelled", "Suspended": "suspended",
}

def source_dates_for_bangkok(day):
    """Source calendar dates intersecting a Bangkok calendar day."""
    date = dt.date.fromisoformat(day)
    start = dt.datetime.combine(date, dt.time.min, ZoneInfo("Asia/Bangkok"))
    end = start + dt.timedelta(days=1) - dt.timedelta(microseconds=1)
    berlin = ZoneInfo("Europe/Berlin")
    return sorted({t.astimezone(berlin).date().isoformat() for t in (start, end)})

def explicit_fixture_season(row):
    """Accept only explicit provider fields, never a calendar-derived season."""
    import re
    values=[row[k] for k in ('season','season_name') if k in row and row[k] is not None]
    if not values:return None
    if any(not isinstance(v,str) or not re.fullmatch(r'[0-9]{4}(?:[/-][0-9]{2}(?:[0-9]{2})?)?',v.strip()) for v in values):return None
    values={v.strip() for v in values}
    return next(iter(values)) if len(values)==1 else None

def normalize_fixtures(payload, day):
    """Produce source-scoped rows for internal staging only; no canonical merge."""
    if not isinstance(payload, dict) or payload.get("success") is not True or not isinstance(payload.get("data"), list):
        raise ValueError("invalid fixture envelope")
    if payload.get("date", day) != day:
        raise ValueError("calendar date mismatch")
    rows = payload["data"]
    ids = collections.Counter(r.get("id") for r in rows if isinstance(r, dict) and type(r.get("id")) is int)
    result = []
    for r in rows:
        if not isinstance(r, dict) or type(r.get("id")) is not int or r["id"] <= 0 or ids[r["id"]] != 1:
            continue
        if not all(type(r.get(k)) is int and r[k] > 0 for k in ("home_id", "away_id", "league_id")) or r["home_id"] == r["away_id"]:
            continue
        if not all(isinstance(r.get(k), str) and r[k].strip() for k in ("home_team", "away_team", "league_name")):
            continue
        try:
            kickoff = dt.datetime.fromisoformat(r["kickoff_utc"].replace("Z", "+00:00"))
            if kickoff.utcoffset() is None or kickoff.astimezone(ZoneInfo("Europe/Berlin")).date().isoformat() != day:
                continue
        except (KeyError, ValueError, TypeError, AttributeError):
            continue
        status = r.get("status")
        if not isinstance(status, str) or status not in STATUS_MAP:
            continue
        local = kickoff.astimezone(ZoneInfo("Asia/Bangkok"))
        score = [None, None]
        if status in ("FT", "AET", "PENS") and all(type(r.get(k)) is int and 0 <= r[k] <= 100 for k in ("home_score", "away_score")):
            score = [r["home_score"], r["away_score"]]
        season=explicit_fixture_season(r)
        result.append({
            **({"sourceSeason":season,"sourceSeasonBasis":"explicit_fixture_field"} if season else {}),
            "id": "sportapi-ai-football-" + str(r["id"]),
            "provider": "SportAPI.ai", "sourceMatchId": r["id"],
            "sourceLeagueId": r["league_id"], "sourceTeamIds": [r["home_id"], r["away_id"]],
            "sourceDate": day, "date": local.date().isoformat(), "time": local.strftime("%H:%M"),
            "start": kickoff.astimezone(dt.timezone.utc).isoformat(),
            "competition": r["league_name"].strip(), "a": r["home_team"].strip(), "b": r["away_team"].strip(),
            "status": STATUS_MAP[status], "sourceStatus": status, "score": score,
        })
    return result

def summarize(payload, day):
    rows = normalize_fixtures(payload, day)
    received = len(payload["data"])
    return {"received": received, "valid": len(rows), "rejected": received-len(rows),
            "leagues": len({r["sourceLeagueId"] for r in rows}),
            "finalScores": sum(r["score"][0] is not None for r in rows)}

def rate_limits(headers):
    result = {}
    for name, field in (
        ("X-RateLimit-Limit", "dailyLimit"),
        ("X-RateLimit-Remaining", "dailyRemaining"),
        ("X-RateLimit-Reset", "dailyResetUtc"),
        ("X-RateLimit-Month-Limit", "monthlyLimit"),
        ("X-RateLimit-Month-Remaining", "monthlyRemaining"),
        ("X-RateLimit-Month-Reset", "monthlyResetUtc"),
        ("Retry-After", "retryAfterSeconds"),
    ):
        raw = headers.get(name, "")
        if isinstance(raw, str) and raw.isascii() and raw.isdecimal() and len(raw) <= 12:
            result[field] = int(raw)
    return result

def main():
    day = dt.datetime.now(ZoneInfo("Europe/Berlin")).date().isoformat()
    token = os.environ.get("SPORTAPI_AI_FREE_KEY", "").strip()
    result = {"provider":"SportAPI.ai","calendarDate":day,"requests":0,"status":"missing_or_invalid_key"}
    if token.startswith("sk_live_") and token.isascii() and not any(c.isspace() for c in token):
        result["requests"] = 1
        try:
            req = urllib.request.Request("https://sportapi.ai/api/fixtures/date/"+day, headers={"X-Api-Key":token,"Accept":"application/json","User-Agent":"Rallybook/1.0"})
            with urllib.request.build_opener(NoRedirect()).open(req,timeout=15) as response:
                result.update(rate_limits(response.headers))
                raw = response.read(4000001)
            if len(raw)>4000000:
                raise ValueError("oversize")
            result.update(summarize(json.loads(raw), day),status="ok")
            if result["received"] and not result["valid"]:
                result["status"]="schema_mismatch"
        except urllib.error.HTTPError as e:
            result.update(rate_limits(e.headers or {}),status="http_error",httpStatus=e.code)
        except (OSError, ValueError, TypeError):
            result["status"]="invalid_or_unavailable"
    output=json.dumps(result,ensure_ascii=False)
    print(output)
    if os.environ.get("GITHUB_STEP_SUMMARY"):
        with pathlib.Path(os.environ["GITHUB_STEP_SUMMARY"]).open("a",encoding="utf-8") as f:
            f.write("### SportAPI.ai football connection check\n\n\x60\x60\x60json\n"+output+"\n\x60\x60\x60\n")
    return 0 if result["status"]=="ok" else 1

if __name__=="__main__":
    raise SystemExit(main())
