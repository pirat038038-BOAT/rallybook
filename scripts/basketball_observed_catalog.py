"""Read canonical fixture archives without guessing home/away, league IDs or season.
Produce an observed competition/team summary; not official standings.
"""
import argparse
import gzip
import json
from collections import Counter,defaultdict
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

def summarize(folder, start, end):
    if start>end:
        raise ValueError("start must not exceed end")
    groups=defaultdict(list)
    files=[]
    invalid=0
    for p in sorted(Path(folder).glob("*.json.gz")):
        day=p.name[:-8]
        if not start<=day<=end:
            continue
        with gzip.open(p,"rt",encoding="utf-8") as f:
            doc=json.load(f)
        if not isinstance(doc.get("matches"),list):
            raise ValueError("invalid archive: "+p.name)
        files.append(day)
        for r in doc["matches"]:
            if not isinstance(r,dict) or not all(isinstance(r.get(k),str) and r[k].strip() for k in ("id","a","b","competition","start")):
                invalid+=1
                continue
            try:
                t=datetime.fromisoformat(r["start"].replace("Z","+00:00"))
                if t.tzinfo is None or t.astimezone(ZoneInfo("Asia/Bangkok")).date().isoformat()!=day:
                    raise ValueError("date mismatch")
            except (ValueError,TypeError,OverflowError):
                invalid+=1
                continue
            groups[r["id"]].append({k:r.get(k) for k in ("id","a","b","competition","country","gender","start","status","score")})
    competitions=defaultdict(lambda:{"matches":0,"teams":set(),"statuses":Counter(),"dates":set()})
    conflicts=0
    for group in groups.values():
        r=group[0]
        if any(x!=r for x in group[1:]):
            conflicts+=1
            continue
        k=tuple(str(r.get(k) or "") for k in ("country","competition","gender"))
        c=competitions[k]
        c["matches"]+=1
        c["teams"].update((r["a"],r["b"]))
        c["statuses"][str(r.get("status") or "unconfirmed")]+=1
        c["dates"].add(datetime.fromisoformat(r["start"].replace("Z","+00:00")).astimezone(ZoneInfo("Asia/Bangkok")).date().isoformat())
    rows=[]
    for (country,competition,gender),c in sorted(competitions.items()):
        rows.append({"country":country,"competition":competition,"gender":gender,"matches":c["matches"],
                     "teams":sorted(c["teams"]),"statuses":dict(c["statuses"]),"dates":sorted(c["dates"])})
    return {"schema":"basketball-observed-catalog-v1","official":False,"start":start,"end":end,"files":files,
            "invalid_rows":invalid,"conflicting_ids":conflicts,"competitions":rows}

if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("folder",type=Path)
    p.add_argument("output",type=Path)
    p.add_argument("--start",required=True)
    p.add_argument("--end",required=True)
    a=p.parse_args()
    for day in (a.start,a.end):
        if datetime.strptime(day,"%Y-%m-%d").date().isoformat()!=day:
            p.error("dates must be YYYY-MM-DD")
    result=summarize(a.folder,a.start,a.end)
    a.output.parent.mkdir(parents=True,exist_ok=True)
    a.output.write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding="utf-8")
