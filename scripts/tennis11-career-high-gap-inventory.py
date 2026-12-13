"""Build a local, read-only Tennis 11 career-high gap inventory.
No provider requests, no modification of source records.
"""
import argparse
import csv
import datetime as dt
import json
import os
import tempfile
import pathlib
import runpy
import sys

ROOT = pathlib.Path(__file__).resolve().parents[1]
D = ROOT / "dist"

def build(data, engine, today, cohorts=None):
    cohorts = {} if cohorts is None else cohorts
    candidates = engine["roster"](cohorts)
    engine["ranking_exception_roster"](candidates, cohorts, D)
    bangkok_day = dt.datetime.now(dt.timezone(dt.timedelta(hours=7))).date()
    candidates, _ = engine["daily_roster_candidates"](candidates, D/"daily/dates", bangkok_day, cohorts)
    records = data.get("explorerPlayers", {})
    candidates, _ = engine["recover_identities"](candidates, data.get("explorerIdentities", {}), records)
    candidates, _ = engine["recover_wta_archive_ids"](candidates, D/"doubles-data/official-rankings", today)
    candidates, _ = engine["reconcile_atp_ids"](candidates, ROOT/"data/atp-career-high-evidence.json", ROOT/"data/atp-identity-catalog.json", today)
    verified={u:engine["validated_record"](records.get(u),p,t,u) for u,(p,t) in candidates.items()}
    daily,stats=engine["daily_rank_gaps"](candidates,verified,data,D/"daily/dates",bangkok_day)
    rows=inventory(candidates,data,engine["combined_coverage"],today,cohorts)
    levels,level_audit=engine["observed_levels"](candidates,D/"careers",today)
    level_available=bool(level_audit["indexAvailable"] and level_audit["shardsRead"])
    for r in rows:
        r["observedLevels"]=sorted(levels.get(r["profileUrl"],())) if level_available else None
        item=daily.get(r["profileUrl"],{})
        required=r["discipline"] in item.get("kinds",())
        r["priority"]="daily" if required else "standard"
        # Dates belong to the profile across required disciplines, not an exact match schedule.
        r["firstPriorityDay"]=item.get("firstDay","") if required else ""
    rows.sort(key=lambda r:(r["priority"]!="daily",r["firstPriorityDay"],r["tour"],r["discipline"],r["name"].casefold(),r["profileUrl"]))
    return rows

def inventory(candidates, data, coverage, today, cohorts):
    rows = []
    official = data.get("players", {})
    explorer = data.get("explorerPlayers", {})
    archive = data.get("archiveBestPlayers", {})
    atp = data.get("atpPlayers", {})
    for url, (player, tour) in candidates.items():
        pid = str(player.get("id", ""))
        # Limit each evidence map to this exact identity. The shared resolver
        # still validates name, tour, DOB, rank and source.
        key = "women:" + pid
        group = coverage({url:(player,tour)},
                         {url:explorer[url]} if url in explorer else {},
                         {key:official[key]} if key in official else {},
                         today,
                         {url:archive[url]} if url in archive else {},
                         {url:atp[url]} if url in atp else {})
        for resolved, counts in group.items():
            for kind in ("singles", "doubles"):
                if counts[kind+"Rank"]:
                    continue
                reason = "archive_only" if counts[kind+"ArchiveRankOnly"] else "missing_verified_rank"
                rows.append({"name":player.get("name",""),"tour":resolved,
                             "discipline":kind,"profileUrl":url,
                             "cohort":cohorts.get(url,"unclassified"),
                             "reason":reason})
    return sorted(rows,key=lambda r:(r["tour"],r["discipline"],r["name"].casefold(),r["profileUrl"]))

def safe(value):
    s = str(value)
    return "'"+s if s.lstrip().startswith(("=","+","-","@")) else s

def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--input",type=pathlib.Path,default=D/"career-high.json")
    p.add_argument("--tour",choices=["all","men","women","unconfirmed"],default="all")
    p.add_argument("--discipline",choices=["all","singles","doubles"],default="all")
    p.add_argument("--format",choices=["json","csv"],default="json")
    p.add_argument("--publish",action="store_true",help="Atomically publish the complete JSON report to dist")
    args=p.parse_args()
    if args.publish and (args.tour!="all" or args.discipline!="all" or args.format!="json"):
        p.error("--publish requires unfiltered JSON")
    engine=runpy.run_path(str(ROOT/"scripts/refresh-explorer-career-high.py"))
    data=json.loads(args.input.read_text())
    rows=build(data,engine,dt.datetime.now(dt.timezone.utc).date())
    rows=[r for r in rows if (args.tour=="all" or r["tour"]==args.tour) and (args.discipline=="all" or r["discipline"]==args.discipline)]
    if args.format=="json":
        report={"reportCheckedAt":data.get("combinedCoverage",{}).get("checkedAt"),"generatedAt":dt.datetime.now(dt.timezone.utc).isoformat(),"scope":"Roster discipline gaps; absence of verified career high is not proof of a missing or existing ranking","gapRows":len(rows),"distinctProfiles":len({r["profileUrl"] for r in rows}),"rows":rows}
        if args.publish:
            # Reconcile the reconstructed roster against the collector's saved totals.
            expected=data["combinedCoverage"]["byTour"]
            actual={}
            for r in rows:
                k=(r["tour"],r["discipline"],r["reason"])
                actual[k]=actual.get(k,0)+1
            wanted={}
            for tour,counts in expected.items():
                for kind in ("singles","doubles"):
                    for reason,suffix in (("archive_only","ArchiveRankOnly"),("missing_verified_rank","MissingRank")):
                        count=counts[kind+suffix]
                        if type(count) is not int or count<0:
                            raise ValueError("Invalid published count")
                        if count:
                            wanted[(tour,kind,reason)]=count
            if actual!=wanted:
                raise ValueError("Gap inventory differs from published coverage; retain previous report")
            target=D/"tennis11-career-high-gaps.json"
            with tempfile.NamedTemporaryFile(mode="w",encoding="utf-8",dir=D,delete=False) as temp:
                name=temp.name
                try:
                    json.dump(report,temp,ensure_ascii=False,separators=(",",":"))
                    temp.flush()
                    os.fsync(temp.fileno())
                except BaseException:
                    temp.close()
                    pathlib.Path(name).unlink(missing_ok=True)
                    raise
            try:
                os.replace(name,target)
            finally:
                pathlib.Path(name).unlink(missing_ok=True)
            print("Published gap report:",len(rows),"rows")
        else:
            print(json.dumps(report,ensure_ascii=False))
    else:
        fields=["name","tour","discipline","profileUrl","cohort","reason","priority","firstPriorityDay","observedLevels"]
        writer=csv.DictWriter(sys.stdout,fieldnames=fields)
        writer.writeheader()
        writer.writerows({k:safe("|".join(v) if isinstance(v,list) else "" if v is None else v) for k,v in r.items()} for r in rows)

if __name__=="__main__":
    main()
