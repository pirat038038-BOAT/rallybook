"""Audit football metadata gaps from an explicit JSON fixture array, offline."""
import argparse
import collections
import datetime as dt
import json
import runpy
from pathlib import Path

rules = runpy.run_path(str(Path(__file__).with_name("football-daily-field-recovery.py")))

def audit(rows):
    if not isinstance(rows, list):
        raise ValueError("Expected a JSON fixture array")
    seen = set()
    duplicates = 0
    invalid = 0
    pending = 0
    excluded = 0
    gaps = []
    totals = collections.Counter()
    missing = collections.Counter()
    for row in rows:
        if not isinstance(row, dict):
            invalid += 1
            continue
        ident = row.get("id")
        if not isinstance(ident, str) or "-football-" not in ident:
            excluded += 1
            continue
        if ident in seen:
            duplicates += 1
            continue
        seen.add(ident)
        if rules["pending_espn_fixture"](row):
            pending += 1
            continue
        if not rules["eligible"](row):
            invalid += 1
            continue
        provider = row["provider"]
        totals[provider] += 1
        fields = [field for field in rules["FIELDS"]
                  if not rules["field_value"](row, field)]
        if fields:
            missing[provider] += 1
            gaps.append({"id": ident, "provider": provider,
                         "date": row.get("date"), "fields": fields})
    return {"checkedAt": dt.datetime.now(dt.timezone.utc).isoformat(),
            "inputRows": len(rows), "eligibleRows": sum(totals.values()),
            "duplicateRows": duplicates, "invalidRows": invalid,
            "pendingRows": pending, "excludedRows": excluded,
            "providers": {p: {"eligible": n, "withGaps": missing[p]}
                          for p, n in sorted(totals.items())},
            "gaps": sorted(gaps, key=lambda g: g["id"])}

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("fixtures", type=Path)
    args = parser.parse_args()
    print(json.dumps(audit(json.loads(args.fixtures.read_text(encoding="utf-8"))),
                     ensure_ascii=False, indent=2))

if __name__ == "__main__":
    main()
