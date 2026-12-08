"""Offline persistent gap queue; absent fixtures never imply resolution.
Run with a fixture JSON array and a private queue JSON path.
Single writer only. Does not fetch APIs or modify fixtures.
"""
import argparse
import collections
import datetime as dt
import json
import os
import runpy
import tempfile
from pathlib import Path

audit = runpy.run_path(str(Path(__file__).with_name("football-gap-audit.py")))["audit"]
rules = runpy.run_path(str(Path(__file__).with_name("football-daily-field-recovery.py")))

def verified_observations(rows, reports, now):
    """Only an unambiguously successful source board can update the queue."""
    usable=collections.defaultdict(list)
    for report in reports:
        if isinstance(report,dict):
            usable[(report.get("provider"),report.get("date"))].append(report)
    selected=[]
    for row in rows:
        if not isinstance(row,dict) or row.get("retainedObservation") or row.get("sourceConflicts"):continue
        when=rules["instant"](row.get("checkedAt"))
        if not when or not dt.timedelta(0)<=now-when<=dt.timedelta(hours=1):continue
        reports_for_row=usable[(row.get("provider"),row.get("date"))]
        if row.get("provider")=="AiScore" and not reports_for_row:
            reports_for_row=usable[("AiScore",None)]
        if not reports_for_row or any(r.get("status")!="ok" or r.get("retainedObservation") or r.get("errors") or r.get("error") for r in reports_for_row):continue
        selected.append(row)
    return selected

def reconcile(rows, previous, now):
    report = audit(rows)
    if previous.get("schema") != 1 or not isinstance(previous.get("items"), dict):
        raise ValueError("Invalid recovery queue schema")
    items = {k: dict(v) for k, v in previous["items"].items()}
    counts = collections.Counter(r.get("id") for r in rows
        if isinstance(r, dict) and isinstance(r.get("id"), str))
    gaps = {g["id"]: g for g in report["gaps"]}
    resolved = 0
    for row in rows:
        if not isinstance(row, dict):
            continue
        ident = row.get("id")
        if not isinstance(ident, str) or counts[ident] != 1:
            continue
        if not rules["eligible"](row) or rules["pending_espn_fixture"](row):
            continue
        old = items.get(ident)
        signature = [row["provider"], row["date"], row["start"],
                     row["competition"], row["a"], row["b"]]
        if old and old["signature"] != signature:
            # Changed identity requires manual review, never silently resolve.
            items[ident]["identityConflict"] = True
            continue
        if old and old.get("identityConflict"):
            continue
        if ident not in gaps:
            if ident in items:
                del items[ident]
                resolved += 1
            continue
        items[ident] = dict(gaps[ident], signature=signature,
                            firstSeen=old["firstSeen"] if old else now,
                            lastSeen=now,
                            observations=(old["observations"] if old else 0)+1)
    return {"schema": 1, "checkedAt": now, "items": items,
            "summary": {"open": len(items), "resolvedThisRun": resolved,
                        "identityConflicts": sum(bool(v.get("identityConflict"))
                                                 for v in items.values())}}

def save_atomic(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = None
    try:
        with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8",
                dir=path.parent, delete=False) as handle:
            tmp = Path(handle.name)
            json.dump(value, handle, ensure_ascii=False, indent=2, sort_keys=True)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(tmp, path)
    finally:
        if tmp is not None:
            tmp.unlink(missing_ok=True)

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("fixtures", type=Path)
    parser.add_argument("queue", type=Path)
    args = parser.parse_args()
    if args.fixtures.resolve() == args.queue.resolve():
        parser.error("Queue must not overwrite fixtures")
    rows = json.loads(args.fixtures.read_text(encoding="utf-8"))
    previous = (json.loads(args.queue.read_text(encoding="utf-8"))
                if args.queue.exists() else {"schema": 1, "items": {}})
    result = reconcile(rows, previous, dt.datetime.now(dt.timezone.utc).isoformat())
    save_atomic(args.queue, result)
    print(json.dumps(result["summary"]))

if __name__ == "__main__":
    main()
