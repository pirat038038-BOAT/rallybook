"""Read-only Priority A daily coverage over existing provider-scope audits.

Names are candidate matches, not verified competition IDs or collection rights.
A day with no stored rows is unknown, not proof of no scheduled fixtures.
"""
import json
import re
import unicodedata
from collections import Counter
from pathlib import Path

REGISTRY=Path(__file__).resolve().parents[1]/"data/volleyball-priority-a-v6.json"

def token(v):
    return " ".join(re.findall(r"[^\W_]+",unicodedata.normalize("NFKC",v).casefold())) if isinstance(v,str) else ""

def load_registry():
    return json.loads(REGISTRY.read_text(encoding="utf-8"))

def build_priority(source,registry=None):
    registry=load_registry() if registry is None else registry
    targets=registry["targets"]
    index={}
    keys=set()
    for t in targets:
        key=t["key"]
        if key in keys or t["priority"]!="A" or t["gender"] not in ("M","W"):raise ValueError("Invalid priority registry")
        keys.add(key)
        scope=(token(t["country"]),token(t["candidateLeague"]),{"M":"men","W":"women"}[t["gender"]])
        index.setdefault(scope,[]).append(key)
    observed={key:[] for key in keys}
    unresolved=[]
    for r in source.get("byCompetition",[]):
        if not isinstance(r,dict):raise ValueError("Invalid competition scope")
        n=r["matches"]
        if type(n) is not int or n<0:raise ValueError("Invalid stored match count")
        scope=(token(r.get("country")),token(r.get("competition")),r.get("gender"))
        candidates=index.get(scope,[])
        if len(candidates)!=1:
            # A same-country or similar title is not sufficient evidence.
            unresolved.append({k:r.get(k) for k in ("provider","country","competition","gender","matches")})
            continue
        cols={}
        raw=r.get("columns")
        if isinstance(raw,dict):
            for k,c in raw.items():
                a,m,na=(c[x] for x in ("available","missing","notApplicable"))
                if any(type(v) is not int or v<0 for v in (a,m,na)) or a+m+na!=n:raise ValueError("Invalid competition column counts")
                total=a+m
                cols[k]={"available":a,"applicable":total,"notApplicable":na,
                    "coveragePct":round(100*a/total,2) if total else None,
                    "additionalNeeded":max(0,(9*total+9)//10-a)}
        observed[candidates[0]].append({**{k:r.get(k) for k in ("provider","country","competition","gender","matches")},
            "columns":cols,"columnDetailAvailable":isinstance(raw,dict),
            "coveragePct":r.get("coveragePct"),"matchBasis":"exact_normalized_name_country_gender_candidate"})
    rows=[]
    for t in targets:
        groups=observed[t["key"]]
        rows.append({**{k:t[k] for k in ("key","country","continent","gender","candidateLeague")},
            "registryBindingCount":len(t.get("providerBindings",[])),
            "state":"candidate_rows_observed" if groups else "no_exact_candidate_rows",
            "storedProviderRows":sum(g["matches"] for g in groups),"providerScopes":groups,
            "verifiedLeagueCoveragePct":None,
            "additionalFieldsTo90":sum(c["additionalNeeded"] for g in groups for c in g["columns"].values())
                 if groups and all(g["columnDetailAvailable"] for g in groups) else None})
    return {"version":"6.28","targetPct":90,"targetLeagues":len(rows),"countries":len({r["country"] for r in rows}),
        "candidateLeaguesObserved":sum(bool(r["providerScopes"]) for r in rows),
        "registeredBindingLeagues":sum(r["registryBindingCount"]>0 for r in rows),
        "stateCounts":dict(Counter(r["state"] for r in rows)),
        "candidateStoredProviderRows":sum(r["storedProviderRows"] for r in rows),
        "unresolvedStoredProviderRows":sum(r["matches"] for r in unresolved),
        "leagues":rows,"unassignedScopes":unresolved,
        "note":"Candidate name matches only, not validated provider bindings. Provider rows may duplicate real matches. No observed rows does not establish no fixtures. True league schedule coverage needs an independent official denominator."}
