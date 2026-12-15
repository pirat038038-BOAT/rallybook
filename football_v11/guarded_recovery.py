"""Football V12.6: guarded retained recovery for one daily board.
Default dry-run. Explicit --apply writes one verified board through the existing
snapshot-change guard. Never calls a provider or fabricates observations.
"""
import argparse
from copy import deepcopy
import datetime as dt
import json
from pathlib import Path
import runpy
from football_v11 import recovery_preview as P

R, V, ROOT = P.R, P.V, P.ROOT

def prepare(before, after, now, archives=()):
    if len(after) != 1 or set(before) != set(after):
        raise ValueError("One matching before/target day required")
    plan, stats = R["recover"](before, after, now, archives)
    simulated = deepcopy(after)
    changed_existing = []
    for day, board in simulated.items():
        for i, row in enumerate(board["matches"]):
            mid = row.get("id") if isinstance(row,dict) else None
            if mid not in plan:
                continue
            patch_day, patch = plan[mid]
            if patch_day != day:
                raise ValueError("Recovery date mismatch")
            old_cells = V["cell_values"](row, now)[0]
            new_cells = V["cell_values"](patch, now)[0]
            for field, value in old_cells.items():
                if value is not None and new_cells.get(field) != value:
                    changed_existing.append({"id":mid,"field":field})
            board["matches"][i] = patch
    comparison = V["verified_cells"](after, simulated, now, plan, stats["rejectedCandidates"])
    safe = (not changed_existing and not comparison["structuralIssues"]
            and not comparison["previouslyAvailableNowMissing"]
            and comparison["verifiedRecoveredCells"] == stats["verifiedRecoveredCells"]
            and comparison["verifiedRecoveredCells"] > 0)
    report = dict(recovery=stats,projectedComparison=comparison,
        changedExistingCells=changed_existing, status="verified_candidate" if plan and safe else
        "manual_review_required" if plan else "no_candidates",
        candidateMatchIds=sorted(map(str,plan)),networkRequests=0,canonicalBoardsWritten=0)
    return plan, simulated, report

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--before-root",required=True,type=Path)
    p.add_argument("--target-root",type=Path,default=ROOT)
    p.add_argument("--archive-root",action="append",type=Path,default=[])
    p.add_argument("--date",required=True,type=dt.date.fromisoformat)
    p.add_argument("--apply",action="store_true")
    a=p.parse_args()
    if a.before_root.resolve()==a.target_root.resolve():
        p.error("Before snapshot must be separate from target")
    day=a.date.isoformat()
    capture=runpy.run_path(str(ROOT/"scripts/football-v10102-data-loss-audit.py"))["capture"]
    before,after=(capture([day],root) for root in (a.before_root,a.target_root))
    now=dt.datetime.now(dt.timezone.utc)
    plan, simulated, report=prepare(before,after,now,[capture([day],root) for root in a.archive_root])
    report.update(date=day,checkedAt=now.isoformat(),mode="apply" if a.apply else "dry_run")
    if a.apply and report["status"]=="verified_candidate":
        R["write_plan"](a.target_root,after,plan)
        report["canonicalBoardsWritten"]=1
        persisted=capture([day],a.target_root)
        report["readbackMatchesProjection"]=persisted==simulated
        report["actualComparison"]=V["verified_cells"](after,persisted,now,plan,report["recovery"]["rejectedCandidates"])
        report["status"]="applied_verified" if report["readbackMatchesProjection"] else "readback_mismatch"
    print(json.dumps(report,ensure_ascii=False,indent=2))
    return int(report["status"] in ("manual_review_required","readback_mismatch"))

if __name__=="__main__":
    raise SystemExit(main())
