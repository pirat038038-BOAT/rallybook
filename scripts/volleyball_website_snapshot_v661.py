"""Refresh only the embedded website snapshot from retained reports.

No database or provider calls. Default preview; --apply replaces the static
HTML atomically. Never emits raw observations, IDs from providers or secrets.
"""
import argparse
import json
import os
import re
import tempfile
from pathlib import Path
from collections import Counter

ROOT=Path(__file__).resolve().parents[1]
REGISTRIES=("volleyball-priority-a-v6.json","volleyball-priority-b-v632.json","volleyball-priority-c-v633.json","volleyball-priority-d-v634.json")
PATTERN=re.compile(r'(<script type="application/json" id="snapshot">)(.*?)(</script>)',re.S)

def build(root=ROOT):
    def read(name):return json.loads((root/"data"/name).read_text(encoding="utf-8"))
    targets=[]
    discovery={}
    for name in REGISTRIES:
        for r in read(name)["targets"]:
            targets.append({**{k:r[k] for k in ("key","continent","country","gender","priority")},"league":r["candidateLeague"]})
            # Public summary only: never emit provider external IDs, URLs or binding records.
            leads=r.get("providerLeads",[])
            discovery[r["key"]]={"leadCount":len(leads),"bindingCount":len(r.get("providerBindings",[]))}
    if len(targets)!=250 or len({r["key"] for r in targets})!=250 or Counter(r["priority"] for r in targets)!=Counter(A=33,B=67,C=100,D=50):raise ValueError("Invalid registry")
    raw=read("volleyball-coverage-target-v412.json")
    days={}
    for day,d in raw["days"].items():
        p=d.get("priorityA") or {}
        days[day]={"matches":d.get("matches"),"additionalFieldsTo90":d.get("additionalFieldsTo90"),
            "columns":[{"column":k,"available":c.get("available"),"applicable":c.get("applicable"),"percent":c.get("coveragePct"),"additional":c.get("additionalNeeded")} for k,c in d.get("columns",{}).items()],
            "candidates":[{"key":r["key"],"rows":r["storedProviderRows"]} for r in p.get("leagues",[]) if r.get("storedProviderRows",0)>0],
            "unresolvedRows":p.get("unresolvedStoredProviderRows")}
    return {"version":"6.61","reportGeneratedAt":raw.get("generatedAt"),"sourceGeneratedAt":raw.get("sourceGeneratedAt"),"targets":targets,"days":days,"registryDiscovery":discovery}

def render(html,snapshot):
    data=json.dumps(snapshot,ensure_ascii=False,separators=(",",":"),allow_nan=False).replace("<","\\u003c").replace(">","\\u003e").replace("&","\\u0026")
    html,n=PATTERN.subn(lambda m:m[1]+data+m[3],html)
    if n!=1:raise ValueError("Expected one embedded snapshot")
    return html

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("--apply",action="store_true");a=p.parse_args()
    path=ROOT/"dist/volleyball-league-center.html"
    before=path.read_text(encoding="utf-8");snapshot=build();after=render(before,snapshot)
    if a.apply and after!=before:
        with tempfile.NamedTemporaryFile(mode="w",encoding="utf-8",dir=path.parent,delete=False) as f:
            temp=Path(f.name);f.write(after)
        try:os.replace(temp,path)
        finally:temp.unlink(missing_ok=True)
    print(json.dumps({"version":"6.61","targets":len(snapshot["targets"]),"days":sorted(snapshot["days"]),"reportGeneratedAt":snapshot["reportGeneratedAt"],"changed":before!=after,"applied":a.apply and before!=after},ensure_ascii=False))
if __name__=="__main__":main()
