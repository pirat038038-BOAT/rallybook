"""Priority A production preflight. Read-only; unknown is not a passing gate."""
import argparse
import json
import sqlite3
from collections import Counter,defaultdict
from datetime import datetime,timezone
from pathlib import Path
from volleyball_priority_daily_v628 import load_registry
from volleyball_source_integration_v2 import _stamp
from volleyball_canonical_binding_audit_v635 import audit
from volleyball_season_inventory_v636 import build as inventory
from volleyball_official_fixture_coverage_v662 import compare

ROOT=Path(__file__).resolve().parents[1]
def index(report,section,field):
    part=report.get(section)
    if not isinstance(part,dict):return {}
    rows=part.get(field,[])
    if not isinstance(rows,list):raise ValueError("Invalid evidence list")
    result=defaultdict(list)
    for r in rows:
        if not isinstance(r,dict) or not isinstance(r.get("key"),str):raise ValueError("Invalid evidence row")
        result[r["key"]].append(r)
    return result

def build(report,now,*,conn=None,manifests=None,registry=None):
    clock=_stamp(now)
    registry=load_registry() if registry is None else registry
    targets=registry["targets"]
    if len({r["key"] for r in targets})!=len(targets) or any(r["priority"]!="A" for r in targets):
        raise ValueError("Invalid Priority A registry")
    source=report.get("sourceGeneratedAt")
    try:
        age=(clock-_stamp(source)).total_seconds()
    except (TypeError,ValueError,AttributeError,OverflowError):age=None
    fresh=age is not None and 0<=age<=3600
    daily=index(report,"leagueSourceReview","reviewQueue")
    native=index(report,"nativeProviderDiscovery","reviewQueue")
    labels=index(report,"cachedSeasonReview","rows")
    canonical={};seasons={};db_state="not_supplied"
    if conn is not None:
        base=audit(conn)
        db_state=base["state"]
        if db_state=="audited":
            canonical={r["key"]:r for r in base["rows"] if r["priority"]=="A"}
            inv=inventory(conn,now)
            if inv["state"]=="audited":seasons={r["key"]:r for r in inv["rows"] if r["priority"]=="A"}
            else:db_state=inv["state"]
    manifests=manifests if manifests is not None else []
    if not isinstance(manifests,list) or len(manifests)>33:raise ValueError("Select at most one season per Priority A league")
    by_manifest={}
    for m in manifests:
        key=m["league_key"]
        if key in by_manifest or key not in {t["key"] for t in targets}:raise ValueError("Duplicate or non-priority manifest")
        if conn is None:raise ValueError("Manifest comparison needs existing database")
        by_manifest[key]=compare(conn,m,now)
    rows=[]
    for t in targets:
        key=t["key"];c=canonical.get(key,{});s=seasons.get(key,{})
        hints=sorted({p for r in daily.get(key,[]) for p in r.get("providers",[])})
        ids=sorted({p for r in native.get(key,[]) for p in r.get("nativeCandidateIds",[])})
        ss=labels.get(key,[])
        label_lead=any(r.get("state")=="season_label_review" and r.get("seasons") for r in ss)
        conflict=any(r.get("state")=="conflict_review" for r in ss)
        reviewed=[r for r in s.get("seasons",[]) if r.get("reviewedCommonSourceCount",0)>0]
        fixture=by_manifest.get(key)
        blockers=[]
        if not fresh:blockers.append("refresh_retained_report")
        if not ids:blockers.append("verify_provider_competition_id" if hints else "discover_authorized_source")
        if conflict:blockers.append("resolve_season_evidence_conflict")
        if not label_lead and not reviewed:blockers.append("obtain_explicit_season_evidence")
        if db_state!="audited":blockers.append("inspect_existing_canonical_database")
        elif c.get("canonicalId") is None:blockers.append("review_canonical_competition")
        elif c.get("state")!="configured_binding_valid":blockers.append("review_source_rights_and_configured_binding")
        if not reviewed:blockers.append("review_competition_season_source_chain")
        if not fixture:blockers.append("obtain_reviewed_full_season_schedule")
        elif not fixture["targetMet"]:blockers.append("reconcile_official_fixture_gaps")
        elif fixture["matchedStatusAgrees"]*10<fixture["officialFixtureTotal"]*9:blockers.append("reconcile_fixture_status")
        # These gates require independently measured production data and
        # deployment verification. Passing a fixture manifest cannot pass them.
        blockers.extend(("validate_per_column_and_historical_statistics","verify_hourly_execution_and_live_site"))
        rows.append({"key":key,"country":t["country"],"gender":t["gender"],"league":t["candidateLeague"],
            "retainedProviderHints":hints,"nativeIdLeads":ids,"seasonLabelLead":label_lead,
            "configuredBindingState":c.get("state","not_measured"),
            "reviewedSeasonIds":[r["seasonId"] for r in reviewed],
            "storedFixtures":sum(r["storedFixtures"] for r in s.get("seasons",[])) if db_state=="audited" else None,
            "selectedOfficialSeasonId":fixture["seasonId"] if fixture else None,
            "officialFixtureTotal":fixture["officialFixtureTotal"] if fixture else None,
            "matchedFixtures":fixture["matchedFixtures"] if fixture else None,
            "officialFixtureCoveragePct":fixture["fixtureCoveragePct"] if fixture else None,
            "additionalFixturesTo90":fixture["additionalMatchesTo90"] if fixture else None,
            "nextAction":blockers[0],"blockers":blockers,"productionValidated":False})
    return {"version":"6.63","asOf":clock.isoformat(),"sourceGeneratedAt":source,"reportFresh":fresh,
        "databaseState":db_state,"targetLeagues":len(rows),
        "leaguesWithNativeIdLeads":sum(bool(r["nativeIdLeads"]) for r in rows),
        "leaguesWithReviewedSeasons":sum(bool(r["reviewedSeasonIds"]) for r in rows) if db_state=="audited" else None,
        "leaguesWithOfficialComparison":len(by_manifest),"productionValidatedLeagues":0,
        "nextActionCounts":dict(Counter(r["nextAction"] for r in rows)),
        "rows":rows,"note":"Retained report hints are not verified bindings. Without explicit production evidence no league is certified ready. No imports, provider requests or scheduler changes."}

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--report",type=Path,default=ROOT/"data/volleyball-coverage-target-v412.json")
    p.add_argument("--db",type=Path)
    p.add_argument("--manifest",type=Path,action="append",default=[])
    p.add_argument("--now",default=datetime.now(timezone.utc).isoformat())
    a=p.parse_args()
    def read(path):
        if path.stat().st_size>32*1024*1024:raise ValueError("Input too large")
        return json.loads(path.read_text(encoding="utf-8"))
    report=read(a.report)
    manifests=[read(path) for path in a.manifest]
    if a.db:
        if not a.db.is_file():p.error("Existing database required")
        conn=sqlite3.connect(a.db.resolve().as_uri()+"?mode=ro",uri=True)
        try:
            conn.execute("PRAGMA query_only=ON");conn.execute("BEGIN")
            result=build(report,a.now,conn=conn,manifests=manifests)
        finally:conn.close()
    else:result=build(report,a.now,manifests=manifests)
    print(json.dumps(result,ensure_ascii=False,indent=2))
if __name__=="__main__":main()
