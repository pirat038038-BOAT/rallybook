"""Preserve completed fixtures from the last report without inventing live data."""
from pathlib import Path
import json

FINAL = {"finished", "awarded", "cancelled"}
PUBLIC_FIELDS = ("id","source","discipline","gender","age_group","country","league_id",
    "league_name","division","season","home_id","away_id","home_name","away_name",
    "status","start_at","updated_at","best_of","neutral","home_sets","away_sets",
    "sets","round","pool","current_set","duration_s")

def public_fixture(row):
    return {k:row[k] for k in PUBLIC_FIELDS if k in row}

def previous_fixtures(path):
    p=Path(path)
    if not p.exists(): return []
    report=json.loads(p.read_text(encoding="utf-8"))
    if report.get("schema_version") != 1:
        raise ValueError("Unsupported previous report")
    dates=report.get("calendar") or {report["local_date"]:report["daily"]}
    return [m for day in dates.values() for groups in day.values()
            for group in groups for m in group["matches"]]

def merge_history(previous, current):
    """Current feed is authoritative for returned IDs; only absent final rows persist."""
    rows={m["id"]:public_fixture(m) for m in previous if m.get("status") in FINAL}
    for m in current:
        rows[m["id"]]=public_fixture(m)
    return list(rows.values())
