"""Audit daily football columns across a bounded date window; no provider calls."""
import argparse
import datetime as dt
import json
from football_v11 import daily_gate as G

def scan(start, end, root=G.ROOT, now=None):
    if end < start or (end-start).days >= 38:
        raise ValueError("Expected 1–38 calendar days")
    now = now or dt.datetime.now(G.A["TZ"])
    days = []
    totals = {}
    for offset in range((end-start).days+1):
        day = (start+dt.timedelta(days=offset)).isoformat()
        path = root / "dist/sports-daily/football" / (day+".json.gz")
        form = root / "dist/sports-detail/football/form" / (day+".json.gz")
        try:
            if not path.exists():
                days.append({"date":day,"gate":"missing_board"})
                continue
            board = G.A["read"](path)
            if board.get("date") != day or board.get("sport") != "football":
                raise ValueError("Board identity mismatch")
            forms = G.A["read"](form).get("matches",{}) if form.exists() else {}
            result = G.report(board["matches"],forms,day,now)
            result["formFilePresent"] = form.exists()
            days.append(result)
            for field, cell in result["columns"].items():
                t = totals.setdefault(field,{"eligible":0,"available":0})
                for key in ("eligible","available"):
                    t[key] += cell[key]
        except (OSError, ValueError, KeyError, TypeError, AttributeError, EOFError) as exc:
            days.append({"date":day,"gate":"read_error","error":str(exc)})
    for field,t in totals.items():
        n,a = t["eligible"],t["available"]
        goal = G.target(field)
        t.update(targetPct=goal, coveragePct=round(100*a/n,2) if n else None,
                 missing=n-a, missingToTarget=max(0,(n*goal+99)//100-a))
    return {"start":start.isoformat(),"end":end.isoformat(),"checkedAt":now.isoformat(),
            "days":days,"columns":totals,"apiRequests":0,"boardsWritten":0,
            "allDaysPass":all(d["gate"]=="measured_targets_met" and not d.get("notEvaluated") for d in days)}

def main():
    p = argparse.ArgumentParser(description=__doc__)
    today = dt.datetime.now(G.A["TZ"]).date()
    p.add_argument("--start",type=dt.date.fromisoformat,default=today-dt.timedelta(days=7))
    p.add_argument("--end",type=dt.date.fromisoformat,default=today+dt.timedelta(days=30))
    p.add_argument("--strict",action="store_true")
    a = p.parse_args()
    result = scan(a.start,a.end)
    print(json.dumps(result,ensure_ascii=False,indent=2))
    return int(a.strict and not result["allDaysPass"])

if __name__ == "__main__":
    raise SystemExit(main())
