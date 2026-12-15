"""Football V11.6: read-only daily coverage gate using canonical audit rules."""
import argparse
import datetime as dt
import json
import pathlib
import runpy

ROOT = pathlib.Path(__file__).resolve().parents[1]
A = runpy.run_path(str(ROOT / "scripts/football-v913-column-audit.py"))

def target(column):
    if column in ("date", "time", "country", "competition", "a", "b", "status", "source"):
        return 100
    if column in ("score", "winner"):
        return 99
    if column in ("verifiedFirstHalf", "verifiedSecondHalf"):
        return 95
    return 90

def report(rows, forms, day, now):
    result = A["measure"](rows, forms, day, now)
    gaps = []
    for column, c in result["columns"].items():
        n, available = c["eligible"], c["available"]
        goal = target(column)
        required = (n * goal + 99) // 100
        c.update(targetPct=goal, missingToTarget=max(0, required-available),
                 meetsTarget=(available >= required) if n else None)
        if available < required:
            gaps.append(dict(column=column, **c))
    gaps.sort(key=lambda g: (-g["missingToTarget"], g["column"]))
    expected = ("date","time","country","competition","a","b","status","source",
                "rankA","rankB","priceA","priceB","priceX","score",
                "verifiedFirstHalf","verifiedSecondHalf")
    result["notEvaluated"] = [k for k in expected if k not in result["columns"]]
    result["priorityGaps"] = gaps
    result["gate"] = ("no_data" if not result["evaluatedRows"] else
                      "below_target" if gaps else "review_exclusions" if result["excluded"] else
                      "measured_targets_met")
    result["apiRequests"] = 0
    return result

def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--date", default=dt.datetime.now(A["TZ"]).date().isoformat())
    p.add_argument("--strict", action="store_true")
    args = p.parse_args()
    day = dt.date.fromisoformat(args.date).isoformat()
    board = A["read"](ROOT / "dist/sports-daily/football" / (day+".json.gz"))
    if board.get("date") != day or board.get("sport") != "football":
        raise ValueError("Board identity mismatch")
    path = ROOT / "dist/sports-detail/football/form" / (day+".json.gz")
    forms = A["read"](path).get("matches", {}) if path.exists() else {}
    result = report(board["matches"], forms, day, dt.datetime.now(A["TZ"]))
    result["formFilePresent"] = path.exists()
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return int(args.strict and result["gate"] != "measured_targets_met")

if __name__ == "__main__":
    raise SystemExit(main())
