"""Football V11.7: preview archive recovery and verify same-cohort gains.
Read-only: never writes canonical boards or calls external providers.
"""
import argparse
from copy import deepcopy
import datetime as dt
import json
from pathlib import Path
import runpy

ROOT = Path(__file__).resolve().parents[1]
R = runpy.run_path(str(ROOT / "scripts/football-v101091-auto-recovery.py"))
V = runpy.run_path(str(ROOT / "scripts/football-v101093-recovery-verification.py"))

def preview(before, after, now, archives=()):
    plan, recovery = R["recover"](before, after, now, archives)
    simulated = deepcopy(after)
    for day, board in simulated.items():
        board["matches"] = [
            plan[row["id"]][1] if isinstance(row, dict)
            and row.get("id") in plan and plan[row["id"]][0] == day else row
            for row in board["matches"]]
    comparison = V["verified_cells"](after, simulated, now, plan,
                                     recovery["rejectedCandidates"])
    baseline = V["verified_cells"](before, after, now)
    safe = (not comparison["previouslyAvailableNowMissing"]
            and not comparison["structuralIssues"]
            and comparison["verifiedRecoveredCells"] == recovery["verifiedRecoveredCells"])
    return {"mode": "dry_run", "canonicalBoardsWritten": 0, "networkRequests": 0,
            "recovery": recovery, "refreshComparison": baseline,
            "projectedRecoveryComparison": comparison,
            "reviewStatus": "no_candidates" if not plan else
                            "candidate_verified" if safe else "manual_review_required",
            "candidateMatchIds": sorted(map(str, plan)),
            "note": "Projected coverage only; no archive changes applied."}

def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--before-root", required=True, type=Path)
    p.add_argument("--target-root", type=Path, default=ROOT)
    p.add_argument("--archive-root", action="append", type=Path, default=[])
    p.add_argument("--date", required=True, action="append", type=dt.date.fromisoformat)
    a = p.parse_args()
    days = sorted({d.isoformat() for d in a.date})
    capture = runpy.run_path(str(ROOT / "scripts/football-v10102-data-loss-audit.py"))["capture"]
    print(json.dumps(preview(capture(days,a.before_root),capture(days,a.target_root),
          dt.datetime.now(dt.timezone.utc),[capture(days,p) for p in a.archive_root]),
          ensure_ascii=False,indent=2))

if __name__ == "__main__":
    main()
