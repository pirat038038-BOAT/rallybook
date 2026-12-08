"""V2.9 read-only quality monitoring. No downloads, alerts or production writes."""
from datetime import timedelta
from volleyball_database_center import _rows
from volleyball_source_integration_v2 import _stamp

def percentage(numerator, denominator):
    return round(100*numerator/denominator,2) if denominator else None

def quality_report(conn, now, stale_after_minutes=120):
    """Local record quality, not global coverage. Default staleness: two hours."""
    clock=_stamp(now)
    if type(stale_after_minutes) is not int or not 1<=stale_after_minutes<=10080:
        raise ValueError("Invalid freshness threshold")
    groups={}
    issues=[]
    rows=conn.execute("""SELECT m.id,c.country,c.id,c.name,s.id,s.label,c.gender,c.discipline,
        m.status,m.home_sets,m.away_sets,m.start_utc,
        h.gender,a.gender,h.discipline,a.discipline
        FROM vb2_matches m JOIN vb2_seasons s ON s.id=m.season_id
        JOIN vb2_competitions c ON c.id=s.competition_id
        JOIN vb2_teams h ON h.id=m.home_id JOIN vb2_teams a ON a.id=m.away_id
        ORDER BY m.id""")
    # Preload set scores once, not once per match.
    sets={}
    for mid,no,h,a in conn.execute("SELECT match_id,set_no,home_points,away_points FROM vb2_set_scores ORDER BY match_id,set_no"):
        sets.setdefault(mid,[]).append((no,h,a))
    for mid,country,cid,name,sid,label,gender,disc,status,h,a,start,hg,ag,hd,ad in rows:
        key=(cid,sid)
        g=groups.setdefault(key,dict(country=country,competition_id=cid,competition=name,
            season_id=sid,season=label,gender=gender,discipline=disc,matches=0,
            dated_matches=0,completed=0,valid_regulation_results=0,
            complete_consistent_sets=0))
        g["matches"]+=1
        try:
            _stamp(start)
            g["dated_matches"]+=1
        except (ValueError,TypeError,AttributeError):
            issues.append({"match_id":mid,"code":"missing_or_invalid_start"})
        scope=(hg==ag==gender and hd==ad==disc)
        if not scope:
            issues.append({"match_id":mid,"code":"team_scope_conflict"})
        if status!="completed":
            continue
        g["completed"]+=1
        target=3 if disc=="indoor" else 2
        if not scope or type(h) is not int or type(a) is not int or max(h,a)!=target or not 0<=min(h,a)<target:
            issues.append({"match_id":mid,"code":"unsupported_or_conflicting_result"})
            continue
        g["valid_regulation_results"]+=1
        seq=sets.get(mid,[])
        wins=[0,0]
        valid=len(seq)==h+a
        for i,(no,sh,sa) in enumerate(seq,1):
            threshold=15 if i==2*target-1 else (25 if disc=="indoor" else 21)
            if (no!=i or type(sh) is not int or type(sa) is not int
                or min(sh,sa)<0 or max(sh,sa)<threshold or abs(sh-sa)<2
                or max(sh,sa)!=max(threshold,min(sh,sa)+2) or max(wins)>=target):
                valid=False
                break
            wins[0 if sh>sa else 1]+=1
        if valid and wins==[h,a]:
            g["complete_consistent_sets"]+=1
        else:
            issues.append({"match_id":mid,"code":"missing_or_inconsistent_sets"})
    metrics=("matches","dated_matches","completed","valid_regulation_results","complete_consistent_sets")
    totals={k:sum(g[k] for g in groups.values()) for k in metrics}
    def add_rates(g):
        return {**g,"date_completeness_percent":percentage(g["dated_matches"],g["matches"]),
            "regulation_result_percent":percentage(g["valid_regulation_results"],g["completed"]),
            "complete_set_percent":percentage(g["complete_consistent_sets"],g["completed"])}
    health=_rows(conn,"""SELECT s.id AS source_id,s.name,s.import_permission,
        h.last_attempt,h.last_success,h.consecutive_failures,h.retry_after,h.outcome
        FROM vb2_sources s LEFT JOIN vb2_refresh_health h ON h.source_id=s.id
        ORDER BY s.name,s.id""")
    for source in health:
        age=None
        if source["last_success"]:
            try:
                age=(clock-_stamp(source["last_success"])).total_seconds()/60
            except (ValueError,TypeError,AttributeError):
                pass
        source["minutes_since_success"]=round(age,2) if age is not None and age>=0 else None
        if source["import_permission"]=="display_only":
            state="display_only"
        elif not source["last_success"]:
            state="never_successful"
        elif age is None or age<0:
            state="invalid_timestamp"
        elif age>stale_after_minutes:
            state="stale"
        elif source["outcome"]=="failed":
            state="recent_failure"
        else:
            state="fresh"
        source["health_state"]=state
    return {"checked_at":clock.isoformat(),"stale_after_minutes":stale_after_minutes,
        "totals":add_rates(totals),"groups":[add_rates(groups[k]) for k in sorted(groups)],
        "sources":health,"issue_count":len(issues),"issues":issues,
        "global_coverage_percent":None,
        "scope_note":"Local rows only; indoor BO5 and beach BO3 regulation rules. No claim of global coverage or verified provider uptime."}
