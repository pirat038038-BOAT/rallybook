"""Measure each applicable column independently; no provider calls."""
import json
from datetime import datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo
from volleyball_priority_daily_v628 import build_priority

ROOT=Path(__file__).resolve().parents[1]

def gap_worklist(source,columns):
    """Provider counts are measurable; competition missing counts are workload only."""
    providers=[]
    for name,provider in source.get("byPrimaryProvider",{}).items():
        gaps=[]
        for field,c in provider.get("columns",{}).items():
            n,a=c["applicable"],c["available"]
            if type(n) is not int or type(a) is not int or not 0<=a<=n:
                raise ValueError("Invalid provider counts")
            needed=max(0,(9*n+9)//10-a)
            if needed:
                gaps.append({"column":field,"applicable":n,"available":a,"additionalNeeded":needed,
                    "coveragePct":round(100*a/n,2),"sourceRoutes":columns.get(field,{}).get("sourceRoutes",[])})
        gaps.sort(key=lambda v:(-v["additionalNeeded"],v["column"]))
        if gaps:providers.append({"provider":name,"additionalFieldsTo90":sum(v["additionalNeeded"] for v in gaps),"columns":gaps})
    providers.sort(key=lambda v:(-v["additionalFieldsTo90"],v["provider"]))
    competitions=[]
    for row in source.get("byCompetition",[]):
        missing=row.get("missingByColumn",{})
        if any(type(n) is not int or n<0 for n in missing.values()):
            raise ValueError("Invalid competition missing counts")
        fields=[{"column":k,"missing":n,"sourceRoutes":columns.get(k,{}).get("sourceRoutes",[])}
                for k,n in missing.items() if n and columns.get(k,{}).get("additionalNeeded",0)>0]
        fields.sort(key=lambda v:(-v["missing"],v["column"]))
        if fields:competitions.append({**{k:row.get(k) for k in ("provider","country","competition","gender","matches")},
            "missingPriorityFields":sum(v["missing"] for v in fields),"columns":fields})
    competitions.sort(key=lambda v:(-v["missingPriorityFields"],str(v["country"]),str(v["competition"]),str(v["provider"])))
    return {"providers":providers,"competitions":competitions,
        "note":"Provider target counts use applicable rows; competition counts are missing fields for globally below-target columns, not per-league coverage or unique matches."}

# The current daily audit contract. Missing a measured column is not N/A.
FOCUS_COLUMNS=frozenset("a b competition country date discipline drawsA drawsB freshPrice gender lossesA lossesB periodScores pointsA pointsB prediction previousRankA previousRankB priceA priceB rankA rankB round score source status time winsA winsB".split())

def focus_target(days,today):
    """Both Bangkok days must independently meet every applicable column."""
    result={}
    for offset in (0,1):
        day=(today+timedelta(days=offset)).isoformat()
        row=days.get(day,{})
        columns=row.get("columns",{})
        missing=sorted(FOCUS_COLUMNS-set(columns))
        gaps=sorted((k for k,v in columns.items() if v["state"]=="below_target"),
                    key=lambda k:(-columns[k]["additionalNeeded"],k))
        applicable=sum(v["applicable"] for v in columns.values())
        available=sum(v["available"] for v in columns.values())
        if row.get("state") in (None,"missing_report"):state="missing_report"
        elif not row.get("reportFresh"):state="stale_report"
        elif not row.get("matches") or not applicable:state="no_applicable_data"
        elif missing:state="incomplete_audit"
        elif gaps:state="below_target"
        else:state="target_met"
        result[day]={"offset":offset,"state":state,"matches":row.get("matches"),
            "reportFresh":bool(row.get("reportFresh")),"applicableFields":applicable,
            "availableFields":available,"coveragePct":round(100*available/applicable,2) if applicable else None,
            "passingColumns":sum(v["state"]=="target_met" for v in columns.values()),
            "belowTargetColumns":len(gaps),"notApplicableColumns":sum(v["state"]=="not_applicable" for v in columns.values()),
            "unmeasuredColumns":missing,"additionalFieldsTo90":sum(columns[k]["additionalNeeded"] for k in gaps),
            "priority":[{"column":k,**columns[k]} for k in gaps]}
    return {"targetPct":90,"timezone":"Asia/Bangkok","state":"target_met" if all(v["state"]=="target_met" for v in result.values()) else "not_verified",
        "days":result,"basis":"Independent daily per-column availability; not worldwide fixture completeness. Missing/stale/empty audits cannot pass."}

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
            "priority":sorted(gaps,key=lambda k:(-columns[k]["additionalNeeded"],k)),
            "additionalFieldsTo90":sum(columns[k]["additionalNeeded"] for k in gaps),
            "worklist":gap_worklist(source,columns),"reportFresh":0<=age<=3600}
        days[day]["priorityA"]=build_priority(source)
        days[day]["priorityA"]["reportFresh"]=0<=age<=3600
        monitor=source.get("freshPriceMonitor")
        if isinstance(monitor,dict):
            measured=datetime.fromisoformat(monitor["checkedAt"].replace("Z","+00:00"))
            if measured.utcoffset() is None:raise ValueError("Price monitor timezone required")
            monitor_age=(now-measured).total_seconds()
            days[day]["freshPriceMonitor"]={**monitor,
                "reportFresh":0<=monitor_age<=3600 and 0<=age<=3600,
                "state":"stale_report" if not (0<=monitor_age<=3600 and 0<=age<=3600) else
                    "below_target" if monitor["additionalNeeded"] else
                    "target_met" if monitor["applicable"] else "not_applicable"}
        else:
            days[day]["freshPriceMonitor"]={"state":"missing_monitor","reportFresh":False}
    return {"version":"6.28","generatedAt":now.isoformat(),"sourceGeneratedAt":generated.isoformat(),
        "targetPct":90,"days":days,"focusTodayTomorrow":focus_target(days,today),"basis":"Per-column applicable counts from existing audit; not worldwide coverage."}

def main():
    source=ROOT/"data/volleyball-column-coverage.json"
    now=datetime.now(timezone.utc)
    audit=json.loads(source.read_text())
    result=build(audit,now)
    # Optional review-only roadmap must not interrupt the established daily report.
    from volleyball_league_roadmap_v630 import build as build_roadmap
    from volleyball_priority_daily_v628 import load_registry
    try:
        directory=json.loads((ROOT/"data/volleyball-master-directory.json").read_text(encoding="utf-8"))
        result["leagueRoadmap"]=build_roadmap(load_registry(),directory,now)
    except (OSError,ValueError,KeyError,TypeError,AttributeError) as exc:
        result["leagueRoadmap"]={"version":"6.30","state":"unavailable","reason":type(exc).__name__}
    try:
        from volleyball_league_review_v631 import build_review
        result["leagueSourceReview"]=build_review(load_registry(),audit,now)
    except (OSError,ValueError,KeyError,TypeError,AttributeError) as exc:
        result["leagueSourceReview"]={"version":"6.31","state":"unavailable","reason":type(exc).__name__}
    try:
        from volleyball_league_expansion_v632 import build_expansion,load_b,load_c,load_d
        result["leagueExpansion"]=build_expansion(load_registry(),load_b(),load_c(),load_d())
    except (OSError,ValueError,KeyError,TypeError,AttributeError) as exc:
        result["leagueExpansion"]={"version":"6.34","state":"unavailable","reason":type(exc).__name__}
    try:
        from volleyball_provider_discovery_v656 import build as discover,read_boards
        result["nativeProviderDiscovery"]=discover(read_boards(ROOT/"dist/sports-daily/volleyball",now),now)
    except (OSError,ValueError,KeyError,TypeError,AttributeError,EOFError) as exc:
        result["nativeProviderDiscovery"]={"version":"6.56","state":"unavailable","reason":type(exc).__name__}
    try:
        from volleyball_native_season_review_v658 import build as review_seasons
        from volleyball_provider_discovery_v656 import read_boards
        result["nativeSeasonReview"]=review_seasons(read_boards(ROOT/"dist/sports-daily/volleyball",now),now)
    except (OSError,ValueError,KeyError,TypeError,AttributeError,EOFError) as exc:
        result["nativeSeasonReview"]={"version":"6.58","state":"unavailable","reason":type(exc).__name__}
    try:
        from volleyball_cached_season_review_v659 import build as review_cached_seasons,read_cache
        from volleyball_provider_discovery_v656 import read_boards
        result["cachedSeasonReview"]=review_cached_seasons(read_boards(ROOT/"dist/sports-daily/volleyball",now),read_cache(ROOT/"data/sports-context.json.gz"),now)
    except (OSError,ValueError,KeyError,TypeError,AttributeError,EOFError) as exc:
        result["cachedSeasonReview"]={"version":"6.59","state":"unavailable","reason":type(exc).__name__}
    target=ROOT/"data/volleyball-coverage-target-v412.json"
    tmp=target.with_suffix(".tmp")
    tmp.write_text(json.dumps(result,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
    tmp.replace(target)
    print(json.dumps({k:v["state"] for k,v in result["days"].items()}))

if __name__=="__main__":
    main()
