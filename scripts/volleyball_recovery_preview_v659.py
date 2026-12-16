"""V6.59 offline Priority A recovery preview using retained Rallybook evidence.

Runs the existing recovery engine on in-memory copies. Reports before/after
stored column counts and the remaining work. Never publishes a board or
promotes candidate provider identities to approved bindings.
"""
import argparse
from collections import Counter
from copy import deepcopy
from datetime import datetime,timedelta,timezone,date
import importlib.util
import json
from pathlib import Path
from volleyball_priority_daily_v628 import build_priority
from volleyball_daily_recovery_v411 import TH,time

ROOT=Path(__file__).resolve().parents[1]
def load_script(name,file):
    spec=importlib.util.spec_from_file_location(name,Path(__file__).with_name(file))
    mod=importlib.util.module_from_spec(spec);spec.loader.exec_module(mod)
    return mod

def snapshot(doc,now,audit):
    # The external team-form cache is intentionally not projected. Both sides
    # use the same input basis; native before-kickoff previous rank evidence
    # emitted by recovery is separately reported, not promoted into raw fields.
    r=audit(doc,{},now)
    columns={}
    for k,v in r["columns"].items():
        n=v["available"]+v["missing"];a=v["available"]
        columns[k]={"available":a,"applicable":n,"percent":round(100*a/n,2) if n else None,
                    "additionalTo90":max(0,(9*n+9)//10-a) if n else None}
    priority=build_priority({"byCompetition":r["columnsByCompetition"]})
    return {"matches":r["matches"],"columns":columns,"priorityA":priority,
            "freshPriceReasons":r["freshPriceMonitor"]["reasons"],
            "missingSetReasons":r["setScoreGaps"]["byReason"],
            "gaps":r["gaps"]}

def preview(docs,history,observations,days,now,*,saved_tables=(),previous_tables=None,context_tables=None):
    if now.utcoffset() is None:raise ValueError("Timezone required")
    engine=load_script("recovery_v659","recover-volleyball-daily-v411.py")
    audit=load_script("column_audit_v659","volleyball-column-audit.py").audit
    working=deepcopy(docs)
    for day,doc in working.items():
        if date.fromisoformat(day).isoformat()!=day:raise ValueError("Invalid board date")
        engine.checked_board(doc,day)
    days=sorted(set(days))
    before={d:snapshot(working[d],now,audit) for d in days if d in working}
    recovered,retired,_,conflicts=engine.recovery(working,deepcopy(list(history)),deepcopy(list(observations)),days,now,deepcopy(saved_tables),deepcopy(previous_tables),deepcopy(context_tables))
    reports={}
    for d,b in before.items():
        a=snapshot(working[d],now,audit)
        cols=[]
        for k in sorted(set(b["columns"])|set(a["columns"])):
            old=b["columns"].get(k,{"available":0,"applicable":0,"percent":None,"additionalTo90":None})
            new=a["columns"].get(k,{"available":0,"applicable":0,"percent":None,"additionalTo90":None})
            cols.append({"column":k,"beforeAvailable":old["available"],"afterAvailable":new["available"],
                "beforeApplicable":old["applicable"],"afterApplicable":new["applicable"],
                "beforePct":old["percent"],"afterPct":new["percent"],
                "netAvailableChange":new["available"]-old["available"],"additionalTo90":new["additionalTo90"]})
        queue=[]
        for r in a["priorityA"]["leagues"]:
            for scope in r["providerScopes"]:
                for k,c in scope["columns"].items():
                    if c["additionalNeeded"]:
                        queue.append({"key":r["key"],"league":r["candidateLeague"],"provider":scope["provider"],"column":k,"available":c["available"],"applicable":c["applicable"],"additionalTo90":c["additionalNeeded"],"state":"candidate_scope_review_required"})
        queue.sort(key=lambda r:(-r["additionalTo90"],r["key"],r["provider"],r["column"]))
        previous=0
        for r in working[d]["matches"]:
            rec=r.get("volleyballRecovery")
            if isinstance(rec,dict) and isinstance(rec.get("previous"),list):
                previous+=sum(isinstance(x,dict) and type(x.get("rank")) is int and x["rank"]>0 for x in rec["previous"])
        reports[d]={"beforeMatches":b["matches"],"afterMatches":a["matches"],"columns":cols,
            "recovery":recovered[d],"priorityA":a["priorityA"],"priorityWorklist":queue,
            "freshPriceReasons":a["freshPriceReasons"],"missingSetReasons":a["missingSetReasons"],
            "storedRecoveryPreviousRankSides":previous,"remainingStoredFixtureGaps":a["gaps"]}
    return {"version":"6.59","checkedAt":now.isoformat(),"dryRun":True,"writtenBoards":0,
        "missingDays":[d for d in days if d not in docs],"days":reports,"standingsConflicts":conflicts,
        "retiredPlaceholders":len(retired),"note":"Preview only. Both audits omit external team-form cache; previous-rank projection is not counted as raw column availability. Net availability may change with denominator changes or retired placeholders. Candidate scopes are not approved provider identities. No new requests or production writes."}

def run(root,now,days):
    engine=load_script("recovery_reader_v659","recover-volleyball-daily-v411.py")
    directory=root/"dist/sports-daily/volleyball"
    docs={}
    for p in sorted(directory.glob("*.json.gz")):
        d=p.name.removesuffix(".json.gz")
        docs[d]=engine.checked_board(engine.read(p),d)
    def read(name,default):
        p=root/"data"/name
        return engine.read(p) if p.is_file() else default
    history=read("sports-history.json.gz",{}).get("matches",{}).get("volleyball",{})
    obs=[r for name in ("volleyball-v411-reviewed-espn-fields.json","volleyball-v411-reviewed-cbv-final.json") for r in read(name,{}).get("records",[])]
    saved=read("volleyball-v411-standings.json.gz",{}).get("observations",[])
    previous=read("previous-league-tables.json.gz",{})
    from volleyball_cached_season_review_v659 import read_cache
    context_tables=read_cache(root/"data/sports-context.json.gz").get("tables",{})
    return preview(docs,history.values(),obs,days,now,saved_tables=saved,previous_tables=previous,context_tables=context_tables)

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--now",type=time)
    p.add_argument("--day")
    a=p.parse_args();now=a.now or datetime.now(timezone.utc)
    if a.day and date.fromisoformat(a.day).isoformat()!=a.day:p.error("Invalid day")
    days=[a.day] if a.day else [(now.astimezone(TH).date()+timedelta(days=n)).isoformat() for n in (-2,-1,0,1,2)]
    print(json.dumps(run(ROOT,now,days),ensure_ascii=False,indent=2))
if __name__=="__main__":main()
