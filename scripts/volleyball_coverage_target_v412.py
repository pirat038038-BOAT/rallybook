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

def competition_scope_targets(source, columns):
    """Audit each provider/country/competition/gender independently.

    These are stored provider scopes, not deduplicated official league fixtures.
    Keep the existing global worklist compatible with legacy audit consumers.
    """
    groups = source.get("byCompetition")
    if not isinstance(groups, list) or not groups:
        return {"state": "unmeasured", "scopes": [], "additionalFieldsTo90": None}
    scopes, seen = [], set()
    totals = {k: [0, 0] for k in columns}
    match_total = 0
    for row in groups:
        scope = tuple(row.get(k) for k in ("provider", "country", "competition", "gender"))
        nrows, counts = row.get("matches"), row.get("columns")
        if (not all(isinstance(v, str) and v.strip() for v in scope)
                or scope in seen or type(nrows) is not int or nrows < 1
                or not isinstance(counts, dict) or set(counts) != set(columns)):
            return {"state": "unmeasured", "reason": "incomplete_or_duplicate_scope",
                    "scopes": [], "additionalFieldsTo90": None}
        seen.add(scope)
        match_total += nrows
        metrics = []
        for field, c in counts.items():
            a, m, na = (c.get(k) for k in ("available", "missing", "notApplicable"))
            if any(type(v) is not int or v < 0 for v in (a, m, na)) or a + m + na != nrows:
                return {"state": "unmeasured", "reason": "invalid_scope_counts",
                        "scopes": [], "additionalFieldsTo90": None}
            n = a + m
            totals[field][0] += a
            totals[field][1] += n
            need = max(0, (9*n+9)//10-a)
            metrics.append({"column": field, "available": a, "applicable": n,
                            "notApplicable": na, "missing": m,
                            "coveragePct": round(100*a/n, 2) if n else None,
                            "additionalNeeded": need,
                            "state": "not_applicable" if not n else "below_target" if need else "target_met",
                            "sourceRoutes": columns[field].get("sourceRoutes", [])})
        metrics.sort(key=lambda v: (-v["additionalNeeded"], v["column"]))
        needed = sum(v["additionalNeeded"] for v in metrics)
        scopes.append(dict(zip(("provider", "country", "competition", "gender"), scope),
                           matches=nrows, additionalFieldsTo90=needed,
                           state="below_target" if needed else "target_met" if any(v["applicable"] for v in metrics) else "not_applicable",
                           columns=metrics))
    if match_total != source.get("matches") or any(
            totals[k] != [c["available"], c["applicable"]] for k, c in columns.items()):
        return {"state": "unmeasured", "reason": "scope_totals_do_not_reconcile",
                "scopes": [], "additionalFieldsTo90": None}
    scopes.sort(key=lambda v: (-v["additionalFieldsTo90"], v["country"], v["competition"], v["gender"], v["provider"]))
    below = sum(v["state"] == "below_target" for v in scopes)
    return {"state": "below_target" if below else "target_met" if any(v["state"] == "target_met" for v in scopes) else "not_applicable",
            "scopeCount": len(scopes), "belowTargetScopes": below,
            "additionalFieldsTo90": sum(v["additionalFieldsTo90"] for v in scopes),
            "scopes": scopes,
            "basis": "Stored provider scopes; field deficits are not unique missing matches or official league coverage."}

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
        days[day]["competitionScopeTargets"]=competition_scope_targets(source,columns)
        days[day]["competitionScopeTargets"]["reportFresh"]=0<=age<=3600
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
        "targetPct":90,"days":days,"basis":"Per-column applicable counts from existing audit; not worldwide coverage."}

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
