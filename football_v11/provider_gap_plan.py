"""Football V12.3: provider/column gap priorities using canonical daily audit.
No network or writes. A gap is demand for investigation, not proof of recoverability.
"""
import argparse
import datetime as dt
import json
from pathlib import Path
from football_v11 import daily_gate as G

ROOT = Path(__file__).resolve().parents[1]
A = G.A
FOCUS = ("rankA","rankB","priceA","priceX","priceB","pointsA","pointsB",
         "gender","round","score","verifiedFirstHalf","verifiedSecondHalf")
def plan(rows, forms, day, now):
    audit = G.report(rows,forms,day,now)
    tasks = []
    for column in FOCUS:
        c = audit["columns"].get(column)
        if not c or not c["eligible"]:
            continue
        gap = c["missingToTarget"]
        providers = []
        for provider, group in audit["byFixtureProvider"].items():
            v = group["columns"].get(column)
            if v and v["missing"]:
                providers.append(dict(provider=provider,eligible=v["eligible"],
                    available=v["available"],missing=v["missing"],
                    coveragePct=v["coveragePct"]))
        providers.sort(key=lambda v:(-v["missing"],v["provider"]))
        if sum(v["missing"] for v in providers) != c["missing"]:
            raise ValueError("Provider counts mismatch: "+column)
        remaining = gap
        for v in providers:
            v["reviewPriorityCells"] = min(remaining,v["missing"])
            remaining -= v["reviewPriorityCells"]
        if remaining:
            raise ValueError("Target gap exceeds missing cells")
        tasks.append(dict(column=column,eligible=c["eligible"],available=c["available"],
            coveragePct=c["coveragePct"],targetPct=c["targetPct"],
            missingToTarget=gap,providers=providers))
    tasks.sort(key=lambda c:(-c["missingToTarget"],FOCUS.index(c["column"])))
    return dict(date=day,checkedAt=now.isoformat(),evaluatedRows=audit["evaluatedRows"],
        excluded=audit["excluded"],gate=audit["gate"],columns=tasks,
        unmeasuredFocus=[k for k in FOCUS if k not in audit["columns"]],
        networkRequests=0,canonicalWrites=0,
        policy="Investigate retained exact fixture evidence first; require verified provider/team/league/season/time binding. Never assume missing standings are applicable or infer missing prices. Do not treat allocated cells as recovered.")

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--date",type=dt.date.fromisoformat)
    a=p.parse_args()
    now=dt.datetime.now(A["TZ"]); day=(a.date or now.date()).isoformat()
    board=A["read"](ROOT/"dist/sports-daily/football"/(day+".json.gz"))
    if board.get("sport")!="football" or board.get("date")!=day:
        raise ValueError("Board identity mismatch")
    fp=ROOT/"dist/sports-detail/football/form"/(day+".json.gz")
    forms=A["read"](fp).get("matches",{}) if fp.exists() else {}
    result=plan(board["matches"],forms,day,now)
    result["sourceAttemptedAt"]=board.get("attemptedAt")
    print(json.dumps(result,ensure_ascii=False,indent=2))

if __name__=="__main__":
    main()
