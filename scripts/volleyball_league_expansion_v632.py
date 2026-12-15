"""V6.34: combined A/B/C/D competition registry and expansion audit.
Discovery identifiers are not approved provider bindings.
"""
import json
from collections import Counter
from pathlib import Path
from volleyball_league_roadmap_v630 import QUOTAS, PHASES, country
from volleyball_priority_daily_v628 import token, load_registry

ROOT=Path(__file__).resolve().parents[1]

def load_b():
    return json.loads((ROOT/"data/volleyball-priority-b-v632.json").read_text(encoding="utf-8"))

def load_c():
    return json.loads((ROOT/"data/volleyball-priority-c-v633.json").read_text(encoding="utf-8"))

def load_d():
    return json.loads((ROOT/"data/volleyball-priority-d-v634.json").read_text(encoding="utf-8"))

def build_expansion(a,b,c=None,d=None):
    if d is not None and c is None:raise ValueError("Priority D requires Priority C")
    registries=[(a,"A"),(b,"B")]
    if c is not None:registries.append((c,"C"))
    if d is not None:registries.append((d,"D"))
    counts=Counter()
    phases=Counter()
    seen=set()
    identities=set()
    leads=set()
    rows=[]
    for registry,phase in registries:
        for t in registry["targets"]:
            k,area,g=t["key"],t["continent"],t["gender"]
            if k in seen or area not in QUOTAS or g not in ("M","W") or t["priority"]!=phase or t["discipline"]!="indoor":
                raise ValueError("Invalid or duplicate competition key")
            identity=(country(t["country"]),g,token(t["candidateLeague"]))
            if not all(identity) or identity in identities:
                raise ValueError("Duplicate competition identity")
            seen.add(k)
            identities.add(identity)
            counts[(area,g)]+=1
            phases[phase]+=1
            for lead in t.get("providerLeads",[]):
                idkey=(lead["provider"],lead["externalId"])
                if not all(isinstance(v,str) and v.strip() for v in idkey) or idkey in leads or lead["status"]!="review_required":
                    raise ValueError("Duplicate or invalid discovery ID")
                leads.add(idkey)
            if phase!="A" and t.get("providerBindings"):
                raise ValueError("Expansion candidate registry must not approve source bindings")
            rows.append({**{f:t[f] for f in ("key","country","continent","gender","candidateLeague","priority")},
                "sourceUrl":t.get("sourceUrl"),"providerLeads":t.get("providerLeads",[]),
                "registryBindingCount":len(t.get("providerBindings",[])),
                "state":"review_required" if not t.get("providerBindings") else "binding_needs_database_validation",
                "verifiedSeasonCoveragePct":None})
    for _,phase in registries:
        if phases[phase]!=PHASES[phase]:
            raise ValueError("Unexpected phase total")
    regions=[]
    for area,(m,w) in QUOTAS.items():
        cm,cw=counts[(area,"M")],counts[(area,"W")]
        if cm>m or cw>w:
            raise ValueError("Regional quota exceeded")
        regions.append({"continent":area,"registeredMen":cm,"registeredWomen":cw,
            "registered":cm+cw,"target":m+w,"remaining":m+w-cm-cw})
    total=sum(PHASES.values())
    return {"version":"6.34" if d is not None else "6.33" if c is not None else "6.32","targetCompetitions":total,"registeredCandidates":len(rows),
        "registeredByPriority":dict(phases),"remainingUnnamedSlots":total-len(rows),
        "registrationPct":round(100*len(rows)/total,2),"regions":regions,
        "candidatesWithDiscoveryIds":sum(bool(r["providerLeads"]) for r in rows),
        "candidatesWithRegistryBindings":sum(bool(r["registryBindingCount"]) for r in rows),
        "verifiedSeasonCoveragePct":None,"competitions":rows,
        "note":"Registration measures planning only. Source IDs require identity, season and permission review; no collection requests or automatic canonical merges."}

if __name__=="__main__":
    print(json.dumps(build_expansion(load_registry(),load_b(),load_c(),load_d()),ensure_ascii=False,indent=2))
