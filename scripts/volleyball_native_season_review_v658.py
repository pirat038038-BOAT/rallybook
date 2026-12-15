"""Read-only season discovery from retained native fixture and table evidence.
Season labels are review leads, not provider season IDs or collection rights.
"""
from collections import Counter,defaultdict
from urllib.parse import urlsplit
from volleyball_provider_discovery_v656 import build as discovery,native_scope
from volleyball_daily_recovery_v411 import time,ids,season_year_pair,TH

def season_evidence(row,slug,now):
    """Only paired native standings with matching explicit season and group."""
    pair=row.get("standings")
    if not isinstance(pair,list) or len(pair)!=2 or not all(isinstance(v,dict) for v in pair):return None
    source="https://scores24.live/en/volleyball/l-"+slug+"/standings"
    fields=("provider","source","season","gender","scope","checkedAt","basis")
    a,b=pair
    if any(a.get(k)!=b.get(k) for k in fields):return None
    season=season_year_pair(a.get("season"))
    observed=time(a.get("checkedAt"))
    if (not season or not observed or observed>now or a.get("provider")!="Scores24"
        or a.get("source")!=source or a.get("gender")!=row.get("gender")
        or a.get("basis")!="latest_verified_table" or not isinstance(a.get("scope"),str) or not a["scope"].strip()):
        return None
    if any(s.get("teamId")!=str(tid) or s.get("volleyballStanding") is not True for s,tid in zip(pair,ids(row))):return None
    start=time(row.get("start"))
    if not start or start.astimezone(TH).year not in season:return None
    # Explicit fixture season, if present, cannot disagree with the table.
    if row.get("season") not in (None,"","-") and season_year_pair(row["season"])!=season:return None
    return {"seasonLabel":a["season"],"seasonYears":list(season),"scope":a["scope"],"source":source,
            "checkedAt":a["checkedAt"],"matchId":row["id"],"fixtureDate":row["date"],
            "providerSeasonId":None}

def build(snapshots,now,registry=None):
    native=discovery(snapshots,now,registry)
    scopes={r["externalId"]:r for r in native["nativeScopes"] if r["state"]=="priority_candidate"}
    evidence=defaultdict(list);rejected=Counter()
    for day in native["boardDates"]:
        rows=snapshots[day]["matches"]
        counts=Counter(r["id"] for r in rows if isinstance(r,dict) and isinstance(r.get("id"),str))
        for row in rows:
            if not isinstance(row,dict) or not isinstance(row.get("id"),str) or counts[row["id"]]!=1:continue
            slug=native_scope(row,day,now)
            if slug not in scopes:continue
            item=season_evidence(row,slug,now)
            if item is None:
                rejected["missing_or_inconsistent_native_season"]+=1
                continue
            evidence[slug].append(item)
    output=[]
    for slug,scope in sorted(scopes.items()):
        items=evidence[slug];groups=defaultdict(list)
        for item in items:groups[tuple(item["seasonYears"])].append(item)
        seasons=[]
        for years,records in sorted(groups.items()):
            seasons.append({"seasonYears":list(years),"seasonLabels":sorted({r["seasonLabel"] for r in records}),
                "providerSeasonId":None,"distinctFixtureIds":len({r["matchId"] for r in records}),
                "observedScopes":sorted({r["scope"] for r in records}),
                "evidence":sorted(records,key=lambda r:(time(r["checkedAt"]),r["matchId"]),reverse=True)[:3]})
        output.append({"provider":"Scores24","externalId":slug,"key":scope["candidateKeys"][0],
            "state":"multiple_season_labels_review" if len(seasons)>1 else "season_label_review" if seasons else "season_evidence_missing",
            "seasons":seasons,"nativeFixtureIds":scope["distinctFixtureIds"],
            "requiredEvidence":["official competition identity","provider season ID","official season date range","source permission","reviewed canonical bindings"]})
    return {"version":"6.58","checkedAt":now.isoformat(),"boardDates":native["boardDates"],
            "nativeCandidateScopes":len(output),"leaguesWithSeasonLabelLeads":len({r["key"] for r in output if r["seasons"]}),
            "scopeStates":dict(Counter(r["state"] for r in output)),"rejected":dict(rejected),"rows":output,
            "note":"Explicit paired table season labels are observational evidence only. No inferred season IDs, official schedule coverage, permissions, bindings or database writes."}
