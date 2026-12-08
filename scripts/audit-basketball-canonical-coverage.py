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
        reason='attempt_unavailable';completed=candidates=None
        if len(matches)==1:
            r=matches[0];state=r.get('status');error=r.get('error')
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
        result.append({'date':day,'status':reason,'completedSourceRows':completed,'candidateSourceRows':candidates})
    return {'attemptAt':at.isoformat() if fresh else None,'days':result,
            'scope':'latest_board_attempt_not_canonical_coverage'}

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
            'completePct':round(100*c/n,2) if n else None,'providerPriority':provider_priority(measured),'betaBoardBlockers':beta_board_blockers(dist,stamp,days),'days':rows}

if __name__=='__main__':
    print('BASKETBALL_CANONICAL_COVERAGE '+json.dumps(audit(ROOT/'dist',dt.datetime.now(dt.timezone.utc)),ensure_ascii=True))
