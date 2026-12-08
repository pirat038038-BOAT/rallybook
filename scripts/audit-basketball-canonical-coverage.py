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
                     'gapCounts':H['gap_counts'](c),'retainedPreview':H['retained_preview'](dist,day,stamp,c,runner)})
    measured=[r for r in rows if r['boardStatus']=='ok' and type(r['completedRows']) is int and type(r['completeRows']) is int]
    n=sum(r['completedRows'] for r in measured);c=sum(r['completeRows'] for r in measured)
    return {'scope':'retained_canonical_completed_results','checkedAt':stamp.isoformat(),
            'measuredDays':len(measured),'requestedDays':len(rows),
            'completedRows':n if measured else None,'completeRows':c if measured else None,
            'completePct':round(100*c/n,2) if n else None,'days':rows}

if __name__=='__main__':
    print('BASKETBALL_CANONICAL_COVERAGE '+json.dumps(audit(ROOT/'dist',dt.datetime.now(dt.timezone.utc)),ensure_ascii=True))
