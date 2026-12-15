"""Independent read-only tennis freshness watchdog (Python 3.9+).

Run outside GitHub Actions. No token, sports API, data writes or dispatch.
Exit 0: fresh; 2: stale or invalid evidence; 3: endpoint unavailable.
Optional JSONL log is local to the machine executing this script.
"""
import argparse
import datetime as dt
import json
from pathlib import Path
import sys
import urllib.request
import urllib.error

ORIGIN = "https://rallybook-wta-th.primebead25.chatgpt.site"
UTC = dt.timezone.utc
# Thailand uses UTC+07:00 without DST; avoids a tzdata dependency on Windows.
BANGKOK = dt.timezone(dt.timedelta(hours=7), "Asia/Bangkok")
LIMIT = dt.timedelta(minutes=60)
MAX_BYTES = 4 * 1024 * 1024

def timestamp(value):
    if not isinstance(value, str):
        return None
    try:
        parsed = dt.datetime.fromisoformat(value.replace("Z", "+00:00"))
        return parsed if parsed.tzinfo is not None else None
    except (ValueError, OverflowError):
        return None

def audit(index, now):
    today = now.astimezone(BANGKOK).date().isoformat()
    index = index if isinstance(index, dict) else {}
    observed = timestamp(index.get("lastSuccessAt"))
    dates = index.get("dates")
    row = dates.get(today) if isinstance(dates, dict) else None
    row = row if isinstance(row, dict) else {}
    count, priced = row.get("matches"), row.get("priced")
    valid_count = type(count) is int and count > 0
    valid_priced = valid_count and type(priced) is int and 0 <= priced <= count
    issues = []
    if observed is None or observed > now:
        issues.append("invalid_source_timestamp")
    else:
        if observed.astimezone(BANGKOK).date().isoformat() != today or index.get("verifiedThrough") != today:
            issues.append("current_bangkok_day_not_verified")
        if now - observed > LIMIT:
            issues.append("source_older_than_60_minutes")
    if not valid_count:
        issues.append("no_verified_today_fixtures")
    return {"checkedAt": now.isoformat(), "site": ORIGIN, "date": today,
            "status": "attention" if issues else "fresh", "problems": issues,
            "sourceUpdatedAt": index.get("lastSuccessAt") if observed else None,
            "ageMinutes": round((now-observed).total_seconds()/60, 2) if observed and observed <= now else None,
            "fixtureCount": count if valid_count else None,
            "pricedCount": priced if valid_priced else None,
            "coveragePct": round(100*priced/count, 2) if valid_priced else None}

class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None

def collect():
    url = ORIGIN + "/api/data/daily/index.json?external_verify=" + str(int(dt.datetime.now(UTC).timestamp()))
    request = urllib.request.Request(url, headers={"Accept": "application/json", "Cache-Control": "no-cache"})
    opener = urllib.request.build_opener(NoRedirect())
    with opener.open(request, timeout=25) as response:
        raw = response.read(MAX_BYTES+1)
        if len(raw)>MAX_BYTES:
            raise ValueError("public index exceeded size limit")
        return json.loads(raw)

def self_test():
    now = dt.datetime.fromisoformat("2026-12-15T09:00:00+07:00")
    idx = {"lastSuccessAt":"2026-12-15T08:00:00+07:00","verifiedThrough":"2026-12-15",
           "dates":{"2026-12-15":{"matches":340,"priced":285}}}
    assert audit(idx,now)["status"] == "fresh"
    assert audit(idx,now)["coveragePct"] == 83.82
    assert audit(idx,now+dt.timedelta(seconds=1))["status"] == "attention"
    assert audit(dict(idx,lastSuccessAt="2026-12-15T09:01:00+07:00"),now)["status"] == "attention"
    assert audit(dict(idx,lastSuccessAt="2026-12-15T08:00:00"),now)["status"] == "attention"
    assert audit(dict(idx,lastSuccessAt=None,updatedAt=idx["lastSuccessAt"]),now)["status"] == "attention"
    assert audit(dict(idx,verifiedThrough="2026-12-14"),now)["status"] == "attention"
    assert audit(dict(idx,dates={"2026-12-15":{"matches":True,"priced":1}}),now)["status"] == "attention"
    assert audit(dict(idx,dates={"2026-12-15":{"matches":5,"priced":6}}),now)["coveragePct"] is None
    assert audit(None,now)["status"] == "attention"
    midnight=dt.datetime.fromisoformat("2026-12-16T00:05:00+07:00")
    assert "current_bangkok_day_not_verified" in audit(dict(idx,lastSuccessAt="2026-12-15T23:55:00+07:00"),midnight)["problems"]
    print("PASS: external watchdog time boundary, Bangkok rollover, invalid evidence and coverage")
    return 0

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--self-test",action="store_true")
    parser.add_argument("--log",type=Path,help="Append JSON result to a local file")
    args=parser.parse_args()
    if args.self_test:
        return self_test()
    try:
        report=audit(collect(),dt.datetime.now(UTC))
        code=0 if report["status"]=="fresh" else 2
    except (OSError,ValueError,UnicodeError,urllib.error.URLError) as exc:
        report={"checkedAt":dt.datetime.now(UTC).isoformat(),"site":ORIGIN,
                "status":"unavailable","problems":["public_index_unreachable_or_invalid"],
                "error":type(exc).__name__}
        code=3
    line=json.dumps(report,ensure_ascii=False)
    print(line)
    if args.log:
        try:
            with args.log.open("a",encoding="utf-8") as handle:
                handle.write(line+"\n")
        except OSError as exc:
            print("Local log unavailable: "+type(exc).__name__,file=sys.stderr)
            return 3
    return code

if __name__=="__main__":
    sys.exit(main())
