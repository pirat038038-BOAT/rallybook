"""One-call development probe for TheSportsDB V1 shared free key.
No retries, no provider payload retention, no production imports.
"""
import datetime as dt
import json
import os
import re
import sys
from urllib.parse import urlencode
from urllib.request import Request, build_opener, HTTPRedirectHandler
from urllib.error import HTTPError

class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None

def build_url(key, day):
    if key != "123":
        raise ValueError("free_key_required")
    parsed = dt.date.fromisoformat(day)
    if parsed.isoformat() != day:
        raise ValueError("invalid_date")
    return "https://www.thesportsdb.com/api/v1/json/123/eventsday.php?" + urlencode({"d": day, "s": "Basketball"})

def positive_id(value):
    return isinstance(value, str) and bool(re.fullmatch(r"[1-9][0-9]{0,17}", value))

def score(value):
    if type(value) is int and 0 <= value < 10000:
        return value
    if isinstance(value, str) and re.fullmatch(r"[0-9]{1,4}", value):
        return int(value)
    return None

def inspect(payload, day):
    if not isinstance(payload, dict) or "events" not in payload:
        return {"status": "invalid_schema"}
    rows = payload["events"]
    if rows is None or rows == []:
        return {"status": "empty_or_unavailable"}
    if not isinstance(rows, list):
        return {"status": "invalid_schema"}
    ids = set()
    valid = []
    for row in rows:
        if not isinstance(row, dict) or row.get("strSport") != "Basketball" or row.get("dateEvent") != day:
            continue
        event, league = row.get("idEvent"), row.get("idLeague")
        if not positive_id(event) or not positive_id(league):
            continue
        if not all(isinstance(row.get(k), str) and row[k].strip() for k in ("strHomeTeam", "strAwayTeam", "strLeague")):
            continue
        if row["strHomeTeam"].strip().casefold() == row["strAwayTeam"].strip().casefold():
            continue
        ids.add(event)
        valid.append(row)
    # Duplicate identities are excluded in their entirety.
    counts = {}
    for row in valid:
        eid = row["idEvent"]
        counts[eid] = counts.get(eid, 0) + 1
    unique = [r for r in valid if counts[r["idEvent"]] == 1]
    if not unique:
        return {"status": "no_verified_fixture_schema"}
    final = False
    for row in unique:
        status = str(row.get("strStatus") or "").strip().casefold()
        a, b = score(row.get("intHomeScore")), score(row.get("intAwayScore"))
        if status in {"match finished", "finished", "ft", "after overtime", "aot"} and a is not None and b is not None and a != b:
            final = True
    # Emit capability flags only; no provider-derived IDs, scores, names or counts.
    return {"status": "schema_verified", "fixture_fields": True, "final_score_fields": final}

def run(key, day, fetch=None):
    if key != "123":
        return {"status": "missing_or_non_test_key"}
    url = build_url(key, day)
    def request(url):
        req = Request(url, headers={"Accept": "application/json", "User-Agent": "Rallybook-development-check/1.0"})
        with build_opener(NoRedirect()).open(req, timeout=20) as response:
            raw = response.read(2000001)
        if len(raw) > 2000000:
            raise ValueError("oversized")
        return json.loads(raw)
    try:
        return inspect((fetch or request)(url), day)
    except HTTPError as exc:
        return {"status": {401: "unauthorized", 403: "forbidden", 429: "rate_limited"}.get(exc.code, "http_error")}
    except (OSError, ValueError):
        return {"status": "connection_or_response_error"}

def self_test():
    day = "2026-12-07"
    row = {"idEvent": "1", "idLeague": "2", "strSport": "Basketball", "dateEvent": day,
           "strHomeTeam": "A", "strAwayTeam": "B", "strLeague": "Example",
           "strStatus": "Match Finished", "intHomeScore": "90", "intAwayScore": "80"}
    assert inspect({"events": [row]}, day) == {"status": "schema_verified", "fixture_fields": True, "final_score_fields": True}
    assert inspect({"events": [row, row]}, day)["status"] == "no_verified_fixture_schema"
    assert inspect({"events": [dict(row, strSport="Soccer")]}, day)["status"] == "no_verified_fixture_schema"
    assert inspect({"events": [dict(row, dateEvent="2026-12-06")]}, day)["status"] == "no_verified_fixture_schema"
    assert not inspect({"events": [dict(row, strStatus="Not Started")]}, day)["final_score_fields"]
    assert not inspect({"events": [dict(row, intAwayScore=None)]}, day)["final_score_fields"]
    assert inspect({"events": None}, day)["status"] == "empty_or_unavailable"
    assert inspect({"error": "x"}, day)["status"] == "invalid_schema"
    calls = []
    def fake(url):
        calls.append(url)
        return {"events": [row]}
    assert run("wrong", day, fake)["status"] == "missing_or_non_test_key"
    assert not calls
    assert run("123", day, fake)["status"] == "schema_verified"
    assert calls == ["https://www.thesportsdb.com/api/v1/json/123/eventsday.php?d=2026-12-07&s=Basketball"]
    print("PASS: bounded free test, exact sport/date, duplicate exclusion, final-score validation, no requests in CI")

if __name__ == "__main__":
    if sys.argv[1:] == ["--self-test"]:
        self_test()
    else:
        day = (dt.datetime.now(dt.timezone.utc).date() - dt.timedelta(days=1)).isoformat()
        result = run(os.environ.get("THESPORTSDB_API_KEY", ""), day)
        print(json.dumps(result))
        if result["status"] not in {"schema_verified", "empty_or_unavailable"}:
            raise SystemExit(1)
