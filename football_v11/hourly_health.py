"""Football V11.9: read-only hourly health report (Bangkok day).
Measures stored observations, not provider uptime or live site availability.
"""
import argparse
from collections import Counter
import datetime as dt
import json
from pathlib import Path
import runpy

ROOT = Path(__file__).resolve().parents[1]
G = runpy.run_path(str(ROOT / "football_v11/daily_gate.py"))
A = G["A"]

def monitor(board, forms, day, now):
    if now.utcoffset() is None:
        raise ValueError("Timezone required")
    if board.get("sport") != "football" or board.get("date") != day:
        raise ValueError("Board identity mismatch")
    rows = board["matches"]
    quality = G["report"](rows, forms, day, now)
    ids = Counter(r["id"] for r in rows if isinstance(r,dict) and A["text"](r.get("id")))
    freshness = Counter()
    by_league = {}
    for row in rows:
        if (not isinstance(row,dict) or not A["text"](row.get("id"))
                or ids[row["id"]] != 1 or row.get("date") != day
                or row.get("supplemental") or row.get("sourceConflicts")):
            continue
        if row.get("status") not in ("scheduled","live"):
            continue
        kick = A["stamp"](row.get("start"))
        at = A["stamp"](row.get("checkedAt"))
        if not kick or row.get("kickoffConfirmed") is False:
            state = "kickoff_unverified"
        elif row["status"] == "scheduled" and kick <= now or row["status"] == "live" and kick > now:
            state = "status_time_mismatch"
        elif not at or at > now:
            state = "timestamp_missing_or_future"
        elif now-at > dt.timedelta(hours=1):
            state = "stale"
        else:
            state = "fresh"
        freshness[state] += 1
        scope = tuple(str(row.get(k) or "unknown") for k in ("country","competition","gender"))
        by_league.setdefault(scope,Counter())[state] += 1
    attempt = A["stamp"](board.get("attemptedAt"))
    attempt_state = ("missing_or_future" if not attempt or attempt > now else
                     "stale" if now-attempt > dt.timedelta(hours=1) else "recent")
    active = sum(freshness.values())
    alerts = []
    if attempt_state != "recent": alerts.append("board_attempt_"+attempt_state)
    if not quality["evaluatedRows"]: alerts.append("no_evaluable_fixtures")
    if quality["excluded"]: alerts.append("excluded_rows")
    if quality["priorityGaps"]: alerts.append("coverage_below_target")
    if active != freshness["fresh"]: alerts.append("active_fixture_review")
    return dict(date=day,checkedAt=now.isoformat(),attemptState=attempt_state,
                activeFixtures=active,freshness=dict(freshness),
                activeFreshPct=round(100*freshness["fresh"]/active,2) if active else None,
                leagues=[dict(country=k[0],league=k[1],gender=k[2],freshness=dict(v))
                         for k,v in sorted(by_league.items())],
                quality=quality,alerts=alerts,networkRequests=0,canonicalWrites=0)

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--date",type=dt.date.fromisoformat)
    p.add_argument("--strict",action="store_true")
    a=p.parse_args()
    now=dt.datetime.now(A["TZ"])
    day=(a.date or now.date()).isoformat()
    path=ROOT/"dist/sports-daily/football"/(day+".json.gz")
    if not path.exists():
        result=dict(date=day,checkedAt=now.isoformat(),alerts=["archive_missing"],
                    networkRequests=0,canonicalWrites=0)
    else:
        form=ROOT/"dist/sports-detail/football/form"/(day+".json.gz")
        result=monitor(A["read"](path),A["read"](form).get("matches",{}) if form.exists() else {},day,now)
    print(json.dumps(result,ensure_ascii=False,indent=2))
    return int(a.strict and bool(result["alerts"]))

if __name__=="__main__":
    raise SystemExit(main())
