"""Read-only coverage audit of retained canonical basketball boards.
No network, no writes, no provider rows or identifiers in output.
"""
import datetime as dt
import json
import pathlib
import runpy

ROOT=pathlib.Path(__file__).resolve().parents[1]
H=runpy.run_path(str(ROOT/'scripts/report-basketball-recovery-health.py'))
B=H['B'];M=H['M'];P=H['P'];TZ=H['TZ']

def provider_priority(rows):
    """Prioritize measured gaps by canonical provider, not source blame.
    A primary fixture provider is not necessarily the origin of every field.
    """
    totals={}
    for row in rows:
        groups=row.get('providerGroups')
        if groups is None:continue
        for provider,counts in groups.items():
            dst=totals.setdefault(provider,{})
            for key,value in counts.items():dst[key]=dst.get(key,0)+value
    out=[]
    for provider,counts in totals.items():
        n=sum(counts.values());c=counts.get('complete',0)
        out.append({'provider':provider,'completedRows':n,'completeRows':c,
                    'incompleteRows':n-c,'missingOrInvalidPeriods':counts.get('missing_or_invalid_periods',0),
                    'missingHalves':counts.get('missing_halves',0),
                    'otherReviewRows':n-c-counts.get('missing_or_invalid_periods',0)-counts.get('missing_halves',0)})
    return sorted(out,key=lambda row:(-row['incompleteRows'],row['provider']))

def beta_page_coverage(report,stamp):
    """Validate the latest board's exact page evidence, not world coverage."""
    if not isinstance(report,dict) or report.get('status') not in ('ok','partial'):return None
    n=report.get('pagesExpected');loaded=report.get('pagesLoaded');proofs=report.get('pageProofs')
    if type(n) is not int or not 1<=n<=100 or type(loaded) is not int or not isinstance(proofs,list) or len(proofs)!=loaded:return None
    pages={};retained=set()
    for proof in proofs:
        if not isinstance(proof,dict):return None
        p=proof.get('page');at=H['F']['instant'](proof.get('checkedAt'));old=proof.get('retainedObservation')
        if type(p) is not int or not 1<=p<=n or p in pages or not at or at>stamp or type(old) is not bool:return None
        pages[p]=at
        if old:retained.add(p)
    if 1 not in pages:return None
    missing=sorted(set(range(1,n+1))-set(pages))
    if report.get('missingPages')!=missing or report.get('retainedPages')!=sorted(retained):return None
    advertised=report.get('advertisedMatches');accepted=report.get('matches')
    valid_rows=all(type(v) is int and v>=0 for v in (advertised,accepted))
    return {'expectedPages':n,'loadedPages':loaded,'nonFallbackPages':loaded-len(retained),
            'retainedPages':len(retained),'missingPages':len(missing),'loadedPct':round(100*loaded/n,2),
            'advertisedRows':advertised if valid_rows else None,'acceptedRows':accepted if valid_rows else None,
            'advertisedShortfall':max(0,advertised-accepted) if valid_rows else None,
            'oldestPageAt':min(pages.values()).isoformat(),'newestPageAt':max(pages.values()).isoformat(),
            'scope':'dated_board_pages_not_worldwide_fixture_coverage'}

def beta_board_blockers(dist,stamp,days):
    """Latest exact-date board attempts, not new source observations."""
    index,status=H['load'](dist/'sports-daily'/'index.json')
    sports=index.get('sports') if isinstance(index,dict) else None
    board=sports.get('basketball') if isinstance(sports,dict) else None
    at=H['F']['instant'](board.get('lastAttemptAt')) if isinstance(board,dict) else None
    reports=board.get('sources') if isinstance(board,dict) else None
    fresh=bool(at and 0<=(stamp-at).total_seconds()<=10800 and isinstance(reports,list))
    result=[]
    for day in sorted(days):
        matches=[r for r in reports if isinstance(r,dict) and r.get('provider')=='Betapilive' and r.get('date')==day] if fresh else []
        reason='attempt_unavailable';completed=candidates=None;page_coverage=None
        if len(matches)==1:
            r=matches[0];state=r.get('status');error=r.get('error');page_coverage=beta_page_coverage(r,stamp)
            if state=='failed' and error=='Conservative source request budget reached; deferred to next hour':reason='shared_hourly_budget'
            elif state=='failed' and isinstance(error,str) and (error.startswith('Source frequency limit; retry after ') or error.startswith('Source returned HTTP 429')):reason='provider_cooldown'
            elif state=='failed':reason='board_failed'
            elif state in ('ok','partial'):
                evidence=r.get('periodEvidence')
                reason='period_evidence_unavailable'
                if isinstance(evidence,dict) and evidence.get('scope')=='accepted_completed_board_rows':
                    n,c,z=evidence.get('completedRows'),evidence.get('candidateRows'),evidence.get('noCandidateRows')
                    if all(type(v) is int and v>=0 for v in (n,c,z)) and n==c+z:
                        completed,candidates=n,c
                        reason='schema_review_needed' if c else 'no_period_candidate' if n else 'no_completed_observations'
        elif len(matches)>1:reason='ambiguous_board_attempt'
        result.append({'date':day,'status':reason,'completedSourceRows':completed,'candidateSourceRows':candidates,'pageCoverage':page_coverage})
    return {'attemptAt':at.isoformat() if fresh else None,'days':result,
            'scope':'latest_board_attempt_not_canonical_coverage'}

def fixture_calendar(dist,stamp,days=None):
    """Audit actual daily fixture archive, not worldwide fixture coverage."""
    today=stamp.astimezone(TZ).date()
    if days is None:days=[(today+dt.timedelta(days=n)).isoformat() for n in range(-1,8)]
    idx,_=H['load'](dist/'sports-daily'/'index.json')
    sports=idx.get('sports') if isinstance(idx,dict) else None
    sport=sports.get('basketball') if isinstance(sports,dict) else None
    entries=sport.get('dates') if isinstance(sport,dict) else None
    result=[]
    for day in sorted(set(days)):
        board,status=P['read_input'](M['read'],dist/'sports-daily'/'basketball'/(day+'.json.gz'),day,'matches')
        entry=entries.get(day) if isinstance(entries,dict) else None
        indexed=entry.get('matches') if isinstance(entry,dict) else None
        if type(indexed) is not int or indexed<0:indexed=None
        row={'date':day,'boardStatus':status,'indexedRows':indexed,'fixtureRows':None,
             'indexReconciled':None,'statusCounts':None,'identityReviewRows':None,
             'knownKickoffRows':None,'pastScheduledRows':None,'pastScheduledByProvider':None,'attemptAt':None,'attemptAgeMinutes':None}
        if status=='ok':
            matches=board['matches'];ids={}
            for m in matches:
                if isinstance(m,dict) and isinstance(m.get('id'),str) and m['id']:
                    ids[m['id']]=ids.get(m['id'],0)+1
            states={};past_by_provider={};review=known=past=0
            for m in matches:
                if not isinstance(m,dict) or not isinstance(m.get('id'),str) or ids.get(m['id'])!=1 or m.get('date')!=day:
                    review+=1;continue
                state=m.get('status')
                if state not in ('scheduled','live','completed','postponed','cancelled','abandoned','unconfirmed'):state='unknown'
                states[state]=states.get(state,0)+1
                start=H['F']['instant'](m.get('start'))
                if start and start.astimezone(TZ).date().isoformat()==day:
                    known+=1
                    if state=='scheduled' and start<stamp:
                        past+=1
                        provider=m.get('provider')
                        if provider not in ('ESPN','Scores24','AiScore','Betapilive','API-Basketball'):provider='Other/unknown'
                        past_by_provider[provider]=past_by_provider.get(provider,0)+1
            at=H['F']['instant'](board.get('attemptedAt'))
            row.update(fixtureRows=len(matches),indexReconciled=len(matches)==indexed if indexed is not None else None,
                       statusCounts=dict(sorted(states.items())),identityReviewRows=review,
                       knownKickoffRows=known,pastScheduledRows=past,pastScheduledByProvider=dict(sorted(past_by_provider.items())),
                       attemptAt=at.isoformat() if at and at<=stamp else None,
                       attemptAgeMinutes=round((stamp-at).total_seconds()/60,1) if at and at<=stamp else None)
        result.append(row)
    return {'scope':'retained_daily_fixture_archive_not_worldwide_coverage','days':result}

def recovery_plan(rows):
    """Prioritize verified result gaps without authorizing provider requests."""
    plan=[]
    for row in rows:
        n,c=row.get('completedRows'),row.get('completeRows')
        if row.get('boardStatus')!='ok' or type(n) is not int or type(c) is not int or not 0<=c<=n or not n:
            continue
        needed=max(0,(95*n+99)//100-c)
        if not needed:
            continue
        preview=row.get('retainedPreview')
        extra=preview.get('additionalCompleteRows') if isinstance(preview,dict) and preview.get('status')=='preview_verified' else None
        if type(extra) is not int or not 0<=extra<=n-c:
            extra=None
        plan.append({'date':row['date'],'additionalCompleteRowsTo95':needed,
                     'verifiedPreviewRows':extra,
                     'remainingAfterPreview':max(0,needed-extra) if extra is not None else None,
                     'nextStep':'review_retained_preview' if extra else 'review_source_gaps',
                     'saved':False})
    return sorted(plan,key=lambda r:(-r['additionalCompleteRowsTo95'],r['date']))

def audit(dist,stamp,days=None):
    today=stamp.astimezone(TZ).date()
    if days is None:
        days=[(today-dt.timedelta(days=i)).isoformat() for i in (2,1,0)]
    if len(days)!=len(set(days)):
        raise ValueError('duplicate_dates')
    runner=runpy.run_path(str(ROOT/'scripts/backfill-basketball-retained-results.py'))['run']
    rows=[]
    for day in sorted(days):
        if dt.date.fromisoformat(day).isoformat()!=day:
            raise ValueError('invalid_date')
        board,status=P['read_input'](M['read'],dist/'sports-daily'/'basketball'/(day+'.json.gz'),day,'matches')
        c=B['result_completeness'](board['matches'],day) if status=='ok' else {}
        rows.append({'date':day,'boardStatus':status,'completedRows':c.get('completedRows'),
                     'completeRows':c.get('completeRows'),'completePct':c.get('completePct'),
                     'gapCounts':H['gap_counts'](c),'providerGroups':c.get('providerGroups'),'retainedPreview':H['retained_preview'](dist,day,stamp,c,runner)})
    measured=[r for r in rows if r['boardStatus']=='ok' and type(r['completedRows']) is int and type(r['completeRows']) is int]
    n=sum(r['completedRows'] for r in measured);c=sum(r['completeRows'] for r in measured)
    return {'scope':'retained_canonical_completed_results','checkedAt':stamp.isoformat(),
            'measuredDays':len(measured),'requestedDays':len(rows),
            'completedRows':n if measured else None,'completeRows':c if measured else None,
            'completePct':round(100*c/n,2) if n else None,'providerPriority':provider_priority(measured),'betaBoardBlockers':beta_board_blockers(dist,stamp,days),'fixtureCalendar':fixture_calendar(dist,stamp),'apiLeagueCoverage':runpy.run_path(str(ROOT/'scripts/api-basketball-league-capabilities.py'))['observed_scope_coverage'](dist,stamp,days),'days':rows,'recoveryPlan':recovery_plan(rows)}

if __name__=='__main__':
    print('BASKETBALL_CANONICAL_COVERAGE '+json.dumps(audit(ROOT/'dist',dt.datetime.now(dt.timezone.utc)),ensure_ascii=True))
