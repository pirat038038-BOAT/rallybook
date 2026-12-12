"""V4.1 local readiness report; no provider calls or database changes."""
import argparse
import json
import sqlite3
from contextlib import closing
from datetime import datetime, timezone, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo
from volleyball_archive_import_v3 import read_archive
from volleyball_archive_readiness import report as archive_readiness
from volleyball_quality_v2 import quality_report
from volleyball_source_integration_v2 import _stamp

def daily_monitor(conn, now):
    clock = _stamp(now)
    zone = ZoneInfo("Asia/Bangkok")
    day = clock.astimezone(zone).date()
    report = quality_report(conn, now, stale_after_minutes=60)
    groups = {}
    for cid, name, country, gender, discipline, start, status in conn.execute(
        """SELECT c.id,c.name,c.country,c.gender,c.discipline,m.start_utc,m.status
        FROM vb2_matches m JOIN vb2_seasons s ON s.id=m.season_id
        JOIN vb2_competitions c ON c.id=s.competition_id"""):
        try:
            dt = _stamp(start).astimezone(zone)
        except (ValueError, TypeError, AttributeError):
            continue
        if dt.date() != day:
            continue
        g = groups.setdefault(cid, {"competition_id":cid,"competition":name,
            "country":country,"gender":gender,"discipline":discipline,
            "matches":0,"statuses":{},"first_start":None,"last_start":None})
        g["matches"] += 1
        g["statuses"][status] = g["statuses"].get(status,0)+1
        stamp = dt.isoformat()
        if g["first_start"] is None or stamp < g["first_start"]:
            g["first_start"] = stamp
        if g["last_start"] is None or stamp > g["last_start"]:
            g["last_start"] = stamp
    sources = report["sources"]
    fresh = sum(s["health_state"]=="fresh" for s in sources)
    return {"version":"4.1","checked_at":clock.isoformat(),"date_bangkok":str(day),
        "daily_matches":sum(g["matches"] for g in groups.values()),
        "competitions":sorted(groups.values(),key=lambda g:(g["first_start"],g["competition_id"])),
        "source_state":"fresh_source_present" if fresh else "no_verified_fresh_source",
        "fresh_sources":fresh,"sources":sources,"local_quality":report["totals"],
        "global_coverage_percent":None,"note":"Stored rows only; zero does not prove no scheduled matches."}


def archive_monitor(folder, now):
    """Read the exact Bangkok-day archive and report freshness without fetching."""
    clock = _stamp(now)
    day = clock.astimezone(ZoneInfo("Asia/Bangkok")).date().isoformat()
    report = {"date": day, "checkedAt": clock.isoformat(), "archiveState": "missing",
              "matches": None, "rowsObservedWithin60Minutes": None, "globalCoveragePercent": None}
    try:
        doc = read_archive(Path(folder) / (day + ".json.gz"))
        if doc.get("date") != day:
            raise ValueError("Incorrect Bangkok day")
        report.update(archive_readiness(doc, now))
    except FileNotFoundError:
        return report
    except (OSError, TypeError, ValueError, EOFError):
        report["archiveState"] = "invalid"
        return report
    fresh = 0
    for row in doc["matches"]:
        if not isinstance(row, dict) or row.get("date") != day or row.get("sourceConflicts") or not row.get("provider"):
            continue
        try:
            elapsed = clock - _stamp(row.get("checkedAt"))
        except (TypeError, ValueError, OverflowError):
            continue
        if timedelta(0) <= elapsed <= timedelta(hours=1):
            fresh += 1
    report.update(archiveState="fresh" if fresh else "stale" if doc["matches"] else "empty",
                  rowsObservedWithin60Minutes=fresh)
    return report

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("database",type=Path,nargs="?")
    parser.add_argument("--archive-root",type=Path)
    parser.add_argument("--require-fresh",action="store_true")
    args=parser.parse_args()
    if bool(args.database) == bool(args.archive_root) or (args.require_fresh and not args.archive_root):
        parser.error("Select either a database or an archive root; --require-fresh is for archive monitoring")
    now = datetime.now(timezone.utc).isoformat()
    if args.archive_root:
        report = archive_monitor(args.archive_root, now)
        print(json.dumps(report,ensure_ascii=False,indent=2))
        if args.require_fresh and report["archiveState"] != "fresh":
            raise SystemExit(1)
        return
    with closing(sqlite3.connect(args.database.resolve().as_uri()+"?mode=ro",uri=True)) as conn:
        print(json.dumps(daily_monitor(conn,now),ensure_ascii=False,indent=2))

if __name__=="__main__":
    main()
