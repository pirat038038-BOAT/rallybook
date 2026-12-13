"""Measure each applicable column independently; no provider calls."""
import json
from datetime import datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

ROOT=Path(__file__).resolve().parents[1]

def build(report, now):
    generated=datetime.fromisoformat(report["generatedAt"].replace("Z","+00:00"))
    if generated.utcoffset() is None or now.utcoffset() is None:
        raise ValueError("Timezone required")
    age=(now-generated).total_seconds()
    today=now.astimezone(ZoneInfo("Asia/Bangkok")).date()
    days={}
    for offset in range(3):
        day=(today+timedelta(days=offset)).isoformat()
        source=report["dates"].get(day)
        if not source:
            days[day]={"state":"missing_report","columns":{}}
            continue
        columns={}
        for name,c in source["columns"].items():
            n,a=c["applicable"],c["available"]
            if type(n) is not int or type(a) is not int or not 0<=a<=n:
                raise ValueError("Invalid coverage counts")
            needed=max(0,(9*n+9)//10-a)
            columns[name]={"applicable":n,"available":a,"coveragePct":round(100*a/n,2) if n else None,
                "additionalNeeded":needed,"state":"not_applicable" if not n else "below_target" if needed else "target_met",
                "sourceRoutes":c.get("sourceRoutes",[])}
        gaps=[k for k,c in columns.items() if c["state"]=="below_target"]
        state="stale_report" if not 0<=age<=3600 else "below_target" if gaps else "target_met" if any(c["applicable"] for c in columns.values()) else "no_applicable_data"
        days[day]={"state":state,"matches":source["matches"],"columns":columns,
            "priority":sorted(gaps,key=lambda k:(-columns[k]["additionalNeeded"],k))}
    return {"version":"4.12","generatedAt":now.isoformat(),"sourceGeneratedAt":generated.isoformat(),
        "targetPct":90,"days":days,"basis":"Per-column applicable counts from existing audit; not worldwide coverage."}

def main():
    source=ROOT/"data/volleyball-column-coverage.json"
    result=build(json.loads(source.read_text()),datetime.now(timezone.utc))
    target=ROOT/"data/volleyball-coverage-target-v412.json"
    tmp=target.with_suffix(".tmp")
    tmp.write_text(json.dumps(result,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
    tmp.replace(target)
    print(json.dumps({k:v["state"] for k,v in result["days"].items()}))

if __name__=="__main__":
    main()
