"""Read-only bridge from Rallybook's existing historical rank overlay.
Usage: python football_v11/overlay_report.py dist/sports-detail/football/historical-ranks.json.gz
No new rank inference; the production builder remains authoritative.
"""
import argparse
import gzip
import json

def report(data):
    if data.get("sport") != "football" or data.get("version") != 1:
        raise ValueError("Expected football overlay version 1")
    coverage = data["coverage"]
    metrics = ("rankA", "rankB", "both", "comparableRanks", "preOddsAB", "chartReady")
    def summarize(row):
        total = row["completed"]
        if type(total) is not int or total < 0:
            raise ValueError("Invalid completed count")
        target = (9 * total + 9) // 10
        result = {"completed": total}
        for key in metrics:
            n = row[key]
            if type(n) is not int or not 0 <= n <= total:
                raise ValueError("Invalid count: " + key)
            result[key] = {"count": n, "pct": round(100*n/total, 2) if total else None,
                           "missing_to_90": max(0, target-n)}
        return result
    groups = coverage["groups"]
    for key in ("completed",) + metrics:
        if sum(g[key] for g in groups) != coverage[key]:
            raise ValueError("Group totals mismatch: " + key)
    leagues = [{**{k: g.get(k) for k in ("country", "competition", "gender", "season")},
                **summarize(g)} for g in groups]
    leagues.sort(key=lambda g: (-g["chartReady"]["missing_to_90"], -g["completed"],
                                str(g["competition"])))
    return {"target_pct": 90, "overall": summarize(coverage), "leagues": leagues}

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("overlay")
    args = parser.parse_args()
    opener = gzip.open if args.overlay.endswith(".gz") else open
    with opener(args.overlay, "rt", encoding="utf-8") as f:
        data = json.load(f)
    print(json.dumps(report(data), ensure_ascii=False, indent=2))

if __name__ == "__main__":
    main()
