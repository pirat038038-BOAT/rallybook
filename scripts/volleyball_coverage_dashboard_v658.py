"""V6.58 coverage dashboard: 250 roadmap targets, 20 readiness cells each.

Separate stored-data ratios from unverified official season completeness.
No network, imports, scheduler changes or database writes.
"""
from collections import Counter
from datetime import timedelta
from volleyball_source_integration_v2 import _stamp
from volleyball_upcoming_inventory_v638 import TH
from volleyball_league_modules_v645 import build as matrix,MODULES
from volleyball_daily_columns_v653 import build as daily
from volleyball_history_inventory_v639 import build as history
from volleyball_opponent_rank_v641 import build as ranks
from volleyball_stats_inventory_v644 import build as statistics
from volleyball_season_inventory_v636 import build as seasons

def metric(name,a,n,basis,blocked=None):
    if blocked:
        return {"metric":name,"available":None,"applicableStored":n,"percent":None,"additionalTo90":None,"state":blocked,"basis":basis}
    if not 0<=a<=n:raise ValueError("Invalid coverage counts")
    need=max(0,(9*n+9)//10-a)
    return {"metric":name,"available":a,"applicableStored":n,"percent":round(100*a/n,2) if n else None,
            "additionalTo90":need if n else None,"state":"target_met" if n and not need else "below_target" if n else "no_stored_sample","basis":basis}

def build(conn,now,*,priority=None,country=None,gender=None,league_key=None,day=None,history_days=90,
          odds_source_id=None,bookmaker=None,page=1,page_size=25):
    clock=_stamp(now)
    if type(history_days) is not int or not 1<=history_days<=366:raise ValueError("Invalid history range")
    if type(page) is not int or not 1<=page<=100000 or type(page_size) is not int or not 1<=page_size<=100:raise ValueError("Invalid page")
    day=day or clock.astimezone(TH).date().isoformat()
    start=(clock.astimezone(TH).date()-timedelta(days=history_days-1)).isoformat()
    opts=dict(priority=priority,country=country,gender=gender,league_key=league_key)
    master=matrix(conn,now,**opts)
    if master["state"]!="audited":return master
    d=daily(conn,now,day=day,odds_source_id=odds_source_id,bookmaker=bookmaker,page_size=1,**opts)
    h=history(conn,now,start_day=start,days=history_days,page_size=1,**opts)
    r=ranks(conn,now,start_day=start,days=history_days,page_size=1,**opts)
    s=statistics(conn,now,page_size=1,**opts)
    season=seasons(conn,now)
    daymap={v["key"]:v for v in d.get("leagues",[])}
    smap={v["key"]:v for v in season.get("rows",[])}
    missing_stats=set(s.get("missingOptionalTables",[]))
    rows=[];work=[];all_metrics=Counter()
    for item in master["rows"]:
        key=item["key"]
        ds=daymap.get(key,{})
        hs=h.get("perLeague",{}).get(key,{})
        rs=r.get("perLeague",{}).get(key,{})
        ss=s.get("perLeague",{}).get(key,{})
        season_rows=smap.get(key,{}).get("seasons",[])
        ms=[]
        for name,field in (("Reviewed final results","reviewedResult"),("Valid stored set sequence","validSetSequence")):
            ms.append(metric(name,hs.get(field,0),hs.get("stored",0) if h["state"]=="audited" else None,"Dated stored completed fixtures in history window; set shape is not independent evidence.",None if h["state"]=="audited" else "schema_missing"))
        ms.append(metric("Pre-match rank pairs",rs.get("rankPairs",0),rs.get("stored",0) if r["state"]=="audited" else None,"Dated stored completed fixtures in history window.",None if r["state"]=="audited" else "schema_missing"))
        for name,field,required in (
            ("Player stats presence","playerStats",{"vb2_player_match_stats"}),
            ("Paired team match metrics","pairedMatchTeamStats",{"vb6_team_stats"}),
            ("Paired lineups all played sets","allSetLineups",{"vb6_lineup_snapshots","vb6_lineup_players","vb6_substitution_events"})):
            ms.append(metric(name,ss.get(field,0),ss.get("stored",0) if s["state"]=="audited" else None,"All stored valid completed matches, not history-window restricted; presence is not full box-score completeness.","schema_missing" if s["state"]!="audited" or required&missing_stats else None))
        for col in ds.get("columnCoverage",[]):
            blocked="source_not_selected" if col["column"] in ("priceA","priceB","priceObservedAt","bookmaker","oddsProvider") and odds_source_id is None else None
            m=metric("Daily "+col["column"],col["available"],col["applicableStored"],"Selected Bangkok day, applicable stored fixtures only.",blocked)
            m["unknownApplicability"]=col["unknownApplicability"]
            ms.append(m)
        reviewed=sum(bool(v["reviewedCommonSourceCount"]) for v in season_rows)
        state="canonical_review_required" if item["canonicalId"] is None else "no_stored_season" if not season_rows else "source_review_required" if not reviewed else "stored_data_audit_available"
        blockers=[]
        if state!="stored_data_audit_available":blockers.append(state)
        if not item["storedFixtures"]:blockers.append("no_stored_fixtures")
        blockers.append("official_season_denominator_unverified")
        if odds_source_id is None:blockers.append("odds_source_not_selected")
        summary={k:item[k] for k in ("key","priority","country","gender","league","bindingState","storedSeasons","storedFixtures")}
        summary.update(state=state,reviewedSeasons=reviewed,dailyMatches=ds.get("storedMatches"),dailyCoveragePct=ds.get("percent") if odds_source_id is not None else None,
            historicalStored=hs.get("stored") if h["state"]=="audited" else None,officialSeasonCoveragePct=None,
            belowTargetMetrics=sum(v["state"]=="below_target" for v in ms),unmeasuredMetrics=sum(v["state"] in ("schema_missing","source_not_selected","no_stored_sample") for v in ms),blockers=blockers,metrics=ms,modules=item["modules"])
        rows.append(summary)
        for m in ms:
            all_metrics[m["state"]]+=1
            if m["state"]=="below_target":work.append({"key":key,"priority":item["priority"],"league":item["league"],**m})
    work.sort(key=lambda v:(v["priority"],-v["additionalTo90"],v["key"],v["metric"]))
    rows.sort(key=lambda v:(v["priority"],v["key"]))
    return {"version":"6.58","state":"audited","asOf":clock.isoformat(),"day":day,"historyStart":start,"historyDays":history_days,
        "targetCompetitions":master["targetCompetitions"],"targetModuleCells":master["targetModuleCells"],
        "selectedCompetitions":len(rows),"selectedModuleCells":len(rows)*len(MODULES),"moduleStates":master["states"],
        "leagueStates":dict(Counter(v["state"] for v in rows)),"metricStates":dict(all_metrics),
        "leaguesWithStoredFixtures":sum(v["storedFixtures"]>0 for v in rows),"leaguesWithReviewedSeasons":sum(v["reviewedSeasons"]>0 for v in rows),
        "verifiedSeasonCoveragePct":None,"workTotal":len(work),"worklist":work[:100],"total":len(rows),"page":page,"pageSize":page_size,
        "rows":rows[(page-1)*page_size:page*page_size],
        "note":"5,000 cells are roadmap readiness checks, not data completeness. Metrics use distinct stored denominators: selected day, historical window or all stored valid matches. Missing schema/source and empty sample are not 0% or 100%. Per-metric missing counts overlap; do not sum as unique missing matches. Official season completeness remains unknown; no production or scheduler claim."}
