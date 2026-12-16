"""Daily quality monitor: retained date trends and current observation freshness, no writes."""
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
FRESH=('priceA','priceB','freshVerifiedWinner')
# Include every audited non-price column in the weighted baseline.
# Fresh prices belong to their own observation time, not a multi-day average.
def target_columns(columns):
    return {c['column']:T['target'](c['eligible'],c['available']) for c in columns}

def summarize(columns):
    measured=[c for c in columns.values() if c['targetMet'] is not None]
    return dict(measuredColumns=len(measured),passedColumns=sum(c['targetMet'] is True for c in measured),
        belowTargetColumns=sum(c['targetMet'] is False for c in measured),
        notApplicableColumns=len(columns)-len(measured),
        additionalCellsTo90=sum(c['additionalRequired'] for c in measured),
        allMeasuredColumnsMet=all(c['targetMet'] for c in measured) if measured else None)

def stamp(value):
    if not isinstance(value,str):return None
    try:
        t=dt.datetime.fromisoformat(value)
        return t if t.utcoffset() is not None else None
    except (ValueError,OverflowError):return None

def monitor(boards,sidecars,day,now,days=7):
    if type(day) is not dt.date or not 2<=days<=14 or now.utcoffset() is None or day>now.astimezone(BKK).date():raise ValueError('invalid_scope')
    dates=[day-dt.timedelta(days=i) for i in range(days-1,-1,-1)]
    if set(boards)-set(dates) or set(sidecars)-set(dates):raise ValueError('outside_scope')
    daily=[];history=collections.defaultdict(lambda:collections.Counter())
    unavailable=collections.Counter();current=None
    for date in dates:
        board=boards.get(date)
        if board is None:
            daily.append(dict(date=date.isoformat(),status='board_missing'))
            unavailable['board_missing']+=1;continue
        attempted=stamp(board.get('attemptedAt')) if isinstance(board,dict) else None
        # Historical prices are evaluated relative to the retained board's
        # own attempt, not the current wall clock. Never invent a timestamp.
        if attempted is None or attempted>now:
            daily.append(dict(date=date.isoformat(),status='invalid_board_attempt_timestamp'))
            unavailable['invalid_board_attempt_timestamp']+=1;continue
        effective=now if date==day else attempted
        try:
            report=Q['audit'](board,sidecars.get(date),date,effective)
        except ValueError:
            daily.append(dict(date=date.isoformat(),status='invalid_daily_board'))
            unavailable['invalid_daily_board']+=1;continue
        cols=target_columns(report['columns'])
        groups=[dict(category=g['category'],fixtureRows=g['rows'],columns=target_columns(g['columns']),
            targetSummary=summarize(target_columns(g['columns']))) for g in report['categories']]
        summary=summarize(cols)
        hourly_health=Q['dated_board_health'](board,date,effective,max_age_minutes=60)
        if date==day:
            current=dict(boardAgeSeconds=int((now-attempted).total_seconds()),fixtureRows=report['rows'],
                boardAttemptedAt=attempted.isoformat(),rankSidecar=report['rankSidecar'],
                columns=cols,targetSummary=summary,categories=groups,datedBoardHealth=report['datedBoardHealth'],
                hourlyDatedBoardHealth=hourly_health,
                providers=[dict(provider=p['provider'],fixtureRows=p['rows'],
                    columns=target_columns(p['columns']),targetSummary=summarize(target_columns(p['columns']))) for p in report['providers']])
        daily.append(dict(date=date.isoformat(),status='observed',fixtureRows=report['rows'],
            boardAttemptedAt=attempted.isoformat(),evaluatedAt=effective.isoformat(),rankSidecar=report['rankSidecar'],
            columns=cols,targetSummary=summary,datedBoardHealth=report['datedBoardHealth'],hourlyDatedBoardHealth=hourly_health,
            categories=[dict(category=g['category'],fixtureRows=g['fixtureRows'],targetSummary=g['targetSummary']) for g in groups]))
        if date!=day:
            for k,c in cols.items():
                if k in FRESH:continue
                history[k]['eligible']+=c['eligible'];history[k]['available']+=c['available']
    baseline={k:T['target'](v['eligible'],v['available']) for k,v in history.items()}
    flags=[]
    if current is None:flags.append(dict(code='current_board_unavailable'))
    else:
        if current['boardAgeSeconds']>3600:flags.append(dict(code='board_attempt_older_than_one_hour',ageSeconds=current['boardAgeSeconds']))
        if not current['fixtureRows']:flags.append(dict(code='empty_stored_board_not_global_no_matches'))
        if current['datedBoardHealth']['status']!='fresh_dated_board':
            flags.append(dict(code='no_verified_fresh_dated_provider_board'))
        # The existing 90-minute audit grace window must not mask a missed
        # hourly provider refresh, even if the archive was just rewritten.
        hourly=current['hourlyDatedBoardHealth']
        if not hourly['freshProviders']:
            flags.append(dict(code='no_verified_provider_observation_within_hour'))
        for provider in hourly['staleProviders']:
            flags.append(dict(code='provider_observation_older_than_one_hour',provider=provider,
                ageSeconds=hourly['providerObservationAgeSeconds'][provider]))
        for g in current['categories']:
            if g['targetSummary']['belowTargetColumns']:
                flags.append(dict(code='discipline_below_target',category=g['category'],
                    belowTargetColumns=g['targetSummary']['belowTargetColumns'],
                    additionalCellsTo90=g['targetSummary']['additionalCellsTo90']))
        if current['rankSidecar']!='observed':flags.append(dict(code='rank_sidecar_unavailable',state=current['rankSidecar']))
        for name,col in current['columns'].items():
            if col['targetMet'] is False:flags.append(dict(code='column_below_target',column=name,additionalRequired=col['additionalRequired']))
            prior=baseline.get(name)
            # Different dates have different populations, so this is a
            # comparison signal only, not evidence of same-fixture data loss.
            if prior and prior['eligible'] and col['eligible'] and prior['coveragePct']-col['coveragePct']>=10:
                flags.append(dict(code='below_prior_date_weighted_coverage',column=name,
                    differencePercentagePoints=round(col['coveragePct']-prior['coveragePct'],2)))
    return dict(status='retained_badminton_daily_quality_monitor',date=day.isoformat(),checkedAt=now.isoformat(),
        requestedDates=days,observedDates=sum(r['status']=='observed' for r in daily),unavailableDates=dict(unavailable),
        current=current,priorDateWeightedCoverage=baseline,priorDateWeightedTargetSummary=summarize(baseline),
        dateReports=daily,flags=flags,worldwideCoveragePct=None,
        historicalPricesExcludedFromWeightedBaseline=True,comparisonScope='different_retained_date_populations_not_same_fixture_regression',
        boardAttemptFreshnessNotIndividualProviderFreshness=True,requestsAttempted=0,productionWrites=0,publicationEnabled=False)

def forward_monitor(boards,sidecars,day,now,horizon=14):
    if type(day) is not dt.date or day!=now.astimezone(BKK).date() or not 1<=horizon<=14 or now.utcoffset() is None:
        raise ValueError('invalid_forward_scope')
    dates=[day+dt.timedelta(days=i) for i in range(horizon+1)]
    if set(boards)-set(dates) or set(sidecars)-set(dates):raise ValueError('outside_scope')
    output=[];totals=collections.Counter()
    for offset,date in enumerate(dates):
        # Policy targets, not guarantees: near-term dates have the
        # strictest source observation SLA. Never equate a write with a read.
        age_limit=3600 if offset<=1 else 8*3600 if offset<=7 else 24*3600
        entry=dict(date=date.isoformat(),offset=offset,sourceAgeLimitSeconds=age_limit)
        board=boards.get(date)
        if board is None:
            entry.update(status='board_missing',fixtureRows=None,sourceWithinTarget=False)
        else:
            try:
                report=Q['audit'](board,sidecars.get(date),date,now)
                attempted=stamp(board.get('attemptedAt'))
                if attempted is None or attempted>now:raise ValueError('invalid_attempt')
                cols=target_columns(report['columns'])
                ages=report['datedBoardHealth']['providerObservationAgeSeconds']
                within=sorted(p for p,a in ages.items() if 0<=a<=age_limit)
                entry.update(status='stored_rows' if report['rows'] else 'empty_stored_board',
                    fixtureRows=report['rows'],boardAgeSeconds=int((now-attempted).total_seconds()),
                    providerObservationAgeSeconds=ages,providersWithinTarget=within,
                    sourceWithinTarget=bool(within),columns=cols,targetSummary=summarize(cols),
                    categories=[dict(category=g['category'],fixtureRows=g['rows'],
                        targetSummary=summarize(target_columns(g['columns']))) for g in report['categories']])
            except (ValueError,TypeError,KeyError,OverflowError):
                entry.update(status='invalid_board',fixtureRows=None,sourceWithinTarget=False)
        totals[entry['status']]+=1
        totals['sourceWithinTarget']+=int(entry['sourceWithinTarget'])
        output.append(entry)
    return dict(status='badminton_forward_coverage_monitor',date=day.isoformat(),checkedAt=now.isoformat(),
        horizonDays=horizon,requestedDates=len(dates),dateStates=dict(totals),
        datesWithSourceWithinTarget=totals['sourceWithinTarget'],dateReports=output,
        priorityDates=[d['date'] for d in output if not d['sourceWithinTarget']],
        worldwideCoveragePct=None,requestsAttempted=0,productionWrites=0,publicationEnabled=False)

def self_test():
    now=dt.datetime(2026,12,10,15,tzinfo=BKK);day=now.date();old=day-dt.timedelta(days=1)
    def board(d,gender,attempt):
        return dict(sport='badminton',date=d.isoformat(),attemptedAt=attempt.isoformat(),matches=[
            dict(id='one',date=d.isoformat(),provider='Scores24',aId='a',bId='b',
                a='Test Alpha',b='Test Beta',start=d.isoformat()+'T20:00:00+07:00',
                gender=gender,discipline='singles')])
    boards={day:board(day,None,now-dt.timedelta(hours=2)),old:board(old,'men',now-dt.timedelta(days=1))}
    before=json.dumps(list(boards.values()),sort_keys=True)
    r=monitor(boards,{},day,now,3)
    assert r['observedDates']==2 and r['unavailableDates']=={'board_missing':1}
    assert r['priorDateWeightedCoverage']['category']['coveragePct']==100
    assert r['current']['columns']['category']['coveragePct']==0
    assert any(f['code']=='board_attempt_older_than_one_hour' for f in r['flags'])
    assert any(f['code']=='below_prior_date_weighted_coverage' and f['column']=='category' for f in r['flags'])
    assert not set(FRESH)&set(r['priorDateWeightedCoverage'])
    assert set(r['priorDateWeightedCoverage'])==set(r['current']['columns'])-set(FRESH)
    assert 'venue' in r['priorDateWeightedCoverage'] and 'game3' in r['priorDateWeightedCoverage']
    assert r['current']['targetSummary']['measuredColumns']+r['current']['targetSummary']['notApplicableColumns']==len(r['current']['columns'])
    assert sum(g['fixtureRows'] for g in r['current']['categories'])==1
    assert any(f['code']=='discipline_below_target' and f['category']=='unknown' for f in r['flags'])
    assert any(f['code']=='no_verified_fresh_dated_provider_board' for f in r['flags'])
    source=dict(provider='Scores24',date=day.isoformat(),scope='board',status='ok',matches=1,
        checkedAt=(now-dt.timedelta(minutes=75)).isoformat())
    fresh_attempt=dict(boards[day],attemptedAt=now.isoformat(),sourceHealth=[source])
    hourly=monitor({day:fresh_attempt},{},day,now,2)
    assert hourly['current']['datedBoardHealth']['freshProviders']==['Scores24']
    assert hourly['current']['hourlyDatedBoardHealth']['freshProviders']==[]
    assert any(f['code']=='provider_observation_older_than_one_hour' and f['ageSeconds']==4500 for f in hourly['flags'])
    assert not any(f['code']=='board_attempt_older_than_one_hour' for f in hourly['flags'])
    empty=monitor({day:dict(boards[day],matches=[])},{},day,now,2)
    assert empty['current']['targetSummary']['allMeasuredColumnsMet'] is None
    assert any(f['code']=='empty_stored_board_not_global_no_matches' for f in empty['flags'])
    assert monitor({day:dict(boards[day],matches=[boards[day]['matches'][0]]*2)},{},day,now,2)['unavailableDates']['invalid_daily_board']==1
    # Weighted counts, not an average of percentages: 9/10 across two days.
    older=old-dt.timedelta(days=1)
    many=board(older,'men',now-dt.timedelta(days=2))
    many['matches']=[dict(many['matches'][0],id=str(i),gender='men' if i<8 else None) for i in range(9)]
    weighted=monitor({**boards,older:many},{},day,now,3)
    assert weighted['priorDateWeightedCoverage']['category']['coveragePct']==90
    assert weighted['priorDateWeightedCoverage']['category']['targetMet'] is True
    assert monitor({}, {},day,now,2)['flags']==[{'code':'current_board_unavailable'}]
    assert monitor({day:board(day,'men',now+dt.timedelta(hours=1))},{},day,now,2)['unavailableDates']['invalid_board_attempt_timestamp']==1
    assert json.dumps(list(boards.values()),sort_keys=True)==before and 'Test Alpha' not in json.dumps(r)
    tomorrow=day+dt.timedelta(days=1);near=day+dt.timedelta(days=2);far=day+dt.timedelta(days=14)
    def future_board(d,age,n=1):
        b=board(d,'men',now)
        if not n:b['matches']=[]
        b['sourceHealth']=[dict(provider='Scores24',date=d.isoformat(),scope='board',status='ok',matches=n,
            checkedAt=(now-dt.timedelta(hours=age)).isoformat())]
        return b
    forward=forward_monitor({day:future_board(day,2),tomorrow:future_board(tomorrow,0.5),
        near:future_board(near,7,0),far:future_board(far,23)}, {},day,now)
    assert forward['requestedDates']==15 and forward['datesWithSourceWithinTarget']==3
    assert forward['dateReports'][0]['sourceWithinTarget'] is False
    assert forward['dateReports'][1]['sourceWithinTarget'] is True
    assert forward['dateReports'][2]['status']=='empty_stored_board'
    assert forward['dateReports'][2]['targetSummary']['allMeasuredColumnsMet'] is None
    assert forward['dateReports'][3]['status']=='board_missing'
    assert forward['dateReports'][14]['sourceWithinTarget'] is True
    assert forward['worldwideCoveragePct'] is None
    print('PASS: retained date coverage, forward D+14, missing dates, source freshness, weighted denominators and no writes')

def main():
    p=argparse.ArgumentParser()
    p.add_argument('--date',type=dt.date.fromisoformat,required=True)
    p.add_argument('--days',type=int,default=7)
    p.add_argument('--forward',type=int,metavar='HORIZON_DAYS')
    a=p.parse_args()
    if not 2<=a.days<=14:p.error('days must be 2–14')
    boards={};sidecars={}
    if a.forward is not None and not 1<=a.forward<=14:p.error('forward horizon must be 1–14')
    for i in range(a.days if a.forward is None else a.forward+1):
        d=a.date+dt.timedelta(days=i if a.forward is not None else -i)
        name=d.isoformat()+'.json.gz'
        bp=ROOT/'dist/sports-daily/badminton'/name
        rp=ROOT/'dist/sports-detail/badminton/ranks'/name
        if bp.exists():boards[d]=Q['read'](bp)
        if rp.exists():sidecars[d]=Q['read'](rp)
    now=dt.datetime.now(BKK)
    result=monitor(boards,sidecars,a.date,now,a.days) if a.forward is None else forward_monitor(boards,sidecars,a.date,now,a.forward)
    print(json.dumps(result,sort_keys=True))

if __name__=='__main__':
    import sys
    if sys.argv[1:]==['--self-test']:self_test()
    else:main()
