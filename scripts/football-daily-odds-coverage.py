"""Read-only coverage report for explicitly selected football fixture and quote arrays."""
import argparse
import collections
import datetime as dt
import json
import runpy
from pathlib import Path

freshness = runpy.run_path(str(Path(__file__).with_name("report-odds-freshness.py")))
MARKETS = ("1x2", "doubleChance", "handicap", "totals")

def coverage(fixtures, records, day, now):
    if not isinstance(fixtures, list) or not isinstance(records, list):
        raise ValueError("Expected JSON arrays")
    if now.tzinfo is None:
        raise ValueError("Expected offset-aware timestamp")
    dt.date.fromisoformat(day)
    groups = collections.defaultdict(set)
    candidates = collections.defaultdict(list)
    for r in fixtures:
        if not isinstance(r, dict) or r.get("date") != day:
            continue
        mid = r.get("id")
        if isinstance(mid, str) and "-football-" in mid:
            candidates[mid].append(r)
    for mid, rows in candidates.items():
        if len(rows) != 1 or rows[0].get("sourceConflicts"):
            continue
        r = rows[0]
        if r.get("status") in ("cancelled", "canceled", "postponed", "abandoned"):
            continue
        key = (str(r.get("country") or "Unknown"), str(r.get("competition") or "Unknown"))
        groups[key].add(mid)
    ids = set().union(*groups.values())
    def measure(scope):
        result = freshness["summarize"](records, scope, now)
        return {"fixtureRows": len(scope), "markets": {m: result[m] for m in MARKETS}}
    return {"date": day, "checkedAt": now.isoformat(), "apiRequests": 0,
            "basis": "Unique supplied football source IDs, not verified global or canonical fixture coverage",
            "excludedFixtureIds": len(candidates)-len(ids),
            "overall": measure(ids),
            "competitions": [{"country": k[0], "competition": k[1], **measure(v)}
                             for k,v in sorted(groups.items())]}

def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("fixtures", type=Path)
    p.add_argument("quotes", type=Path)
    p.add_argument("date")
    a = p.parse_args()
    print(json.dumps(coverage(json.loads(a.fixtures.read_text(encoding="utf-8")),
                              json.loads(a.quotes.read_text(encoding="utf-8")),
                              a.date, dt.datetime.now(dt.timezone.utc)),
                     ensure_ascii=False, indent=2))

if __name__ == "__main__":
    main()
