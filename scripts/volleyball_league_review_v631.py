"""V6.31: Priority A evidence worklist over retained daily provider scopes.
Read-only; candidate matching never authorizes import or canonical bindings.
"""
from collections import Counter
from volleyball_league_roadmap_v630 import HINTS, country, stamp
from volleyball_priority_daily_v628 import token

# Historical official names are scoped to a season, not globally interchangeable.
POLISH_NAME_EVIDENCE = {
    "VB_POL_M_01": {"currentSeason":"2026/2027","currentName":"TAURON Liga",
                     "previousName":"PlusLiga","previousThrough":"2025/2026"},
    "VB_POL_W_01": {"currentSeason":"2026/2027","currentName":"TAURON Liga Kobiet",
                     "previousName":"TAURON Liga","previousThrough":"2025/2026"},
}
POLISH_SOURCE = "https://media.tauron.pl/pr/874257/tauron-rozszerza-wspolprace-z-polska-liga-siatkowki-historyczna-umowa-do-2030-roku"

def build_review(registry, audit, now):
    if now.utcoffset() is None:
        raise ValueError("Timezone required")
    generated=stamp(audit["generatedAt"])
    index={}
    rows={}
    for t in registry["targets"]:
        k=t["key"]
        if k in rows or t["gender"] not in ("M","W") or t["priority"]!="A":
            raise ValueError("Invalid target")
        r={"key":k,"country":t["country"],"gender":t["gender"],"league":t["candidateLeague"],
           "registryBindingCount":len(t.get("providerBindings",[])),"observations":[]}
        if k in POLISH_NAME_EVIDENCE:
            r["officialNameEvidence"]={**POLISH_NAME_EVIDENCE[k],"source":POLISH_SOURCE,
                "basis":"official sponsorship announcement; not provider identity"}
        rows[k]=r
        names={token(t["candidateLeague"])} | {token(v) for v in HINTS.get(k,[])}
        for n in names:
            index.setdefault((country(t["country"]),t["gender"],n),set()).add(k)
    unresolved=Counter()
    matched=0
    for day,report in sorted(audit["dates"].items()):
        seen=set()
        for v in report.get("byCompetition",[]):
            p,c,n,g=(v.get(k) for k in ("provider","country","competition","gender"))
            count=v["matches"]
            if not all(isinstance(x,str) and x.strip() for x in (p,c,n,g)) or type(count) is not int or count<0:
                raise ValueError("Invalid provider scope")
            identity=(p,c,n,g)
            if identity in seen:
                raise ValueError("Duplicate scope on "+day)
            seen.add(identity)
            gender={"men":"M","women":"W"}.get(g)
            candidates=index.get((country(c),gender,token(n)),set())
            if len(candidates)!=1:
                reason="unknown_gender" if gender is None else "ambiguous" if candidates else "no_candidate"
                unresolved[reason]+=count
                continue
            k=next(iter(candidates))
            r=rows[k]
            r["observations"].append({"date":day,"provider":p,"country":c,"competition":n,
                 "rows":count,"basis":"exact_name" if token(n)==token(r["league"]) else "explicit_alias_hint",
                 "storedFieldCoveragePct":v.get("coveragePct")})
            matched+=count
    for r in rows.values():
        obs=r["observations"]
        r["observedRows"]=sum(v["rows"] for v in obs)
        r["observedDays"]=len({v["date"] for v in obs})
        r["providers"]=sorted({v["provider"] for v in obs})
        r["state"]=("validate_registered_binding" if r["registryBindingCount"]
                    else "review_provider_competition_and_season_ids" if obs else "discover_official_source")
        r["requiredEvidence"]=["provider competition ID","official competition identity and gender",
             "season ID and season date range","reviewed source permission","independent official schedule denominator"]
        r["verifiedSeasonCoveragePct"]=None
    ordered=sorted(rows.values(),key=lambda r:(not bool(r["observations"]),-r["observedRows"],r["key"]))
    return {"version":"6.31","sourceGeneratedAt":generated.isoformat(),
            "reportFresh":0<=(now-generated).total_seconds()<=3600,
            "targetLeagues":len(rows),"leaguesWithDailyReviewLeads":sum(bool(r["observations"]) for r in ordered),
            "registeredBindingLeagues":sum(bool(r["registryBindingCount"]) for r in ordered),
            "matchedProviderRows":matched,"unresolvedProviderRows":dict(unresolved),
            "reviewQueue":ordered,"note":"Daily provider rows can duplicate matches; name evidence and stored field coverage do not establish canonical identity or whole-season coverage."}
