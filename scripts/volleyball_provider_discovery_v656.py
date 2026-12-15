"""Read-only native competition discovery from retained daily boards.
Provider slugs are review leads, not canonical IDs or import permissions.
"""
import argparse
import gzip
import json
import re
from collections import Counter,defaultdict
from datetime import datetime,timedelta,timezone
from pathlib import Path
from urllib.parse import urlsplit
from volleyball_priority_daily_v628 import load_registry,token
from volleyball_league_roadmap_v630 import HINTS,country
from volleyball_daily_recovery_v411 import time,known_identity,ids,source_url,TH

def native_scope(row,day,now):
    if (not isinstance(row,dict) or row.get("provider")!="Scores24" or not known_identity(row)
        or row.get("date")!=day or row.get("gender") not in ("men","women") or row.get("discipline")!="teams"
        or row.get("countryBasis")!="league" or row.get("kickoffConfirmed") is False or row.get("timeValid") is False):
        return None
    start,seen=time(row.get("start")),time(row.get("checkedAt"))
    if not start or not seen or seen>now or start.astimezone(TH).date().isoformat()!=day:return None
    source=row.get("source")
    if not source_url(source,"scores24.live"):return None
    if not re.fullmatch(r"/en/volleyball/m-[A-Za-z0-9_-]+",urlsplit(source).path):return None
    contexts=row.get("sourceContexts")
    if not isinstance(contexts,list):return None
    candidates=[c for c in contexts if isinstance(c,dict) and c.get("provider")=="Scores24"
        and row["id"]=="scores24-volleyball-"+str(c.get("providerMatchId"))]
    if len(candidates)!=1:return None
    c=candidates[0];slug=c.get("leagueSlug")
    if not isinstance(slug,str) or not re.fullmatch(r"[A-Za-z0-9_-]{1,200}",slug):return None
    if (c.get("tableEligible") is False or c.get("tableKey")!="Scores24|volleyball|"+slug
        or c.get("leagueName")!=row.get("competition") or c.get("source")!=source
        or c.get("sourceTeamIds")!=list(map(str,ids(row))) or c.get("teamIds")!=list(map(str,ids(row)))):return None
    return slug

def build(snapshots,now,registry=None):
    if now.utcoffset() is None:raise ValueError("Timezone required")
    registry=load_registry() if registry is None else registry
    target_index=defaultdict(set)
    targets={}
    for t in registry["targets"]:
        k=t["key"]
        if k in targets or t["priority"]!="A" or t["gender"] not in ("M","W"):raise ValueError("Invalid registry")
        targets[k]=t
        for n in {token(t["candidateLeague"]),*(token(v) for v in HINTS.get(k,[]))}:
            target_index[country(t["country"]),t["gender"],n].add(k)
    by_slug=defaultdict(list);rejected=Counter();dates=[]
    today=now.astimezone(TH).date()
    allowed={(today+timedelta(days=n)).isoformat() for n in range(-2,8)}
    for day,doc in sorted(snapshots.items()):
        if day not in allowed or not isinstance(doc,dict) or doc.get("sport")!="volleyball" or doc.get("date")!=day or not isinstance(doc.get("matches"),list):
            rejected["invalid_or_outside_window_board"]+=1;continue
        dates.append(day)
        counts=Counter(r["id"] for r in doc["matches"] if isinstance(r,dict) and isinstance(r.get("id"),str))
        for row in doc["matches"]:
            if not isinstance(row,dict) or row.get("provider")!="Scores24":continue
            mid=row.get("id")
            if not isinstance(mid,str) or counts[mid]!=1:
                rejected["duplicate_or_invalid_fixture"]+=1;continue
            slug=native_scope(row,day,now)
            if not slug:
                rejected["native_scope_unverified"]+=1;continue
            by_slug[slug].append(row)
    groups=[];matched=defaultdict(list)
    for slug,rows in sorted(by_slug.items()):
        scopes={(country(r["country"]),{"men":"M","women":"W"}[r["gender"]],token(r["competition"])) for r in rows}
        # Conflicting native labels or duplicate fixture across different dates
        # require review, not automatic alias creation.
        identities=defaultdict(set)
        for r in rows:identities[r["id"]].add((r["date"],r["start"],tuple(map(str,ids(r)))))
        collision=any(len(v)!=1 for v in identities.values())
        candidates=sorted(set().union(*(target_index[s] for s in scopes)))
        state=("scope_conflict" if len(scopes)!=1 or collision else
            "priority_candidate" if len(candidates)==1 else "ambiguous_target" if candidates else "unassigned")
        item={"provider":"Scores24","externalId":slug,
              "standingsUrl":"https://scores24.live/en/volleyball/l-"+slug+"/standings",
              "state":state,"candidateKeys":candidates,"distinctFixtureIds":len(identities),
              "observedDates":sorted({r["date"] for r in rows}),
              "observedLabels":sorted({r["competition"] for r in rows}),
              "observedCountries":sorted({r["country"] for r in rows}),
              "observedGenders":sorted({r["gender"] for r in rows}),
              "newestObservation":max(time(r["checkedAt"]) for r in rows).isoformat(),
              "sampleEvidence":[{"matchId":r["id"],"source":r["source"],"checkedAt":r["checkedAt"]} for r in sorted(rows,key=lambda r:(time(r["checkedAt"]),r["id"]),reverse=True)[:3]]}
        groups.append(item)
        if state=="priority_candidate":matched[candidates[0]].append(slug)
    queue=[{"key":k,"country":t["country"],"gender":t["gender"],"league":t["candidateLeague"],
            "nativeCandidateIds":matched[k],"state":"review_native_identity" if matched[k] else "discover_source",
            "registryBindingCount":len(t.get("providerBindings",[]))} for k,t in targets.items()]
    return {"version":"6.56","checkedAt":now.isoformat(),"boardDates":dates,"targetLeagues":len(targets),
            "leaguesWithNativeIdLeads":sum(bool(r["nativeCandidateIds"]) for r in queue),
            "nativeScopeCount":len(groups),"scopeStates":dict(Counter(r["state"] for r in groups)),
            "rejected":dict(rejected),"reviewQueue":queue,"nativeScopes":groups,
            "note":"Native slug evidence from retained Scores24 fixtures only. Requires independent official identity, season, rights and canonical review. No automatic approval, import or official coverage claim."}

def read_boards(directory,now):
    boards={}
    today=now.astimezone(TH).date()
    for offset in range(-2,8):
        day=(today+timedelta(days=offset)).isoformat()
        path=directory/(day+".json.gz")
        if not path.is_file():continue
        with gzip.open(path,"rb") as f:raw=f.read(32*1024*1024+1)
        if len(raw)>32*1024*1024:raise ValueError("Board exceeds size limit")
        boards[day]=json.loads(raw)
    return boards

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--directory",type=Path,default=Path(__file__).resolve().parents[1]/"dist/sports-daily/volleyball")
    p.add_argument("--now")
    a=p.parse_args();now=time(a.now) if a.now else datetime.now(timezone.utc)
    if now is None:p.error("Timezone-aware clock required")
    print(json.dumps(build(read_boards(a.directory,now),now),ensure_ascii=False,indent=2))
if __name__=="__main__":main()
