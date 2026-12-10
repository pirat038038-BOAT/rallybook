"""Offline basketball recovery health and deduplicated GitHub warning events.
Never requests a provider or sends messages to external services.
"""
import datetime as dt
import pathlib,runpy
from zoneinfo import ZoneInfo

ROOT=pathlib.Path(__file__).resolve().parents[1]
B=runpy.run_path(str(ROOT/'scripts/api-basketball-source-board.py'))
M=B['M'];P=B['P'];F=B['F'];TZ=ZoneInfo('Asia/Bangkok')

def load(path):
    try:
        doc=M['read'](path,None)
    except (OSError,ValueError,EOFError):
        return None,'unreadable'
    if doc is None:return None,'invalid' if path.exists() else 'missing'
    return (doc,'ok') if isinstance(doc,dict) else (None,'invalid')

GAP_REASONS=('identity_review','conflict_review','invalid_final','missing_or_invalid_periods','format_unverified','missing_halves')

def gap_counts(completeness):
    """Disjoint reason totals only; unknown or inconsistent input stays null."""
    n,c=completeness.get('completedRows'),completeness.get('completeRows')
    counts=completeness.get('counts')
    if completeness.get('status')!='ok' or type(n) is not int or type(c) is not int or not 0<=c<=n or not isinstance(counts,dict):
        return None
    if set(counts)-set(GAP_REASONS)-{'complete'} or any(type(v) is not int or v<0 for v in counts.values()):
        return None
    if counts.get('complete',0)!=c or sum(counts.values())!=n:
        return None
    return {k:counts.get(k,0) for k in GAP_REASONS}

def retained_preview(dist,day,stamp,completeness,runner):
    """Read-only estimate, never presented as a saved recovery."""
    n,c=completeness.get('completedRows'),completeness.get('completeRows')
    if completeness.get('status')!='ok' or type(n) is not int or type(c) is not int or not 0<=c<=n:
        return {'status':'canonical_unavailable','additionalCompleteRows':None}
    if n==c:
        return {'status':'no_result_gap','additionalCompleteRows':0}
    try:
        result=runner(day,dist,False,stamp)
    except (OSError,ValueError,KeyError,TypeError,AttributeError,EOFError):
        return {'status':'review_unavailable','additionalCompleteRows':None}
    if result.get('sourceInputStatus')=='missing':
        return {'status':'no_retained_snapshot','additionalCompleteRows':None}
    impact=result.get('coverageImpact')
    if result.get('status')!='ok' or result.get('protectedFieldsVerified') is not True or result.get('dryRun') is not True or result.get('saved') is not False or not isinstance(impact,dict):
        return {'status':'review_unavailable','additionalCompleteRows':None}
    extra=impact.get('additionalCompleteRows')
    if impact.get('completedRows')!=n or impact.get('beforeCompleteRows')!=c or type(extra) is not int or not 0<=extra<=n-c or impact.get('proposedCompleteRows')!=c+extra or impact.get('persistenceVerified') is not False:
        return {'status':'review_unavailable','additionalCompleteRows':None}
    return {'status':'preview_verified','additionalCompleteRows':extra}

def board_freshness(board,status,day,stamp):
    """Canonical refresh attempt age, not proof all underlying prices are fresh.
    Historical boards do not have a one-hour SLA."""
    if day!=stamp.astimezone(TZ).date().isoformat():
        return {'state':'not_applicable','attemptedAt':None,'ageMinutes':None}
    if status!='ok':
        return {'state':'board_unavailable','attemptedAt':None,'ageMinutes':None}
    at=F['instant'](board.get('attemptedAt'))
    if not at or at>stamp:
        return {'state':'unknown' if board.get('attemptedAt') is None else 'invalid_timestamp','attemptedAt':None,'ageMinutes':None}
    age=(stamp-at).total_seconds()
    return {'state':'over_one_hour' if age>3600 else 'within_one_hour','attemptedAt':at.isoformat(),'ageMinutes':round(age/60,2)}

INTEGRITY_REASONS=('retained','fixture_missing','field_missing','field_changed_review','provenance_changed_review','identity_or_result_review','duplicate_fixture_review','future_receipt_review')

def integrity_breakdown(receipts,receipt_status,canonical_status,audit):
    """Count tracked fields, not fixtures. Unreadable input is not evidence
    of data loss, and changed values/provenance are separate review reasons."""
    out={'state':'receipt_unavailable','trackedFields':None,'missingFields':None,
         'reviewFields':None,'retainedFields':None,'unverifiedFields':None,'counts':None}
    if receipt_status not in ('ok','missing'):return out
    total=sum(len(e['fields']) for e in receipts.values())
    out.update(trackedFields=total,unverifiedFields=total,state='canonical_unavailable')
    if canonical_status!='ok':return out
    counts=audit.get('counts')
    out['state']='audit_unavailable'
    if audit.get('status')!='ok' or audit.get('countsReconciled') is not True or audit.get('trackedFields')!=total or not isinstance(counts,dict) or set(counts)-set(INTEGRITY_REASONS) or any(type(v) is not int or v<0 for v in counts.values()) or sum(counts.values())!=total:return out
    counts={k:counts.get(k,0) for k in INTEGRITY_REASONS}
    missing=counts['fixture_missing']+counts['field_missing']
    retained=counts['retained']
    out.update(state='ok',missingFields=missing,retainedFields=retained,
               reviewFields=total-retained-missing,unverifiedFields=0,counts=counts)
    return out

def collector_efficiency(collector,stamp):
    """Last approved API-Basketball attempt only, not monthly quota usage.
    New odds archive records are not necessarily new complete A/B pairs."""
    out={'provider':'API-Basketball','scope':'latest_approved_attempt','state':'unavailable','attemptedAt':None,'requests':None,'sourceRows':None,'matchedRows':None,'verifiedRecoveredFields':None,'newOddsArchiveRecords':None,'newOddsRecordsPerRequest':None}
    if not isinstance(collector,dict) or collector.get('mode')!='approved_supplement':return out
    at=F['instant'](collector.get('attemptedAt'));n=collector.get('requests')
    if not at or at>stamp or type(n) is not int or not 0<=n<=2:return out
    out.update(state='recent' if (stamp-at).total_seconds()<=10800 else 'stale',attemptedAt=at.isoformat(),requests=n)
    def count(v):return v if type(v) is int and v>=0 else None
    board=collector.get('sourceBoard')
    if isinstance(board,dict):
        source=count(board.get('normalized'));matched=count(board.get('matched'))
        if source is not None and matched is not None and matched<=source:
            out.update(sourceRows=source,matchedRows=matched)
        verification=board.get('recoveryVerification')
        integrity=board.get('crossRunIntegrity')
        if isinstance(verification,dict) and isinstance(integrity,dict) and verification.get('status')=='verified' and verification.get('canonicalSaved') is True and verification.get('readbackVerified') is True:
            out['verifiedRecoveredFields']=count(integrity.get('newReceiptFields'))
        elif isinstance(verification,dict) and verification.get('status')=='no_change':
            out['verifiedRecoveredFields']=0
    counts=collector.get('counts')
    if collector.get('status')=='ok' and isinstance(counts,dict):
        accepted=count(counts.get('accepted',0));added=count(counts.get('newRecords',0))
        if n>0 and accepted is not None and added is not None and added<=accepted:
            out.update(newOddsArchiveRecords=added,newOddsRecordsPerRequest=round(added/n,2))
    return out

def recovery_target(completeness):
    """Minimum additional complete results to reach 95%, using integer math.
    Unknown inputs remain unknown; zero completed games has no coverage target."""
    if gap_counts(completeness) is None:
        return None
    n= completeness['completedRows']
    c= completeness['completeRows']
    if not n:
        return None
    target=(95*n+99)//100
    return {'targetPct':95,'targetCompleteRows':target,
            'additionalCompleteRowsNeeded':max(0,target-c)}

def period_recovery_priority(days):
    """Rank dates by verified period-score gaps, not by unverified API yield.
    Identity/conflict reviews remain separate and never authorize overwrites."""
    candidates=[]
    for row in days:
        gaps=row.get('gapCounts')
        if not isinstance(gaps,dict):
            continue
        missing=gaps['missing_or_invalid_periods']
        if missing:
            candidates.append({'date':row['date'],'periodGapRows':missing,
                               'retainedPreview':row['retainedPreview']})
    return sorted(candidates,key=lambda row:(-row['periodGapRows'],row['date']))

def publication_health(proof, stamp):
    """Previous successful public readback only; never assume a run in progress failed.
    Track publication age separately from local board freshness and source freshness.
    """
    out={'state':'unverified','lastReadbackAt':None,'ageMinutes':None,
         'boardDate':None,'publishedRows':None,'dashboardAssetsVerified':None}
    if not isinstance(proof,dict) or proof.get('currentDayPublicationVerified') is not True:
        return out
    at=F['instant'](proof.get('readbackAt'))
    boards=proof.get('sportsDaily')
    board=boards.get('basketball') if isinstance(boards,dict) else None
    if not at or at>stamp or not isinstance(board,dict) or board.get('readbackVerified') is not True:
        return out
    date=board.get('date');n=board.get('matches')
    try:
        if dt.date.fromisoformat(date).isoformat()!=date or date!=at.astimezone(TZ).date().isoformat():return out
    except (TypeError,ValueError):return out
    if type(n) is not int or n<0:return out
    age=(stamp-at).total_seconds()
    dashboard=proof.get('basketballDashboard')
    verified=dashboard.get('allDashboardAssetsVerified') if isinstance(dashboard,dict) else None
    out.update(state='over_two_hours' if age>7200 else 'within_two_hours',
               lastReadbackAt=at.isoformat(),ageMinutes=round(age/60,2),boardDate=date,
               publishedRows=n,dashboardAssetsVerified=verified if type(verified) is bool else None)
    return out

def upcoming_market_coverage(dist,stamp):
    """Read the same strict market grades used by the bounded API collector.
    Missing or unreadable archives remain unknown rather than zero coverage.
    Counts represent eligible upcoming fixtures, never individual price records.
    """
    today=stamp.astimezone(TZ).date()
    results=[]
    for offset in (0,1):
        day=(today+dt.timedelta(days=offset)).isoformat()
        board,bs=P['read_input'](M['read'],dist/'sports-daily'/'basketball'/(day+'.json.gz'),day,'matches')
        archive,ars=P['read_input'](M['read'],dist/'odds-history'/'basketball'/(day+'.json.gz'),day,'records')
        row={'date':day,'canonicalStatus':bs,'archiveStatus':ars,'eligibleFixtures':None,'markets':None}
        if bs=='ok':
            row['eligibleFixtures']=len(P['upcoming'](board['matches'],day,stamp))
            if ars=='ok':
                grades=P['grades'](board['matches'],archive['records'],day,stamp)
                n=len(grades)
                counts=P['summarize'](grades)
                if n==row['eligibleFixtures'] and all(sum(v.values())==n for v in counts.values()):
                    row['markets']={m:{**v,'freshPct':round(100*v['fresh']/n,2) if n else None,
                        'additionalFreshPairsTo95':max(0,(95*n+99)//100-v['fresh']) if n else None}
                        for m,v in counts.items()}
        results.append(row)
    return {'scope':'eligible_upcoming_full_match_pairs','freshnessMinutes':60,'targetPct':95,'days':results}

def public_summary(result):
    """Allowlist aggregate metrics only; no IDs, source payloads or receipts."""
    days=[]
    for day in result['scopeDays']:
        row=result['days'][day];c=row['resultCompleteness']
        days.append({'date':day,'canonicalStatus':row['canonicalStatus'],
                     'completedRows':c['completedRows'],'completeRows':c['completeRows'],
                     'completePct':c['completePct'],'gapCounts':gap_counts(c),'recoveryTarget':recovery_target(c),'retainedPreview':row['retainedPreview'],'trackedFields':row['trackedFields'],
                     'reviewFields':row['reviewFields'],'conflictCount':row['conflictCount'],'boardFreshness':row['boardFreshness'],'fieldIntegrity':row['fieldIntegrity']})
    return {'schema':1,'sport':'basketball','checkedAt':result['checkedAt'],
            'lastStoredSourceObservationAt':result['lastStoredSourceObservationAt'],
            'activeAlertCount':len(result['activeAlerts']),'newAlertCount':len(result['newAlertKeys']),
            'collectorEfficiency':result['collectorEfficiency'],'publicationHealth':result.get('publicationHealth'),'upcomingMarketCoverage':result.get('upcomingMarketCoverage'),
            'days':days,'periodRecoveryPriority':period_recovery_priority(days),'scope':'three_bangkok_dates_completed_result_fields'}

def coverage_history(existing,summary,stamp):
    """One real observation per Bangkok hour, for that day's completed rows.
    Retain 31 calendar days; do not fabricate points or sum repeated matches.
    """
    today=stamp.astimezone(TZ).date()
    cutoff=today-dt.timedelta(days=30)
    points={}
    def accept(p):
        if not isinstance(p,dict):return
        at=F['instant'](p.get('observedAt'))
        if not at or at>stamp:return
        date=at.astimezone(TZ).date()
        if not cutoff<=date<=today or p.get('date')!=date.isoformat():return
        n=p.get('completedRows');c=p.get('completeRows')
        if not (n is None and c is None) and (type(n) is not int or type(c) is not int or not 0<=c<=n):return
        hour=at.astimezone(TZ).strftime('%Y-%m-%dT%H')
        if hour not in points or at>F['instant'](points[hour]['observedAt']):
            points[hour]={'observedAt':at.isoformat(),'date':date.isoformat(),'completedRows':n,'completeRows':c}
    if isinstance(existing,dict) and existing.get('schema')==1 and existing.get('scope')=='same_day_completed_result_fields' and isinstance(existing.get('points'),list):
        for p in existing['points']:accept(p)
    row=next((v for v in summary['days'] if v['date']==today.isoformat()),{})
    n=row.get('completedRows');c=row.get('completeRows')
    if row.get('canonicalStatus')!='ok' or type(n) is not int or type(c) is not int or not 0<=c<=n:n=c=None
    accept({'observedAt':stamp.isoformat(),'date':today.isoformat(),'completedRows':n,'completeRows':c})
    return {'schema':1,'sport':'basketball','scope':'same_day_completed_result_fields','checkedAt':stamp.isoformat(),
            'retentionDays':31,'points':[points[k] for k in sorted(points)][-744:]}

def build(root=ROOT,stamp=None,emit=True):
    stamp=stamp or dt.datetime.now(dt.timezone.utc)
    dist=root/'dist';data=root/'data';path=data/'basketball-recovery-health.json'
    today=stamp.astimezone(TZ).date()
    days=[(today+dt.timedelta(days=n)).isoformat() for n in (-2,-1,0)]
    alerts={};daily={}
    preview_runner=runpy.run_path(str(ROOT/'scripts/backfill-basketball-retained-results.py'))['run']
    def alert(code,scope,count=None):
        key=code+'|'+scope
        alerts[key]={'code':code,'scope':scope,'count':count}
    for day in days:
        board,cs=P['read_input'](M['read'],dist/'sports-daily'/'basketball'/(day+'.json.gz'),day,'matches')
        receipts,rs=B['read_recovery_receipts'](dist,day)
        queue,qs=B['read_conflict_queue'](dist,day)
        integrity=B['audit_recovery_receipts'](receipts,rs,board.get('matches',[]),stamp) if cs=='ok' else {'status':'canonical_unavailable','trackedFields':None}
        completeness=B['result_completeness'](board['matches'],day) if cs=='ok' else {'status':'canonical_unavailable','completePct':None}
        daily[day]={'canonicalStatus':cs,'resultCompleteness':{k:completeness.get(k) for k in ('status','completedRows','completeRows','completePct','counts')},'trackedFields':integrity.get('trackedFields'),'reviewFields':integrity.get('reviewFields'),'conflictCount':len(queue) if qs in ('ok','missing') else None}
        daily[day]['fieldIntegrity']=integrity_breakdown(receipts,rs,cs,integrity)
        daily[day]['retainedPreview']=retained_preview(dist,day,stamp,completeness,preview_runner)
        # Flag verified incomplete results independently of API availability.
        gaps=gap_counts(completeness)
        if gaps is not None:
            n=completeness['completedRows']
            c=completeness['completeRows']
            if n and c*100<n*95:
                alert('completed_result_coverage_below_95pct',day,n-c)
            if gaps['conflict_review']:
                alert('completed_result_conflict_review',day,gaps['conflict_review'])
        freshness=board_freshness(board,cs,day,stamp)
        daily[day]['boardFreshness']=freshness
        if freshness['state']=='over_one_hour':alert('canonical_board_refresh_over_1h',day)
        elif freshness['state']=='invalid_timestamp':alert('canonical_board_timestamp_invalid',day)
        if rs not in ('ok','missing'):alert('receipt_state_unavailable',day)
        if qs not in ('ok','missing'):alert('conflict_state_unavailable',day)
        if cs!='ok' and (day==today.isoformat() or receipts or queue or cs not in ('missing','ok')):alert('canonical_board_unavailable',day)
        # Missing verified receipt fields are distinct from changed values.
        # Alert even when reviewFields is zero; absence must not look healthy.
        field_state=daily[day]['fieldIntegrity']
        if field_state['state']=='ok' and field_state['missingFields']:
            alert('verified_recovered_fields_missing',day,field_state['missingFields'])
        elif field_state['state']=='audit_unavailable' and field_state['trackedFields']:
            alert('recovered_field_audit_unavailable',day,field_state['trackedFields'])
        if cs=='ok' and rs=='ok' and integrity.get('reviewFields',0):
            alert('recovered_field_integrity_review',day,integrity['reviewFields'])
        overdue=sum(1 for e in queue.values() if 21600<=(stamp-F['instant'](e['firstDetectedAt'])).total_seconds())
        if overdue:alert('conflict_open_over_6h',day,overdue)
    # Recent actual stored source observations, not reservation timestamps.
    recent=[]
    for delta in (0,1):
        day=(today+dt.timedelta(days=delta)).isoformat()
        src,ss=P['read_input'](M['read'],dist/'basketball-api'/(day+'.json.gz'),day,'matches')
        at=F['instant'](src.get('checkedAt'))
        if ss=='ok' and src.get('provider')=='API-Basketball' and src.get('source')==B['G']['SOURCE'] and src.get('sourceOnly') is True and src['matches'] and at and at<=stamp:recent.append(at)
    last=max(recent) if recent else None
    report,_=load(data/'api-sports-extra-probe-report.json')
    sports=report.get('sports') if report else None
    collector=sports.get('basketball') if isinstance(sports,dict) else None
    approved=isinstance(collector,dict) and collector.get('mode')=='approved_supplement'
    at=F['instant'](collector.get('attemptedAt')) if approved else None
    recent_attempt=bool(at and 0<=(stamp-at).total_seconds()<=10800)
    if approved and (last is None or (stamp-last).total_seconds()>10800):
        alert('source_observation_stale_or_missing','collector')
    if recent_attempt:
        for k in ('sourceBoard','secondarySourceBoard'):
            report_board=collector.get(k)
            if not isinstance(report_board,dict):continue
            verification=report_board.get('recoveryVerification')
            if isinstance(verification,dict) and verification.get('status') in ('protected_field_validation_failed','canonical_readback_failed'):
                alert(verification['status'],'collector:'+k)
        if collector.get('status')=='failed':alert('collector_failed','collector')
        if collector.get('status')=='stopped' and collector.get('reason') in ('free_plan_headers_unconfirmed','invalid_quota_header','http_429'):
            alert('collector_'+collector['reason'],'collector')
    # Inspect persisted date backoff rather than a stale collector report.
    # Scope and expiration mirror the games collector (today/tomorrow,
    # three hours at most, reset at Bangkok midnight). Never call the API.
    if approved:
        cooldown,cs=load(data/'api-basketball-games-date-cooldown.json')
        if cs not in ('ok','missing'):
            alert('games_date_cooldown_state_unavailable','collector')
        if cs=='ok':
            for delta in (0,1):
                date=(today+dt.timedelta(days=delta)).isoformat()
                entry=cooldown.get(date)
                if not isinstance(entry,dict) or entry.get('reason')!='provider_error_or_invalid_schema':
                    continue
                observed=F['instant'](entry.get('checkedAt'))
                if observed and observed.astimezone(TZ).date()==today and 0<=(stamp-observed).total_seconds()<10800:
                    alert('games_date_response_cooldown',date)
    reservation,_=load(data/'api-basketball-reservation-status.json')
    recorded=F['instant'](reservation.get('recordedAt')) if reservation else None
    if recorded and 0<=(stamp-recorded).total_seconds()<=10800 and reservation.get('status') in ('reservation_git_failed','expired_before_collection'):
        alert(reservation['status'],'reservation')
    proof,_=load(data/'github-readback.json')
    publication=publication_health(proof,stamp)
    if publication['state']=='over_two_hours':alert('previous_public_readback_over_2h','publication')
    elif publication['state']=='unverified':alert('previous_public_readback_unverified','publication')
    if publication['dashboardAssetsVerified'] is False:alert('previous_dashboard_assets_incomplete','publication')
    market_coverage=upcoming_market_coverage(dist,stamp)
    previous,ps=load(path)
    previous_alerts=previous.get('activeAlerts') if previous and previous.get('version')==1 else None
    if ps=='ok' and (not isinstance(previous_alerts,dict) or not F['instant'](previous.get('checkedAt')) or F['instant'](previous['checkedAt'])>stamp):ps='invalid';previous_alerts=None
    if ps not in ('ok','missing'):alert('monitor_state_unavailable','monitor')
    # Do not replay the same warning every hour; all active conditions remain
    # visible in the saved report. Expiring scope is not a verified resolution.
    new_keys=sorted(set(alerts)-set(previous_alerts or {}))
    result={'version':1,'checkedAt':stamp.isoformat(),'scopeDays':days,'lastStoredSourceObservationAt':last.isoformat() if last else None,'collectorAttemptAt':at.isoformat() if recent_attempt else None,'collectorEfficiency':collector_efficiency(collector,stamp),'publicationHealth':publication,'upcomingMarketCoverage':market_coverage,'days':daily,'activeAlerts':alerts,'newAlertKeys':new_keys,'previousStateStatus':ps}
    if ps in ('ok','missing'):M['save'](path,result)
    summary=public_summary(result)
    M['save'](dist/'basketball-api'/'recovery-health.json.gz',summary)
    history_path=dist/'basketball-api'/'recovery-coverage-history.json.gz'
    history,hs=load(history_path)
    if hs in ('ok','missing') and (hs=='missing' or (history.get('schema')==1 and history.get('scope')=='same_day_completed_result_fields' and isinstance(history.get('points'),list) and (at_history:=F['instant'](history.get('checkedAt'))) and at_history<=stamp)):
        M['save'](history_path,coverage_history(history,summary,stamp))
    elif emit:
        print('::warning title=Basketball recovery health::coverage_history_unavailable',flush=True)
    if emit:
        for key in new_keys:
            print('::warning title=Basketball recovery health::'+key,flush=True)
        print('Basketball recovery health: '+str(len(alerts))+' active, '+str(len(new_keys))+' new; zero provider calls',flush=True)
    return result

if __name__=='__main__':
    build()
