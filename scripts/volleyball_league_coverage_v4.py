"""Read-only coverage by league from retained daily archives."""
import argparse
import json
from collections import Counter
from datetime import date, datetime, timezone
from pathlib import Path
from zoneinfo import ZoneInfo
from volleyball_archive_import_v3 import read_archive

UNKNOWN = {"", "-", "—", "unknown", "n/a", "none", "null", "tbd", "ไม่ระบุ", "ไม่มีข้อมูล"}

def label(value):
    return value.strip() if isinstance(value,str) and value.strip().casefold() not in UNKNOWN else None

def coverage(doc):
    if doc.get("sport") != "volleyball" or not isinstance(doc.get("matches"),list):
        raise ValueError("Invalid volleyball archive")
    day=doc["date"]
    if date.fromisoformat(day).isoformat()!=day:
        raise ValueError("Invalid archive date")
    groups={}
    invalid=0
    fields=("country","competition","gender","discipline","round")
    zone=ZoneInfo("Asia/Bangkok")
    for row in doc["matches"]:
        if not isinstance(row,dict):
            invalid+=1
            continue
        values={f:label(row.get(f)) for f in fields}
        if values["gender"] not in ("men","women"):
            values["gender"]=None
        if values["discipline"] not in ("teams","beach"):
            values["discipline"]=None
        key=tuple(values[f] or "" for f in fields[:4])
        g=groups.setdefault(key,{**{f:values[f] for f in fields[:4]},
            "rows":0,"missing":Counter(),"statuses":Counter(),"providers":Counter(),
            "first_start":None,"last_start":None,"conflicting_rows":0})
        g["rows"]+=1
        for f in fields:
            if values[f] is None:g["missing"][f]+=1
        g["statuses"][label(row.get("status")) or "unknown"]+=1
        g["providers"][label(row.get("provider")) or "unknown"]+=1
        conflict=bool(row.get("sourceConflicts"))
        g["conflicting_rows"]+=int(conflict)
        try:
            t=datetime.fromisoformat(row["start"].replace("Z","+00:00"))
            if t.utcoffset() is None or conflict or row.get("kickoffConfirmed") is False or row.get("timeValid") is False:
                raise ValueError()
            local=t.astimezone(zone)
            if local.date().isoformat()!=day or row.get("date")!=day:
                raise ValueError()
            stamp=local.isoformat(timespec="microseconds")
            g["first_start"]=min(g["first_start"] or stamp,stamp)
            g["last_start"]=max(g["last_start"] or stamp,stamp)
        except (KeyError,TypeError,AttributeError,ValueError,OverflowError):
            g["missing"]["confirmed_start"]+=1
    for g in groups.values():
        g["metadata_complete_percent"]=round(100*(1-sum(g["missing"].get(f,0) for f in fields)/(len(fields)*g["rows"])),2)
    return {"version":"4.4","date":day,"archive_rows":len(doc["matches"]),
        "invalid_rows":invalid,"groups":sorted(groups.values(),key=lambda g:(-sum(g["missing"].values()),g["competition"] or "")),
        "global_coverage_percent":None,"note":"Provider rows, not deduplicated matches or worldwide league coverage."}

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("archive",type=Path)
    a=p.parse_args()
    print(json.dumps(coverage(read_archive(a.archive)),ensure_ascii=False,indent=2))

if __name__=="__main__":
    main()
