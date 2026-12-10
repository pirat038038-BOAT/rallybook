"""Read-only fallback selector. Never substitutes yesterday's fixtures for today."""
import argparse
import json
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from collections import Counter
from volleyball_archive_import_v3 import read_archive
from volleyball_archive_readiness import report
from volleyball_source_integration_v2 import _stamp

def assess(paths, day, now):
    if date.fromisoformat(day).isoformat()!=day:
        raise ValueError("Invalid target day")
    clock=_stamp(now)
    candidates=[]
    for path in paths:
        path=Path(path)
        entry={"file":path.name}
        try:
            doc=read_archive(path)
            if doc.get("date")!=day:
                raise ValueError("Wrong Bangkok date")
            audit=report(doc,now)
            ids=Counter((r.get("provider"),r.get("id")) for r in doc["matches"]
                if isinstance(r,dict) and isinstance(r.get("provider"),str) and isinstance(r.get("id"),str))
            fresh=0
            for r in doc["matches"]:
                if not isinstance(r,dict) or r.get("sourceConflicts") or r.get("date")!=day:
                    continue
                provider,mid=r.get("provider"),r.get("id")
                if not isinstance(provider,str) or not provider or not isinstance(mid,str) or not mid or ids[provider,mid]!=1:
                    continue
                try:
                    checked=_stamp(r.get("checkedAt"))
                    start=_stamp(r.get("start"))
                except (ValueError,TypeError,AttributeError):
                    continue
                if (start+timedelta(hours=7)).date().isoformat()!=day:
                    continue
                if 0<=(clock-checked).total_seconds()<=3600:
                    fresh+=1
            entry.update(rows=audit["matches"],recent_rows=fresh,counts=audit["counts"],
                         state="recent_observations" if fresh else "retained_only")
        except (OSError,ValueError,TypeError,KeyError,EOFError):
            entry["state"]="unusable"
        candidates.append(entry)
    # Selection is for operator inspection only; no automatic overwrite.
    usable=[(i,r) for i,r in enumerate(candidates) if r["state"]!="unusable" and r["rows"]>0]
    selected=max(usable,key=lambda item:(item[1]["recent_rows"],item[1]["rows"],-item[0]),default=None)
    return {"version":"4.3","date":day,"checked_at":clock.isoformat(),
            "candidates":candidates,"selected_index":selected[0] if selected else None,
            "state":selected[1]["state"] if selected else "no_usable_snapshot",
            "publication_approved":False,"database_changed":False,
            "note":"Recent observation counts are not proof of provider uptime or publication eligibility."}

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("day")
    p.add_argument("archives",nargs="+",type=Path)
    p.add_argument("--now",default=datetime.now(timezone.utc).isoformat())
    a=p.parse_args()
    print(json.dumps(assess(a.archives,a.day,a.now),ensure_ascii=False,indent=2))

if __name__=="__main__":
    main()
