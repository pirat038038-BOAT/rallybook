"""V6.30: 250-competition roadmap and read-only Priority A source review queue.

Observed labels are review leads, never source approvals or verified league counts.
No network, database writes, provider requests or fixture edits.
"""
import json
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from volleyball_priority_daily_v628 import token, load_registry

QUOTAS = {
    "Asia": (30, 30), "Europe": (50, 50),
    "North America": (10, 15), "South America": (15, 15),
    "Africa": (5, 5), "Oceania": (5, 5), "International": (7, 8),
}
PHASES = {"A": 33, "B": 67, "C": 100, "D": 50}
# Review hints only: retain original provider labels and require independent IDs.
HINTS = {
    "VB_BRA_W_01": ["Brazil. SuperLiga. Women"],
    "VB_FRA_W_01": ["France. Pro A. Women"],
    "VB_GER_M_01": ["1st Bundesliga"],
    "VB_GER_W_01": ["Germany. Bundesliga. Women"],
    "VB_ITA_M_01": ["Italy. Superlega"],
    "VB_ITA_W_01": ["Italy. Serie A1. Women", "Serie A1, women"],
    "VB_POL_M_01": ["Liga Siatkowki"],
    "VB_POL_W_01": ["Poland. Tauron Liga. Women", "Liga Siatkowki, women"],
    "VB_RUS_M_01": ["Russia. Superleague"],
    "VB_RUS_W_01": ["Russia. Superleague. Women", "Superliga, women"],
    "VB_KOR_W_01": ["South Korea Championship. Women"],
    "VB_TUR_W_01": ["Turkey Championship. Women", "Sultanlar Ligi, women"],
}
COUNTRY = {"turkey": "türkiye", "usa": "united states", "us": "united states"}
def country(v):
    t = token(v)
    return COUNTRY.get(t, t)

def stamp(v):
    t = datetime.fromisoformat(v.replace("Z", "+00:00"))
    if t.utcoffset() is None:
        raise ValueError("Timezone required")
    return t

def build(registry, directory, now):
    if now.utcoffset() is None:
        raise ValueError("Timezone required")
    targets = registry["targets"]
    keys = set()
    counts = Counter()
    rows = {}
    for t in targets:
        k, g, area = t["key"], t["gender"], t["continent"]
        if k in keys or t["priority"] != "A" or area not in QUOTAS or g not in ("M", "W"):
            raise ValueError("Invalid Priority A target")
        keys.add(k)
        counts[(area, g)] += 1
        rows[k] = {**{f:t[f] for f in ("key","country","continent","gender","candidateLeague")},
                   "registryBindingCount":len(t.get("providerBindings", [])), "reviewLeads":[]}
    if len(keys) != PHASES["A"]:
        raise ValueError("Priority A size differs from roadmap; review quota explicitly")
    quotas = []
    for area, (m,w) in QUOTAS.items():
        cm,cw = counts[(area,"M")],counts[(area,"W")]
        if cm>m or cw>w:
            raise ValueError("Priority A exceeds regional quota")
        quotas.append({"continent":area,"targetMen":m,"targetWomen":w,"registeredMen":cm,
                       "registeredWomen":cw,"unallocatedMen":m-cm,"unallocatedWomen":w-cw})
    index = {}
    for k,r in rows.items():
        names = {token(r["candidateLeague"])} | {token(v) for v in HINTS.get(k, [])}
        for name in names:
            if name:
                index.setdefault((country(r["country"]),r["gender"],name),set()).add(k)
    observed = directory.get("leagues", [])
    if not isinstance(observed,list):
        raise ValueError("Invalid directory")
    generated = stamp(directory["generatedAt"])
    fresh = 0 <= (now-generated).total_seconds() <= 3600
    unassigned, ambiguous, seen = [], [], set()
    for v in observed:
        g = {"men":"M","women":"W"}.get(v.get("gender"))
        c,n,p = v.get("country"),v.get("competition"),v.get("provider")
        if not all(isinstance(a,str) and a.strip() for a in (c,n,p)) or not g:
            raise ValueError("Invalid directory league scope")
        identity = (p,c,n,g)
        if identity in seen:
            raise ValueError("Duplicate provider scope")
        seen.add(identity)
        matches = v.get("fixtureObservations")
        if type(matches) is not int or matches < 0:
            raise ValueError("Invalid observation count")
        lead = {"provider":p,"country":c,"competition":n,"gender":g,"fixtureObservations":matches}
        candidates = sorted(index.get((country(c),g,token(n)),set()))
        if len(candidates) == 1:
            r = rows[candidates[0]]
            r["reviewLeads"].append({**lead,"basis":"exact_name" if token(n)==token(r["candidateLeague"]) else "explicit_alias_hint",
                                    "state":"independent_identity_review_required"})
        elif candidates:
            ambiguous.append({**lead,"candidateKeys":candidates})
        else:
            unassigned.append(lead)
    for r in rows.values():
        r["reviewLeads"].sort(key=lambda v:(-v["fixtureObservations"],v["provider"],v["competition"]))
        r["state"] = ("registry_binding_present_needs_database_validation" if r["registryBindingCount"]
                      else "review_leads_available" if r["reviewLeads"] else "discover_source")
    unassigned.sort(key=lambda v:(-v["fixtureObservations"],v["provider"],v["competition"]))
    total = sum(sum(v) for v in QUOTAS.values())
    if total != sum(PHASES.values()):
        raise ValueError("Roadmap totals do not reconcile")
    return {"version":"6.30","sourceGeneratedAt":generated.isoformat(),"directoryFresh":fresh,
            "targetCompetitions":total,"targetCoveragePct":90,"phaseTargets":PHASES,
            "registeredPriorityA":len(rows),"unallocatedRoadmapSlots":total-len(rows),
            "regionalQuotas":quotas,"observedProviderScopes":len(seen),
            "priorityAWithReviewLeads":sum(bool(r["reviewLeads"]) for r in rows.values()),
            "priorityAWithRegistryBindings":sum(bool(r["registryBindingCount"]) for r in rows.values()),
            "priorityAReviewQueue":list(rows.values()),"ambiguousScopes":ambiguous,
            "unassignedObservedScopes":unassigned,"verifiedSeasonCoveragePct":None,
            "note":"Roadmap slots are targets, not named or completed leagues. Review leads are not approved aliases or bindings. Unassigned scopes may overlap each other or Priority A. Official season denominators and approved source IDs are required."}

def main():
    root=Path(__file__).resolve().parents[1]
    directory=json.loads((root/"data/volleyball-master-directory.json").read_text(encoding="utf-8"))
    print(json.dumps(build(load_registry(),directory,datetime.now(timezone.utc)),ensure_ascii=False,indent=2))

if __name__ == "__main__":
    main()
