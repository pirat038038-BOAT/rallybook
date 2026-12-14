"""Audit normalized football fixture JSON without inventing missing data.
Usage: python football_v11/coverage.py fixtures.json
Input: JSON array of objects; kickoff is ISO-8601 with timezone.
"""
import json
import sys
from datetime import datetime
from math import isfinite

BASE = ("id", "kickoff", "country", "league", "season", "home_team", "away_team", "status")
ODDS = ("odds_1", "odds_x", "odds_2")
RANKS = ("home_rank", "away_rank")
FINAL = {"finished", "ft", "aet", "pen"}

def valid(row, field):
    value = row.get(field)
    if field == "kickoff":
        try:
            return datetime.fromisoformat(value.replace("Z", "+00:00")).utcoffset() is not None
        except (TypeError, ValueError, AttributeError):
            return False
    if field in ODDS:
        return type(value) in (int, float) and isfinite(value) and value > 1
    if field in RANKS:
        return type(value) is int and value > 0
    if field in ("home_goals", "away_goals"):
        return type(value) is int and value >= 0
    return value is not None and str(value).strip().lower() not in ("", "null", "none", "n/a", "-")

def audit(rows):
    fields = BASE + RANKS + ODDS + ("home_goals", "away_goals")
    counts = {f: {"valid": 0, "eligible": 0} for f in fields}
    missing = []
    seen = set()
    duplicates = []
    for row in rows:
        if not isinstance(row, dict):
            raise ValueError("Each fixture must be an object")
        key = str(row.get("id", "")).strip()
        if valid(row, "id") and key in seen:
            duplicates.append(key)
            continue
        if valid(row, "id"):
            seen.add(key)
        absent = []
        for f in fields:
            if f in ("home_goals", "away_goals") and str(row.get("status")).lower() not in FINAL:
                continue
            if f in RANKS and row.get("ranking_applicable") is False:
                continue
            counts[f]["eligible"] += 1
            if valid(row, f):
                counts[f]["valid"] += 1
            else:
                absent.append(f)
        if absent:
            missing.append({"id": key or None, "fields": absent})
    for f, c in counts.items():
        c["coverage_pct"] = round(100*c["valid"]/c["eligible"], 2) if c["eligible"] else None
        c["target_pct"] = 99 if f in BASE or f.endswith("_goals") else 95 if f in RANKS else 90
        c["meets_target"] = c["coverage_pct"] >= c["target_pct"] if c["coverage_pct"] is not None else None
    return {"input_rows": len(rows), "duplicates": duplicates, "fields": counts, "missing": missing}

if __name__ == "__main__":
    with open(sys.argv[1], encoding="utf-8") as stream:
        rows = json.load(stream)
    if not isinstance(rows, list):
        raise ValueError("Expected a JSON array")
    print(json.dumps(audit(rows), ensure_ascii=False, indent=2))
