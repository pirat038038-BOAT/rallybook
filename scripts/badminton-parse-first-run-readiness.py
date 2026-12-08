"""Read-only first-run readiness for private badminton collection."""
import argparse
import datetime as dt
import json
import pathlib
import runpy
import sqlite3
import tempfile

ROOT=pathlib.Path(__file__).resolve().parent
P=runpy.run_path(str(ROOT/'badminton-parse-daily-plan.py'))
W=P['W']
A=runpy.run_path(str(ROOT/'badminton-parse-match-health.py'))
UTC=dt.timezone.utc
BKK=dt.timezone(dt.timedelta(hours=7))

def readiness(calendar_db,ledger_db,match_db,target,now=None):
    now=now or dt.datetime.now(UTC)
    if now.tzinfo is None or type(target) is not dt.date or not 2000<=target.year<=now.astimezone(BKK).year+1:
        raise ValueError('invalid_scope')
    cal,ledger,match=map(W['private_path'],(calendar_db,ledger_db,match_db))
    paths=(cal,ledger,match)
    for i,x in enumerate(paths):
        for y in paths[:i]:
            if x==y or (x.exists() and y.exists() and x.samefile(y)):
                raise ValueError('distinct_private_paths_required')
    report=dict(targetDate=target.isoformat(),requestsAttempted=0,creditsReserved=0,
                publicationEnabled=False,officialDataImported=False,worldwideCoveragePct=None,
                ledgerStatus='unknown',matchArchiveStatus='unknown',calendarStatus='unknown',
                calendarRefreshEligible=False,estimatedCalendarCredits=0,matchPlanReady=False,
                calendarAgeHours=None,calendarUnknownDateRows=None,calendarRefreshReason=None,
                calendarRefreshBlockReason=None)
    h=P['H']['health'](ledger,now)
    report['ledgerStatus']=h['status']
    report['remainingLocalBudget']=h.get('remainingBudget')
    if not match.exists():
        report['matchArchiveStatus']='initialize_required'
    else:
        try:
            a=A['archive_health'](match,target.isoformat(),now)
            report['matchArchiveStatus']=a['status']
        except (OSError,ValueError,TypeError,KeyError,sqlite3.Error):
            report['matchArchiveStatus']='archive_invalid'
    if not cal.exists():
        report['calendarStatus']='capture_required'
    else:
        try:
            with sqlite3.connect(cal.as_uri()+'?mode=ro',uri=True,timeout=5) as conn:
                conn.execute('BEGIN')
                snapshots=conn.execute('SELECT observed_at,complete,received FROM calendar_snapshots WHERE year=?',(target.year,)).fetchall()
                parsed=[]
                orphan=conn.execute('SELECT 1 FROM calendar_candidates c WHERE c.year=? AND NOT EXISTS (SELECT 1 FROM calendar_snapshots s WHERE s.year=c.year AND s.observed_at=c.observed_at) LIMIT 1',(target.year,)).fetchone()
                if orphan:raise ValueError('orphan_calendar_rows')
                for stamp,complete,received in snapshots:
                    t=dt.datetime.fromisoformat(stamp)
                    if t.tzinfo is None or t>now or complete not in (0,1) or type(received) is not int or received<1:
                        raise ValueError('invalid_calendar_observation')
                    count=conn.execute('SELECT COUNT(*) FROM calendar_candidates WHERE year=? AND observed_at=?',(target.year,stamp)).fetchone()[0]
                    if count<1 or count>received or (complete and count!=received):
                        raise ValueError('invalid_calendar_count')
                    unknown=conn.execute('SELECT COUNT(*) FROM calendar_candidates WHERE year=? AND observed_at=? AND (start_date IS NULL OR end_date IS NULL)',(target.year,stamp)).fetchone()[0]
                    parsed.append((t,complete,unknown))
                if len({t for t,_,_ in parsed})!=len(parsed):
                    raise ValueError('ambiguous_calendar_timestamp')
                report['calendarStatus']='capture_required' if not parsed else ('season_observed' if max(parsed)[1] else 'season_partial')
                if parsed:
                    stamp,_,unknown=max(parsed)
                    report['calendarAgeHours']=round((now-stamp).total_seconds()/3600,2)
                    report['calendarUnknownDateRows']=unknown
                    report['calendarStale']=(now-stamp)>=dt.timedelta(hours=24)
        except (OSError,ValueError,TypeError,sqlite3.Error):
            report['calendarStatus']='archive_invalid'
    reason={'capture_required':'missing_calendar','season_partial':'partial_calendar'}.get(report['calendarStatus'])
    if report['calendarStatus']=='season_observed':
        if report.get('calendarUnknownDateRows',0)>0:
            reason='missing_calendar_dates'
        elif report.get('calendarStale'):
            reason='stale_calendar'
    report['calendarRefreshReason']=reason
    if reason:
        scope=h.get('dueSlots',{}).get(f'calendar:{target.year}',{'due':True})
        report['calendarNextEligibleAt']=scope.get('nextEligibleAt')
        if h['status'] not in ('ledger_ready','budget_exhausted'):blocked='ledger_unavailable'
        elif not now.year-5<=target.year<=now.year+1:blocked='unsupported_provider_year'
        elif h['providerCooldownActive']:blocked='provider_cooldown'
        elif h['unresolvedGuardActive']:blocked='unresolved_attempt'
        elif h['remainingBudget']<1:blocked='monthly_budget'
        elif h['recentAttempts']>=h['minuteCap']:blocked='minute_budget'
        elif not scope['due']:blocked='not_due'
        else:blocked=None
        report.update(calendarRefreshEligible=blocked is None,estimatedCalendarCredits=int(blocked is None),
                      calendarRefreshBlockReason=blocked)
    if report['calendarStatus'] in ('season_observed','season_partial') and report['matchArchiveStatus'] in ('private_archive_observed','no_archived_observations') and h['status'] in ('ledger_ready','budget_exhausted'):
        try:
            plan,_=P['plan'](cal,ledger,target,now,match_db=match,missing_only=True)
            report.update(matchPlanStatus=plan['status'],matchPlanReady=plan['status']=='plan_ready',
                          plannedMatchRequests=plan['plannedRequests'],candidateTournaments=plan.get('candidateTournaments'))
        except (OSError,ValueError,TypeError,KeyError,sqlite3.Error):
            report['matchPlanStatus']='unavailable'
    return report

def self_test():
    now=dt.datetime(2026,12,8,tzinfo=UTC)
    target=now.date()
    C=runpy.run_path(str(ROOT/'badminton-parse-calendar-staging.py'))
    M=runpy.run_path(str(ROOT/'badminton-parse-match-staging.py'))
    B=P['H']['B']
    with tempfile.TemporaryDirectory() as td:
        cal,ledger,match=[pathlib.Path(td)/n for n in ('calendar.sqlite','ledger.sqlite','matches.sqlite')]
        r=readiness(cal,ledger,match,target,now)
        assert r['ledgerStatus']=='ledger_unavailable' and r['matchArchiveStatus']=='initialize_required'
        assert not any(x.exists() for x in (cal,ledger,match))
        B['initialize'](ledger)
        M['initialize'](match)
        r=readiness(cal,ledger,match,target,now)
        assert r['calendarRefreshEligible'] and r['estimatedCalendarCredits']==1 and not r['matchPlanReady']
        assert not cal.exists()
        row=dict(tournament_id=1,tournament_code='00000000-0000-4000-8000-000000000001',
                 tournament_name='Synthetic Open',date_start='2026-12-07',date_end='2026-12-09')
        C['ingest'](cal,dict(status='success',data=dict(year=2026,tournaments=[row],total_tournaments=1)),2026,now,now)
        before=tuple(x.read_bytes() for x in (cal,ledger,match))
        r=readiness(cal,ledger,match,target,now)
        assert r['matchPlanReady'] and r['plannedMatchRequests']==1 and not r['calendarRefreshEligible']
        assert 'Synthetic Open' not in json.dumps(r)
        assert before==tuple(x.read_bytes() for x in (cal,ledger,match))
        later=now+dt.timedelta(hours=24)
        r=readiness(cal,ledger,match,target,later)
        assert r['calendarStale'] and r['calendarAgeHours']==24 and r['calendarRefreshReason']=='stale_calendar'
        assert r['calendarRefreshEligible']
        B['reserve'](ledger,'list_tournaments',later,'calendar:2026')
        r=readiness(cal,ledger,match,target,later)
        assert not r['calendarRefreshEligible'] and r['calendarRefreshBlockReason']=='not_due'
        assert r['calendarNextEligibleAt'] is not None
        newer=later+dt.timedelta(hours=1)
        C['ingest'](cal,dict(status='success',data=dict(year=2026,tournaments=[dict(row,date_end=None)],total_tournaments=1)),2026,newer,newer)
        r=readiness(cal,ledger,match,target,newer)
        assert r['calendarRefreshReason']=='missing_calendar_dates' and r['calendarUnknownDateRows']==1
        assert r['calendarRefreshBlockReason']=='not_due'
        with sqlite3.connect(cal) as conn:conn.execute('UPDATE calendar_snapshots SET received=99')
        assert readiness(cal,ledger,match,target,newer)['calendarStatus']=='archive_invalid'
        assert not readiness(cal,ledger,match,target,newer)['calendarRefreshEligible']
        try:readiness(cal,ledger,ledger,target,now)
        except ValueError:pass
        else:raise AssertionError('path collision accepted')
    print('PASS: first-run readiness, no source writes or provider requests')

def main():
    p=argparse.ArgumentParser()
    p.add_argument('--calendar-db',required=True)
    p.add_argument('--ledger-db',required=True)
    p.add_argument('--match-db',required=True)
    p.add_argument('--date',type=dt.date.fromisoformat)
    p.add_argument('--authorized-private-use',action='store_true',required=True)
    a=p.parse_args()
    try:
        r=readiness(a.calendar_db,a.ledger_db,a.match_db,a.date or dt.datetime.now(BKK).date())
        print(json.dumps(r,sort_keys=True))
        return 0 if r['matchPlanReady'] else 1
    except (OSError,ValueError,TypeError,sqlite3.Error):
        print('Private readiness check unavailable')
        return 1

if __name__=='__main__':
    import sys
    if sys.argv[1:]==['--self-test']:self_test()
    else:sys.exit(main())
