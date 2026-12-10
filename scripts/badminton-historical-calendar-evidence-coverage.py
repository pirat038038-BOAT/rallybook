"""Distinguish retained tournament evidence from present-day freshness; never restamp records."""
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
FIELDS=('tournamentCalendarId','hostCountryCode','hostCity','tournamentLevel','tournamentSeries','venue','prizeMoneyAmount','prizeMoneyWithCurrency')

def audit(boards,day,now,days=30):
    if type(day) is not dt.date or type(days) is not int or not 1<=days<=30 or now.utcoffset() is None or day>now.astimezone(BKK).date():raise ValueError('invalid_scope')
    scope={day-dt.timedelta(days=i) for i in range(1,days+1)}
    if set(boards)-scope:raise ValueError('outside_scope')
    totals=collections.defaultdict(collections.Counter)
    providers=collections.defaultdict(lambda:collections.defaultdict(collections.Counter))
    states=collections.Counter();missing=[];fixtures=0
    def count(row,clock):
        return {c['column']:c['eligible']-c['missing'] for c in Q['Q']['column_gaps']([row],clock.isoformat()) if c['column'] in FIELDS}
    for d in sorted(scope):
        board=boards.get(d)
        if board is None:missing.append(d.isoformat());continue
        Q['audit'](board,None,d,now)
        attempted=Q['Q']['timestamp'](board.get('attemptedAt'))
        for row in board['matches']:
            fixtures+=1
            p=row.get('provider')
            provider=p if p in ('Scores24','Betapilive','AiScore','SportsAPI','Badminton API','BWF import') else 'other'
            retained=row.get('tournamentCalendar')
            checked=Q['Q']['timestamp'](retained.get('checkedAt')) if isinstance(retained,dict) else None
            current=count(row,now)
            historical=None
            # Re-evaluate the exact retained board at its own attempt time;
            # later evidence is not silently backdated or counted as valid.
            if attempted is not None and attempted<=now:
                historical=count(row,attempted)
            if historical is None:state='board_attempt_unusable'
            elif not retained:state='calendar_absent'
            elif checked is None:state='calendar_timestamp_invalid'
            elif checked>attempted:state='calendar_observed_after_board_attempt'
            elif historical['tournamentCalendarId']:
                state='valid_at_board_attempt_and_now' if current['tournamentCalendarId'] else 'valid_at_board_attempt_not_currently_fresh'
            else:state='calendar_not_valid_at_board_attempt'
            states[state]+=1
            for k in FIELDS:
                for bucket in (totals[k],providers[provider][k]):
                    bucket['currentEligible']+=1;bucket['currentAvailable']+=current[k]
                    if historical is not None:
                        bucket['historicalEligible']+=1;bucket['historicalAvailable']+=historical[k]
                        bucket['retainedOnlyAvailable']+=int(historical[k]>current[k])
    def summarize(items):
        return {k:dict(currentFresh=T['target'](v['currentEligible'],v['currentAvailable']),
                       validAtBoardAttempt=T['target'](v['historicalEligible'],v['historicalAvailable']),
                       retainedOnlyAvailable=v['retainedOnlyAvailable']) for k,v in sorted(items.items())}
    assert sum(states.values())==fixtures
    return dict(status='historical_calendar_evidence_coverage',date=day.isoformat(),requestedDates=days,
        observedDates=days-len(missing),missingDates=missing,retainedFixtureOccurrences=fixtures,
        evidenceStates=dict(states),columns=summarize(totals),providers={k:summarize(v) for k,v in sorted(providers.items())},
        freshnessPolicy='existing_calendar_proof_24h_at_each_evaluation_clock',
        historicalEvidenceNotCurrentFreshness=True,actualMetadataWrites=0,productionWrites=0,requestsAttempted=0,publicationEnabled=False)

def stored_report(directory,now,days=30):
    day=now.astimezone(BKK).date()
    try:
        boards={}
        for i in range(1,days+1):
            d=day-dt.timedelta(days=i)
            path=directory/(d.isoformat()+'.json.gz')
            if path.exists():boards[d]=Q['read'](path)
        report=audit(boards,day,now,days)
        return dict(report,checkedAt=now.isoformat())
    except (OSError,ValueError,TypeError,KeyError,OverflowError,EOFError):
        return dict(status='archive_unavailable_or_invalid',date=day.isoformat(),checkedAt=now.isoformat(),
                    requestedDates=days,productionWrites=0,requestsAttempted=0,publicationEnabled=False)

def self_test():
    day=dt.date(2026,12,10);now=dt.datetime(2026,12,10,15,tzinfo=BKK);d=day-dt.timedelta(days=3)
    attempted=dt.datetime.combine(d,dt.time(15),tzinfo=BKK)
    row=dict(id='one',date=d.isoformat(),provider='Scores24',competition='Synthetic Open 2026',country='World',
        tournamentCalendar=dict(id='badmintonapi-tr_test',name='Synthetic Open 2026',provider='Badminton API',
            source='https://badmintonapi.com/documentation/calendar',associationBasis='exact_event_title_season_and_confirmed_date_range',
            checkedAt=(attempted-dt.timedelta(hours=1)).isoformat(),**{'from':d.isoformat(),'to':d.isoformat()},
            city='Test City',hostCountryCode='TH',prizeMoney=dict(amount=0,currency='USD')))
    board=dict(sport='badminton',date=d.isoformat(),attemptedAt=attempted.isoformat(),matches=[row])
    original=json.dumps(board,sort_keys=True)
    r=audit({d:board},day,now,3)
    assert r['observedDates']==1 and len(r['missingDates'])==2
    assert r['evidenceStates']=={'valid_at_board_attempt_not_currently_fresh':1}
    assert r['columns']['hostCity']['validAtBoardAttempt']['available']==1
    assert r['columns']['hostCity']['currentFresh']['available']==0
    assert r['columns']['prizeMoneyWithCurrency']['retainedOnlyAvailable']==1
    later=dict(row,tournamentCalendar=dict(row['tournamentCalendar'],checkedAt=(attempted+dt.timedelta(hours=1)).isoformat()))
    assert audit({d:dict(board,matches=[later])},day,now,3)['evidenceStates']=={'calendar_observed_after_board_attempt':1}
    assert audit({d:dict(board,attemptedAt=None)},day,now,3)['columns']['hostCity']['validAtBoardAttempt']['eligible']==0
    assert json.dumps(board,sort_keys=True)==original
    print('PASS: historical calendar as-of validity versus current freshness, no restamping, zero prize and missing clocks')

def main():
    p=argparse.ArgumentParser()
    p.add_argument('--date',type=dt.date.fromisoformat,required=True)
    p.add_argument('--days',type=int,default=30)
    a=p.parse_args()
    if not 1<=a.days<=30:p.error('days must be 1–30')
    boards={}
    for i in range(1,a.days+1):
        d=a.date-dt.timedelta(days=i)
        path=ROOT/'dist/sports-daily/badminton'/(d.isoformat()+'.json.gz')
        if path.exists():boards[d]=Q['read'](path)
    print(json.dumps(audit(boards,a.date,dt.datetime.now(BKK),a.days),sort_keys=True))

if __name__=='__main__':
    import sys
    if sys.argv[1:]==['--self-test']:self_test()
    else:main()
