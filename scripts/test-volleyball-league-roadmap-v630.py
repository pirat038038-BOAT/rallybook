"""Regression: roadmap quotas and review-only candidate mapping."""
from datetime import datetime, timezone, timedelta
from volleyball_league_roadmap_v630 import build
from volleyball_priority_daily_v628 import load_registry

def main():
    registry=load_registry()
    now=datetime(2026,12,15,2,tzinfo=timezone.utc)
    def row(country,name,gender,provider="Scores24"):
        return {"country":country,"competition":name,"gender":gender,
                "provider":provider,"fixtureObservations":2}
    directory={"generatedAt":now.isoformat(),"leagues":[
        row("Italy","SuperLega","men"),
        row("Italy","Serie A1, women","women"),
        row("Italy","Serie A1, women","men"),
        row("Turkey","Sultanlar Ligi, women","women"),
        row("Italy","Italy. Serie A2. Women","women"),
        row("Poland","Liga Siatkowki","men"),
    ]}
    report=build(registry,directory,now)
    assert report["targetCompetitions"]==250
    assert report["registeredPriorityA"]==33
    assert report["unallocatedRoadmapSlots"]==217
    assert sum(x["unallocatedMen"]+x["unallocatedWomen"] for x in report["regionalQuotas"])==217
    assert report["priorityAWithReviewLeads"]==4
    assert report["observedProviderScopes"]==6
    assert len(report["unassignedObservedScopes"])==2
    assert report["verifiedSeasonCoveragePct"] is None
    rows={r["key"]:r for r in report["priorityAReviewQueue"]}
    assert rows["VB_ITA_M_01"]["reviewLeads"][0]["basis"]=="exact_name"
    assert rows["VB_ITA_W_01"]["reviewLeads"][0]["basis"]=="explicit_alias_hint"
    assert rows["VB_TUR_W_01"]["state"]=="review_leads_available"
    assert rows["VB_POL_M_01"]["reviewLeads"][0]["state"]=="independent_identity_review_required"
    assert not build(registry,directory,now+timedelta(hours=2))["directoryFresh"]
    duplicate={**directory,"leagues":directory["leagues"]+[directory["leagues"][0]]}
    try:build(registry,duplicate,now)
    except ValueError:pass
    else:raise AssertionError("Duplicate scope was accepted")
    print("PASS roadmap quota reconciliation, explicit review hints, gender isolation, stale and duplicate checks")

if __name__=="__main__":main()
