"""Private observation-based ranking summaries, never official career records."""
import argparse
import collections
import datetime as dt
import json
import pathlib
import runpy
import sqlite3

ROOT=pathlib.Path(__file__).resolve().parent
T=runpy.run_path(str(ROOT/'badmintonstatistics-ranking-timeline.py'))
BKK=dt.timezone(dt.timedelta(hours=7))
PERIODS=('daily','weekly','monthly','yearly')

def period_key(day,period):
    if period=='daily':return day.isoformat()
    if period=='weekly':
        year,week,_=day.isocalendar()
        return f'{year:04d}-W{week:02d}'
    if period=='monthly':return day.strftime('%Y-%m')
    if period=='yearly':return str(day.year)
    raise ValueError('invalid_period')

def metrics(rows):
    valid=[r for r in rows if r['rank'] is not None]
    first,last=(valid[0],valid[-1]) if valid else (None,None)
    # Do not claim a period-end value if its last snapshot lacks this identity.
    end=rows[-1] if rows else None
    start=rows[0] if rows else None
    contiguous=bool(rows and len(valid)==len(rows))
    def value(row,k):return row[k] if row else None
    return dict(snapshots=len(rows),observed=len(valid),missing=len(rows)-len(valid),
                observationCoveragePct=round(100*len(valid)/len(rows),2) if rows else None,
                firstObservation=value(first,'observedAt'),lastObservation=value(last,'observedAt'),
                bestObservedRank=min((r['rank'] for r in valid),default=None),
                worstObservedRank=max((r['rank'] for r in valid),default=None),
                highestObservedPoints=max((r['points'] for r in valid),default=None),
                lowestObservedPoints=min((r['points'] for r in valid),default=None),
                lastObservedRank=value(last,'rank'),lastObservedPoints=value(last,'points'),
                periodFirstRank=value(start,'rank'),periodFirstPoints=value(start,'points'),
                periodLastRank=value(end,'rank'),periodLastPoints=value(end,'points'),
                rankChange=start['rank']-end['rank'] if contiguous and len(rows)>=2 else None,
                pointsChange=end['points']-start['points'] if contiguous and len(rows)>=2 else None)

def summarize(report,period):
    if period not in PERIODS or report.get('status')!='private_ranking_timeline':
        raise ValueError('invalid_summary_input')
    groups=collections.defaultdict(list)
    rows=report['series']
    for r in rows:
        day=dt.datetime.fromisoformat(r['observedAt']).astimezone(BKK).date()
        groups[period_key(day,period)].append(r)
    return dict(status='private_ranking_period_summary',category=report['category'],period=period,
                timezone='Asia/Bangkok',overall=metrics(rows),
                periods=[dict(period=k,**metrics(v)) for k,v in sorted(groups.items())],
                basis='captured_unified_ranking_observations_only',officialRankingVerified=False,
                careerCoverageVerified=False,publicationEnabled=False,requestsAttempted=0)

def self_test():
    def row(stamp,rank,points):
        return dict(observedAt=stamp,rank=rank,points=points)
    report=dict(status='private_ranking_timeline',category='MS',series=[
        row('2026-11-30T16:00:00+00:00',7,90),
        row('2026-11-30T18:00:00+00:00',5,110),
        row('2026-12-02T00:00:00+00:00',None,None),
        row('2026-12-08T00:00:00+00:00',3,150),
        row('2026-12-09T00:00:00+00:00',4,130)])
    r=summarize(report,'monthly')
    assert [x['period'] for x in r['periods']]==['2026-11','2026-12']
    assert r['overall']['bestObservedRank']==3 and r['overall']['worstObservedRank']==7
    assert r['overall']['observationCoveragePct']==80 and r['overall']['rankChange'] is None
    dec=r['periods'][1]
    assert dec['missing']==1 and dec['periodLastRank']==4 and dec['highestObservedPoints']==150
    assert dec['rankChange'] is None and dec['pointsChange'] is None
    weeks=summarize(report,'weekly')['periods']
    assert weeks[-1]['rankChange']==-1 and weeks[-1]['pointsChange']==-20
    assert period_key(dt.date(2027,1,1),'weekly')=='2026-W53'
    assert summarize(dict(report,series=[]),'yearly')['overall']['bestObservedRank'] is None
    m=metrics(report['series'][:3])
    assert m['periodLastRank'] is None and m['lastObservedRank']==5
    assert not r['officialRankingVerified'] and not r['careerCoverageVerified']
    print('PASS: Bangkok period boundaries, observation extrema, missing rank gaps, no official career claims')

def main():
    p=argparse.ArgumentParser()
    p.add_argument('--db',required=True)
    p.add_argument('--category',choices=sorted(T['CATS']),required=True)
    p.add_argument('--member-id',action='append',required=True)
    p.add_argument('--period',choices=PERIODS,default='monthly')
    p.add_argument('--authorized-private-use',action='store_true',required=True)
    a=p.parse_args()
    try:
        path=T['H']['P']['private_path'](a.db)
        print(json.dumps(summarize(T['timeline'](path,a.category,a.member_id),a.period),sort_keys=True))
        return 0
    except (OSError,ValueError,KeyError,TypeError,sqlite3.Error):
        print('Private ranking period summary unavailable or invalid')
        return 1

if __name__=='__main__':
    import sys
    if sys.argv[1:]==['--self-test']:self_test()
    else:sys.exit(main())
