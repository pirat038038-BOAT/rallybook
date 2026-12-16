"""V6.78: preview historical result recovery over up to 90 retained days.

Run the existing reviewed-ID recovery engine on a disposable SQLite backup.
No provider requests, new fixture creation, automatic bindings, archive edits,
or writes to the original DB. Sequential simulation avoids double-counting
updates that would otherwise appear in independent daily dry runs.
"""
import argparse
from collections import Counter, defaultdict
from datetime import date, datetime, timedelta, timezone
import json
from pathlib import Path
import sqlite3

from volleyball_archive_import_v3 import read_archive
import volleyball_historical_recovery_v6 as engine
from volleyball_source_integration_v2 import _stamp, _source, resolve

MAX_DB_BYTES = 512 * 1024 * 1024
MAX_ROWS = 50000

def days_between(start, end):
    a, b = date.fromisoformat(start), date.fromisoformat(end)
    if a.isoformat() != start or b.isoformat() != end or not 0 <= (b-a).days < 90:
        raise ValueError("Choose 1–90 inclusive ISO dates")
    return [(a+timedelta(days=i)).isoformat() for i in range((b-a).days+1)]

def preview(conn, directory, registry_key, source_id, external_season_id, start, end, *, now):
    clock = _stamp(now)
    days = days_between(start, end)
    if conn.in_transaction:
        raise ValueError("Clean input connection required")
    if conn.execute("PRAGMA page_count").fetchone()[0] * conn.execute("PRAGMA page_size").fetchone()[0] > MAX_DB_BYTES:
        raise ValueError("Database exceeds 512 MiB preview limit")
    directory = Path(directory)
    if not directory.is_dir():
        raise ValueError("Existing archive directory required")
    copy = sqlite3.connect(":memory:")
    try:
        conn.backup(copy)
        copy.execute("PRAGMA foreign_keys=ON")
        _source(copy, source_id)
        eligible = [r for r in engine.mapping(copy)["rows"] if r["key"] == registry_key and r["state"] == "bound"]
        if len(eligible) != 1 or source_id not in {b["sourceId"] for b in eligible[0]["approved_bindings"]}:
            raise PermissionError("Reviewed Priority A league/source required")
        sid = resolve(copy, source_id, "season", external_season_id)
        if sid not in {s["id"] for s in eligible[0]["seasons"]}:
            raise ValueError("Reviewed season mismatch")
        provider = copy.execute("SELECT name FROM vb2_sources WHERE id=?", (source_id,)).fetchone()[0]
        reports, docs, seen = {}, {}, defaultdict(set)
        row_count = 0
        for day in days:
            paths = [p for p in (directory/(day+".json.gz"), directory/(day+".json")) if p.is_file()]
            if not paths:
                reports[day] = {"state":"missing_archive"}
                continue
            if len(paths) != 1:
                reports[day] = {"state":"ambiguous_archive"}
                continue
            try:
                doc = read_archive(paths[0])
                if doc.get("date") != day:
                    raise ValueError("Wrong archive date")
            except (OSError, ValueError, TypeError, EOFError):
                reports[day] = {"state":"invalid_archive"}
                continue
            row_count += len(doc["matches"])
            if row_count > MAX_ROWS:
                raise ValueError("Archive range exceeds 50,000 rows")
            # Keep only exact provider rows; no name-based canonical mapping.
            rows = [r for r in doc["matches"] if isinstance(r, dict) and r.get("provider") == provider]
            docs[day] = {**doc, "matches":rows}
            for row in rows:
                if row.get("status") == "completed" and isinstance(row.get("id"), str) and row["id"].strip():
                    seen[row["id"]].add(day)
        blocked = {key for key, dates in seen.items() if len(dates)>1}
        total = Counter()
        for day, doc in docs.items():
            rows = doc["matches"]
            clean = [r for r in rows if not (isinstance(r.get("id"), str) and r["id"] in blocked)]
            result = engine.recovery(copy, registry_key, source_id, external_season_id,
                {**doc, "matches":clean}, now=clock.isoformat(), dry_run=False)
            counts = dict(result["counts"])
            # "applied" means only simulated on the temporary database.
            counts["simulated_accepted"] = counts.pop("applied", 0)
            counts["excluded_cross_day_id_rows"] = len(rows)-len(clean)
            total.update(counts)
            reports[day] = {"state":"previewed", "provider_rows":len(rows),
                "counts":counts, "review_sample":result["review_sample"]}
        states = Counter(r["state"] for r in reports.values())
        return {"version":"6.78", "dryRun":True, "databaseChanged":False, "writtenBoards":0,
            "asOf":clock.isoformat(), "leagueKey":registry_key, "sourceId":source_id,
            "seasonId":sid, "provider":provider, "startDay":start, "endDay":end,
            "days":{day:reports[day] for day in days}, "dayStates":dict(states),
            "archiveRowsRead":row_count, "crossDayConflictingIds":len(blocked),
            "counts":dict(total),
            "note":"Only reviewed existing Priority A fixture IDs. Simulated accepted includes idempotent results; results_updated_or_planned and sets_added_or_planned are separate. Unbound matches require review. No production writes or full-season coverage claim."}
    finally:
        copy.close()

def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--db", type=Path, required=True)
    p.add_argument("--archives", type=Path, required=True)
    p.add_argument("--league-key", required=True)
    p.add_argument("--source-id", type=int, required=True)
    p.add_argument("--external-season-id", required=True)
    p.add_argument("--start", required=True)
    p.add_argument("--end", required=True)
    p.add_argument("--now", default=datetime.now(timezone.utc).isoformat())
    a = p.parse_args()
    if not a.db.is_file():
        p.error("Existing DB required")
    conn = sqlite3.connect(a.db.resolve().as_uri()+"?mode=ro", uri=True)
    try:
        conn.execute("PRAGMA query_only=ON")
        print(json.dumps(preview(conn, a.archives, a.league_key, a.source_id,
            a.external_season_id, a.start, a.end, now=a.now), ensure_ascii=False, indent=2))
    finally:
        conn.close()

if __name__ == "__main__":
    main()
