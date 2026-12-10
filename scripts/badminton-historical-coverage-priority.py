"""Rank retained historical date/provider gaps without network or production mutation."""
import argparse
import collections
import datetime as dt
import json
import pathlib
import runpy

ROOT=pathlib.Path(__file__).resolve().parents[1]
Q=runpy.run_path(str(ROOT/'scripts/badminton-daily-column-check.py'))
T=runpy.run_path(str(ROOT/'scripts/badminton-coverage-target-plan.py'))
BKK=Q['BKK']
# Exclude active-market freshness, and do not double count individual
# game cells alongside full game-series completeness.
GROUPS={'category':('category',),'round':('round',),
        'gameScores':('gameScores',),'ranking':('rankA','rankB','rankPointsA','rankPointsB'),
        'tournament':('tournamentCalendarId','hostCountryCode','hostCity','tournamentLevel','tournamentSeries','venue','prizeMoneyWithCurrency')}
def plan(boards,sidecars,day,now,days=30):
    if type(day) is not dt.date or type(days) is not int or not 1<=days<=30 or now.utcoffset() is None or day>now.astimezone(BKK).date():raise ValueError('invalid_scope')
    scope={day-dt.timedelta(days=i) for i in range(1,days+1)}
    if set(boards)-scope or set(sidecars)-scope:raise ValueError('outside_scope')
    totals=collections.defaultdict(collections.Counter)
    provider_totals=collections.defaultdict(lambda:collections.defaultdict(collections.Counter))
    queue=[];missing=[];observed=0;fixtures=0
    for d in sorted(scope):
        if d not in boards or boards[d] is None:
            missing.append(d.isoformat());continue
        doc=boards[d]
        report=Q['audit'](doc,sidecars.get(d),d,now)
        observed+=1;fixtures+=report['rows']
        for c in report['columns']:
            totals[c['column']].update(eligible=c['eligible'],available=c['available'])
        for p in report['providers']:
            cols={c['column']:c for c in p['columns']}
            for k,c in cols.items():provider_totals[p['provider']][k].update(eligible=c['eligible'],available=c['available'])
            for name,fields in GROUPS.items():
                # Count each deficient cell once, not unique fixtures. This
                # is demand only; no provider capability is assumed.
                gaps={k:T['target'](cols[k]['eligible'],cols[k]['available']) for k in fields}
                deficit=sum(c['additionalRequired'] for c in gaps.values())
                if deficit:
                    queue.append(dict(date=d.isoformat(),provider=p['provider'],group=name,
                        fixtureRows=p['rows'],additionalCellsForDateProvider90Pct=deficit,
                        missingCells=sum(c['eligible']-c['available'] for c in gaps.values()),
                        columns=gaps))
    wanted={k for fields in GROUPS.values() for k in fields}
    def summarize(cols):return {k:T['target'](v['eligible'],v['available']) for k,v in sorted(cols.items()) if k in wanted}
    columns=summarize(totals)
    providers={p:summarize(v) for p,v in sorted(provider_totals.items())}
    for k,c in columns.items():
        for field in ('eligible','available'):
            if sum(v[k][field] for v in providers.values())!=c[field]:raise ValueError('partition_mismatch')
    queue.sort(key=lambda q:(-q['additionalCellsForDateProvider90Pct'],q['date'],q['provider'],q['group']))
    return dict(status='historical_badminton_coverage_priority',date=day.isoformat(),requestedDates=days,
        observedDates=observed,missingDates=missing,retainedFixtureOccurrences=fixtures,
        columns=columns,providers=providers,priorityQueue=queue,
        queueCount=len(queue),targetPct=90,scope='retained_prior_dates_not_worldwide_or_unique_global_fixtures',
        priorityBasis='date_provider_cell_deficit_not_request_plan_or_recoverability',
        marketFreshnessExcluded=True,actualRankWrites=0,productionWrites=0,requestsAttempted=0,publicationEnabled=False)

def self_test():
    day=dt.date(2026,12,10);now=dt.datetime(2026,12,10,15,tzinfo=BKK)
    d=day-dt.timedelta(days=1)
    row=dict(id='one',date=d.isoformat(),provider='Scores24',gender='men',discipline='singles',
        a='Test Alpha',b='Test Beta',aId='a',bId='b',start=d.isoformat()+'T20:00:00+07:00')
    board=dict(sport='badminton',date=d.isoformat(),matches=[row])
    before=json.dumps(board,sort_keys=True)
    r=plan({d:board},{},day,now,3)
    assert r['observedDates']==1 and len(r['missingDates'])==2 and r['retainedFixtureOccurrences']==1
    assert r['columns']['rankA']['additionalRequired']==1 and r['columns']['category']['additionalRequired']==0
    assert r['priorityQueue'][0]['group']=='tournament'
    assert not set(('priceA','priceB','game1'))&set(r['columns'])
    assert r['providers']['Scores24']['rankB']['eligible']==1
    assert plan({}, {},day,now,1)['priorityQueue']==[]
    assert json.dumps(board,sort_keys=True)==before and 'Test Alpha' not in json.dumps(r)
    print('PASS: historical weighted cell coverage, provider partitions, missing dates and bounded priority queue')

def main():
    p=argparse.ArgumentParser()
    p.add_argument('--date',type=dt.date.fromisoformat,required=True)
    p.add_argument('--days',type=int,default=30)
    a=p.parse_args()
    if not 1<=a.days<=30:p.error('days must be 1–30')
    boards={};sidecars={}
    for i in range(1,a.days+1):
        d=a.date-dt.timedelta(days=i);name=d.isoformat()+'.json.gz'
        bp=ROOT/'dist/sports-daily/badminton'/name
        rp=ROOT/'dist/sports-detail/badminton/ranks'/name
        if bp.exists():boards[d]=Q['read'](bp)
        if rp.exists():sidecars[d]=Q['read'](rp)
    print(json.dumps(plan(boards,sidecars,a.date,dt.datetime.now(BKK),a.days),sort_keys=True))

if __name__=='__main__':
    import sys
    if sys.argv[1:]==['--self-test']:self_test()
    else:main()
