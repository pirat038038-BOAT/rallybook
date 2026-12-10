"""Read-only historical inventory; missing archives are not zero-match days."""
import argparse
import json
from collections import Counter
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from volleyball_archive_import_v3 import read_archive
from volleyball_archive_readiness import report
from volleyball_source_integration_v2 import _stamp

def inventory(folder, start, end, now):
    lo,hi=date.fromisoformat(start),date.fromisoformat(end)
    if lo.isoformat()!=start or hi.isoformat()!=end or not 0<=(hi-lo).days<=3660:
        raise ValueError("Invalid date range (maximum 3661 days)")
    clock=_stamp(now)
    if hi>(clock+timedelta(hours=7)).date():
        raise ValueError("Historical range cannot include future Bangkok days")
    folder=Path(folder)
    days=[]
    months={}
    totals=Counter()
    for offset in range((hi-lo).days+1):
        day=(lo+timedelta(days=offset)).isoformat()
        path=folder/(day+".json.gz")
        m=months.setdefault(day[:7],{"requested_days":0,"readable_days":0,"missing_days":0,"invalid_days":0,"empty_days":0,"rows":0,"classes":Counter()})
        m["requested_days"]+=1
        entry={"date":day,"rows":None}
        try:
            doc=read_archive(path)
            if doc.get("date")!=day:
                raise ValueError("Archive date mismatch")
            audit=report(doc,now)
            entry.update(state="readable" if audit["matches"] else "empty",rows=audit["matches"],counts=audit["counts"])
            m["readable_days"]+=1
            m["empty_days"]+=int(not audit["matches"])
            m["rows"]+=audit["matches"]
            m["classes"].update(audit["counts"])
            totals.update(audit["counts"])
        except FileNotFoundError:
            entry["state"]="missing"
            m["missing_days"]+=1
        except (OSError,ValueError,TypeError,KeyError,EOFError,OverflowError):
            entry["state"]="invalid"
            m["invalid_days"]+=1
        days.append(entry)
    readable=sum(m["readable_days"] for m in months.values())
    for m in months.values():
        m["archive_availability_percent"]=round(100*m["readable_days"]/m["requested_days"],2)
    return {"version":"4.5","from":start,"to":end,"checked_at":clock.isoformat(),
        "requested_days":len(days),"readable_days":readable,
        "archive_availability_percent":round(100*readable/len(days),2),
        "rows":sum(m["rows"] for m in months.values()),"classes":dict(totals),
        "months":months,"days":days,"global_coverage_percent":None,
        "note":"Counts retained provider rows, not unique fixtures. Empty archives are not evidence of no matches."}

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("folder",type=Path)
    p.add_argument("start")
    p.add_argument("end")
    p.add_argument("--now",default=datetime.now(timezone.utc).isoformat())
    a=p.parse_args()
    print(json.dumps(inventory(a.folder,a.start,a.end,a.now),ensure_ascii=False,indent=2))

if __name__=="__main__":
    main()
