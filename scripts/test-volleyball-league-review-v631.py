"""Regression tests for the V6.31 daily source-review worklist."""
from datetime import datetime, timezone, timedelta
from volleyball_league_review_v631 import build_review
from volleyball_priority_daily_v628 import load_registry

def main():
    now=datetime(2026,12,15,2,tzinfo=timezone.utc)
    def row(name,gender,n=2):
        return {"provider":"Scores24","country":"Poland","competition":name,
                "gender":gender,"matches":n,"coveragePct":50}
    audit={"generatedAt":now.isoformat(),"dates":{
        "2026-12-15":{"byCompetition":[row("Liga Siatkowki","men"),
                 row("Liga Siatkowki, women","women"),row("Liga Siatkowki","unknown"),
                 row("Unrelated Cup","women")]},
        "2026-12-16":{"byCompetition":[row("Liga Siatkowki","men",3)]}}}
    report=build_review(load_registry(),audit,now)
    assert report["targetLeagues"]==33
    assert report["leaguesWithDailyReviewLeads"]==2
    assert report["matchedProviderRows"]==7
    assert report["unresolvedProviderRows"]=={"unknown_gender":2,"no_candidate":2}
    by={r["key"]:r for r in report["reviewQueue"]}
    assert by["VB_POL_M_01"]["observedDays"]==2
    assert by["VB_POL_M_01"]["observedRows"]==5
    assert by["VB_POL_W_01"]["observedRows"]==2
    assert by["VB_POL_M_01"]["officialNameEvidence"]["previousName"]=="PlusLiga"
    assert by["VB_POL_W_01"]["officialNameEvidence"]["currentName"]=="TAURON Liga Kobiet"
    assert by["VB_POL_M_01"]["verifiedSeasonCoveragePct"] is None
    assert not build_review(load_registry(),audit,now+timedelta(hours=2))["reportFresh"]
    audit["dates"]["2026-12-15"]["byCompetition"].append(row("Liga Siatkowki","men"))
    try:build_review(load_registry(),audit,now)
    except ValueError:pass
    else:raise AssertionError("Duplicate scope accepted")
    print("PASS daily review evidence, season names, unknown gender, duplicate scopes and freshness")

if __name__=="__main__":main()
