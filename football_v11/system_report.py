"""Football V11.10: consolidated read-only diagnostics for retained archives."""
import argparse
import datetime as dt
import json
from pathlib import Path
from football_v11 import hourly_health as H, league_inventory as L, overlay_report as O

ROOT = Path(__file__).resolve().parents[1]

def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--date", type=dt.date.fromisoformat)
    p.add_argument("--days", type=int, default=30)
    p.add_argument("--strict", action="store_true")
    a = p.parse_args()
    if not 1 <= a.days <= 366:
        p.error("days must be 1..366")
    now = dt.datetime.now(H.A["TZ"])
    day = a.date or now.date()
    boards, missing, errors = {}, [], {}
    base = ROOT/"dist/sports-daily/football"
    for i in range(a.days):
        key = (day-dt.timedelta(days=i)).isoformat()
        path = base/(key+".json.gz")
        if not path.exists():
            missing.append(key)
            continue
        try:
            board = H.A["read"](path)
            if board.get("sport") != "football" or board.get("date") != key or not isinstance(board.get("matches"),list):
                raise ValueError("Invalid board identity or matches")
            boards[key] = board
        except (OSError, ValueError, TypeError, AttributeError) as exc:
            errors[key] = str(exc)
    key = day.isoformat()
    result = dict(version="11.10", date=key, checkedAt=now.isoformat(),
                  missingArchiveDays=missing, archiveErrors=errors,
                  networkRequests=0, canonicalWrites=0)
    sections = {}
    def section(name, fn):
        try:
            sections[name] = dict(status="measured", data=fn())
        except (OSError, ValueError, KeyError, TypeError, AttributeError, IndexError) as exc:
            sections[name] = dict(status="unavailable", error=str(exc))
    def daily():
        form = ROOT/"dist/sports-detail/football/form"/(key+".json.gz")
        return H.monitor(boards[key], H.A["read"](form).get("matches",{}) if form.exists() else {}, key, now)
    section("dailyHealth", daily)
    section("leagueInventory", lambda: L.inventory(boards))
    section("historicalCoverage", lambda: O.report(H.A["read"](ROOT/"dist/sports-detail/football/historical-ranks.json.gz")))
    result["sections"] = sections
    result["alerts"] = (["archive_missing"] if missing else []) + (["archive_error"] if errors else [])
    for name, value in sections.items():
        if value["status"] != "measured":
            result["alerts"].append(name+"_unavailable")
    result["alerts"].extend(sections["dailyHealth"].get("data",{}).get("alerts",[]))
    hist = sections["historicalCoverage"].get("data",{}).get("overall",{})
    if hist and any(v.get("missing_to_90",0)>0 for v in hist.values() if isinstance(v,dict)):
        result["alerts"].append("historical_coverage_below_target")
    print(json.dumps(result,ensure_ascii=False,indent=2))
    return int(a.strict and bool(result["alerts"]))

if __name__ == "__main__":
    raise SystemExit(main())
