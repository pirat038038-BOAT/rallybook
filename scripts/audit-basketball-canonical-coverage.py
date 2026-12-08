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
            'completePct':round(100*c/n,2) if n else None,'providerPriority':provider_priority(measured),'days':rows}

if __name__=='__main__':
    print('BASKETBALL_CANONICAL_COVERAGE '+json.dumps(audit(ROOT/'dist',dt.datetime.now(dt.timezone.utc)),ensure_ascii=True))
