"""Read-only native league/season evidence from the existing context cache.

Never creates competition or season IDs, changes fixtures, or grants import rights.
"""
import gzip
import json
from collections import Counter,defaultdict
from datetime import datetime,timezone
from pathlib import Path
from volleyball_provider_discovery_v656 import build as discovery,native_scope,read_boards
from volleyball_native_season_review_v658 import season_evidence
from volleyball_daily_recovery_v411 import time,ids
from volleyball_priority_daily_v628 import token

def cache_pair(row,slug,state,now):
    key="Scores24|volleyball|"+slug
    table=state.get("tables",{}).get(key)
    source="https://scores24.live/en/volleyball/l-"+slug+"/standings"
    if not isinstance(table,dict):return None,"missing_cached_table"
    seen=time(table.get("checkedAt"))
    if (table.get("provider")!="Scores24" or table.get("sport")!="volleyball"
        or table.get("source")!=source or table.get("notApplicable") is True
        or token(table.get("leagueName"))!=token(row.get("competition"))
        or table.get("gender") not in (None,row["gender"]) or not seen or seen>now):
        return None,"cached_table_identity_mismatch"
    records=table.get("rows")
    if not isinstance(records,list):return None,"invalid_cached_rows"
    pair=[]
    for tid in map(str,ids(row)):
        choices=[v for v in records if isinstance(v,dict) and v.get("teamId")==tid]
        if not choices:return None,"missing_exact_team"
        # Never select from conflicting scopes, seasons or timestamps.
        fields=("provider","source","season","scope","gender","checkedAt","basis","volleyballStanding")
        signatures={json.dumps([v.get(k) for k in fields],sort_keys=True) for v in choices}
        if len(signatures)!=1:return None,"ambiguous_cached_team"
        v=choices[0]
        if time(v.get("checkedAt"))!=seen:return None,"cached_observation_mismatch"
        pair.append(v)
    evidence=season_evidence({**row,"standings":pair},slug,now)
    if evidence is None:return None,"cached_pair_season_unverified"
    return {**evidence,"evidenceBasis":"exact_native_cached_table","tableKey":key},None

def build(snapshots,state,now,registry=None):
    if not isinstance(state,dict) or not isinstance(state.get("tables",{}),dict):raise ValueError("Invalid context cache")
    native=discovery(snapshots,now,registry)
    scopes={r["externalId"]:r for r in native["nativeScopes"] if r["state"]=="priority_candidate"}
    observed=defaultdict(list);gaps=defaultdict(Counter);origins=Counter()
    for day in native["boardDates"]:
        rows=snapshots[day]["matches"]
        counts=Counter(r["id"] for r in rows if isinstance(r,dict) and isinstance(r.get("id"),str))
        for row in rows:
            if not isinstance(row,dict) or not isinstance(row.get("id"),str) or counts[row["id"]]!=1:continue
            slug=native_scope(row,day,now)
            if slug not in scopes:continue
            direct=season_evidence(row,slug,now)
            cached,reason=cache_pair(row,slug,state,now)
            if direct and cached and direct["seasonYears"]!=cached["seasonYears"]:
                gaps[slug]["fixture_cache_season_conflict"]+=1
                continue
            item={**direct,"evidenceBasis":"native_fixture_table"} if direct else cached
            if item:
                observed[slug].append(item);origins[item["evidenceBasis"]]+=1
            else:gaps[slug][reason or "unknown"]+=1
    output=[]
    for slug,scope in sorted(scopes.items()):
        groups=defaultdict(list)
        for item in observed[slug]:groups[tuple(item["seasonYears"])].append(item)
        seasons=[{"seasonYears":list(years),"providerSeasonId":None,
            "fixtureIds":len({v["matchId"] for v in rows}),
            "evidence":sorted(rows,key=lambda v:(time(v["checkedAt"]),v["matchId"]),reverse=True)[:3]}
            for years,rows in sorted(groups.items())]
        conflict=gaps[slug]["fixture_cache_season_conflict"]>0 or len(seasons)>1
        output.append({"key":scope["candidateKeys"][0],"provider":"Scores24","externalId":slug,
            "state":"conflict_review" if conflict else "season_label_review" if seasons else "missing_season_evidence",
            "seasons":seasons,"reasons":dict(gaps[slug]),"nativeFixtureIds":scope["distinctFixtureIds"]})
    return {"version":"6.59","checkedAt":now.isoformat(),"boardDates":native["boardDates"],
        "nativeCandidateScopes":len(scopes),"leaguesWithConsistentSeasonLeads":len({r["key"] for r in output if r["state"]=="season_label_review"}),
        "stateCounts":dict(Counter(r["state"] for r in output)),"evidenceOrigins":dict(origins),"rows":output,
        "note":"Stored table evidence only. A season label is not a provider season ID, official schedule denominator, or permission to import. No writes."}

def read_cache(path):
    if not path.is_file():return {"tables":{}}
    with gzip.open(path,"rb") as f:raw=f.read(128*1024*1024+1)
    if len(raw)>128*1024*1024:raise ValueError("Context cache exceeds size limit")
    return json.loads(raw)

if __name__=="__main__":
    root=Path(__file__).resolve().parents[1]
    now=datetime.now(timezone.utc)
    print(json.dumps(build(read_boards(root/"dist/sports-daily/volleyball",now),read_cache(root/"data/sports-context.json.gz"),now),ensure_ascii=False,indent=2))
