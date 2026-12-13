"""Retain measured career-high coverage snapshots, without provider calls."""
import datetime as dt
import json
import pathlib
import runpy
import os
import tempfile

ROOT=pathlib.Path(__file__).resolve().parents[1]
OUT=ROOT/"dist/tennis11-career-high-history.json"

def normalize(row):
    stamp=dt.datetime.fromisoformat(row["checkedAt"].replace("Z","+00:00"))
    if stamp.tzinfo is None or stamp>dt.datetime.now(dt.timezone.utc):
        raise ValueError("Invalid snapshot time")
    groups=row["byTour"]
    if not isinstance(groups,dict) or not groups:
        raise ValueError("Missing tour groups")
    for tour,group in groups.items():
        n=group["eligibleProfiles"]
        if type(n) is not int or n<0:raise ValueError("Invalid denominator")
        for kind in ("singles","doubles"):
            v=group["disciplines"][kind]["verified"]
            if type(v) is not int or not 0<=v<=n:raise ValueError("Invalid verified count")
    return {**row,"checkedAt":stamp.astimezone(dt.timezone.utc).isoformat()}

def merge(previous,current):
    current=normalize(current)
    rows={}
    for raw in previous:
        row=normalize(raw)
        rows[row["checkedAt"]]=row
    rows[current["checkedAt"]]=current
    latest=dt.datetime.fromisoformat(max(rows))
    cutoff=(latest-dt.timedelta(days=366)).isoformat()
    return [rows[k] for k in sorted(rows) if k>=cutoff][-800:]

def main():
    audit=runpy.run_path(str(ROOT/"scripts/tennis11-career-high-audit.py"))["audit"]
    current=audit(json.loads((ROOT/"dist/career-high.json").read_text()))
    previous=json.loads(OUT.read_text())["snapshots"] if OUT.exists() else []
    snapshots=merge(previous,current)
    report={"scope":"Measured roster coverage; no historical estimates; count changes may reflect roster changes","snapshots":snapshots}
    with tempfile.NamedTemporaryFile(mode="w",encoding="utf-8",dir=OUT.parent,delete=False) as f:
        name=f.name
        try:
            json.dump(report,f,ensure_ascii=False,separators=(",",":"))
            f.flush()
            os.fsync(f.fileno())
        except BaseException:
            f.close()
            pathlib.Path(name).unlink(missing_ok=True)
            raise
    try:os.replace(name,OUT)
    finally:pathlib.Path(name).unlink(missing_ok=True)
    print("Career-high history snapshots:",len(snapshots))

if __name__=="__main__":main()
