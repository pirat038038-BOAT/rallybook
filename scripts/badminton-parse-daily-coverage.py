"""Private read-only calendar-to-match archive scope coverage; not world match coverage."""
import argparse
import datetime as dt
import json
import pathlib
import runpy
import sqlite3
import tempfile
import uuid

ROOT=pathlib.Path(__file__).resolve().parents[1]
S=runpy.run_path(str(ROOT/'scripts/badminton-parse-match-staging.py'))
UTC=dt.timezone.utc
BKK=dt.timezone(dt.timedelta(hours=7))

def readonly(path):
    return sqlite3.connect(pathlib.Path(path).resolve().as_uri()+'?mode=ro',uri=True,timeout=10)

def coverage(calendar_db,match_db,target,now=None):
    now=now or dt.datetime.now(UTC)
    if now.tzinfo is None or type(target) is not dt.date or not 2000<=target.year<=now.astimezone(BKK).year+1:
        raise ValueError('invalid_target')
    report=dict(targetDate=target.isoformat(),timezone='Asia/Bangkok',checkedAt=now.astimezone(UTC).isoformat(),
        requestsAttempted=0,publicationEnabled=False,officialDataImported=False,
        worldwideMatchCoveragePct=None,confirmedMatchCount=None,calendarScopeCoveragePct=None)
    active=set()
    incomplete=0
    partial=[]
    boards={}
    with readonly(calendar_db) as cal:
        cal.execute('BEGIN')
        for year,stamp,complete,received in cal.execute('SELECT year,observed_at,complete,received FROM calendar_snapshots WHERE year IN (?,?)',(target.year-1,target.year)):
            observed=dt.datetime.fromisoformat(stamp)
            if observed.tzinfo is None or observed>now:
                raise ValueError('invalid_calendar_observation')
            if year not in boards or observed>boards[year][0]:
                boards[year]=(observed,stamp,complete,received)
        if target.year not in boards:
            return dict(report,status='missing_current_season')
        for year,(_,stamp,complete,received) in boards.items():
            rows=cal.execute('SELECT tournament_code,start_date,end_date FROM calendar_candidates WHERE year=? AND observed_at=?',(year,stamp)).fetchall()
            if complete not in (0,1) or received<len(rows) or (complete and received!=len(rows)):
                raise ValueError('invalid_calendar_snapshot')
            if not complete:
                partial.append(year)
            for raw,start,end in rows:
                code=str(uuid.UUID(raw)).upper()
                if start is None or end is None:
                    incomplete+=1
                    continue
                first,last=dt.date.fromisoformat(start),dt.date.fromisoformat(end)
                if first>last or first.year!=year:
                    raise ValueError('invalid_calendar_dates')
                if first<=target<=last:
                    active.add(code)
    report.update(calendarCandidateScopes=len(active),unknownDateRows=incomplete,partialSeasons=sorted(partial),
        observedSeasons=sorted(boards),previousSeasonAvailable=target.year-1 in boards)
    latest={}
    date=target.isoformat()
    with readonly(match_db) as matches:
        matches.execute('BEGIN')
        # Refuse inconsistent observations rather than counting them as covered.
        bad=matches.execute("""SELECT 1 FROM match_candidate_snapshots s WHERE s.requested_date=?
            AND s.row_count!=(SELECT COUNT(*) FROM match_candidate_rows r
            WHERE r.tournament_code=s.tournament_code AND r.requested_date=s.requested_date AND r.observed_at=s.observed_at)
            LIMIT 1""",(date,)).fetchone()
        orphan=matches.execute("""SELECT 1 FROM match_candidate_rows r WHERE r.requested_date=?
            AND NOT EXISTS(SELECT 1 FROM match_candidate_snapshots s WHERE s.tournament_code=r.tournament_code
            AND s.requested_date=r.requested_date AND s.observed_at=r.observed_at) LIMIT 1""",(date,)).fetchone()
        if bad or orphan:
            raise ValueError('inconsistent_match_archive')
        for raw,stamp,count in matches.execute('SELECT tournament_code,observed_at,row_count FROM match_candidate_snapshots WHERE requested_date=?',(date,)):
            code=str(uuid.UUID(raw)).upper()
            observed=dt.datetime.fromisoformat(stamp)
            if observed.tzinfo is None or observed>now or count<1:
                raise ValueError('invalid_match_observation')
            if code not in latest or observed>latest[code][0]:
                latest[code]=(observed,count)
    observed=set(latest)
    matched=active & observed
    return dict(report,status='candidate_scope_observed',archivedCalendarScopes=len(matched),
        calendarScopesWithoutArchive=len(active-observed),archiveScopesOutsideCalendar=len(observed-active),
        latestCandidateRowsInMatchedScopes=sum(latest[c][1] for c in matched),
        calendarScopeCoveragePct=round(100*len(matched)/len(active),2) if active else None,
        completeCalendarDenominatorVerified=False,matchCompletenessVerified=False)

def self_test():
    C=runpy.run_path(str(ROOT/'scripts/badminton-parse-calendar-staging.py'))
    now=dt.datetime(2026,12,8,tzinfo=UTC)
    target=now.date()
    with tempfile.TemporaryDirectory() as td:
        cal=pathlib.Path(td)/'calendar.sqlite'
        match=pathlib.Path(td)/'matches.sqlite'
        rows=[dict(tournament_id=i,tournament_code=f'00000000-0000-4000-8000-{i:012d}',
             tournament_name='Synthetic Open',date_start='2026-12-07',date_end='2026-12-09') for i in range(1,4)]
        rows.append(dict(rows[0],tournament_id=4,tournament_code='00000000-0000-4000-8000-000000000004',date_end=None))
        C['ingest'](cal,dict(status='success',data=dict(year=2026,tournaments=rows,total_tournaments=4)),2026,now,now)
        row=dict(match_id=1,player_1_name='Synthetic A',player_2_name='Synthetic B')
        payload=dict(status='success',data={'MS':[row]})
        S['stage'](match,payload,rows[0]['tournament_code'],target.isoformat(),now,now)
        S['stage'](match,payload,'00000000-0000-4000-8000-000000000099',target.isoformat(),now,now)
        before=(cal.read_bytes(),match.read_bytes())
        r=coverage(cal,match,target,now)
        assert r['calendarCandidateScopes']==3 and r['archivedCalendarScopes']==1
        assert r['calendarScopesWithoutArchive']==2 and r['archiveScopesOutsideCalendar']==1
        assert r['calendarScopeCoveragePct']==33.33 and r['unknownDateRows']==1
        assert r['worldwideMatchCoveragePct'] is None and r['confirmedMatchCount'] is None
        assert not r['matchCompletenessVerified'] and 'Synthetic A' not in json.dumps(r)
        assert before==(cal.read_bytes(),match.read_bytes())
        assert coverage(cal,match,dt.date(2026,12,20),now)['calendarScopeCoveragePct'] is None
        assert coverage(cal,match,dt.date(2027,1,1),now)['status']=='missing_current_season'
        missing=pathlib.Path(td)/'missing.sqlite'
        try: coverage(cal,missing,target,now)
        except sqlite3.Error: pass
        else: raise AssertionError('missing database must fail closed')
        assert not missing.exists()
        with sqlite3.connect(match) as conn:
            conn.execute('UPDATE match_candidate_snapshots SET row_count=99')
        try: coverage(cal,match,target,now)
        except ValueError: pass
        else: raise AssertionError('corrupt archive must fail closed')
    print('PASS: calendar scope coverage, missing observations, integrity, no source writes')

def main():
    p=argparse.ArgumentParser()
    p.add_argument('--calendar-db',required=True)
    p.add_argument('--match-db',required=True)
    p.add_argument('--date',type=dt.date.fromisoformat)
    p.add_argument('--authorized-private-use',required=True,action='store_true')
    a=p.parse_args()
    try:
        cal,match=map(S['private_path'],(a.calendar_db,a.match_db))
        if cal==match or (cal.exists() and match.exists() and cal.samefile(match)):
            raise ValueError('distinct_private_paths_required')
        report=coverage(cal,match,a.date or dt.datetime.now(BKK).date())
        print(json.dumps(report,sort_keys=True))
        return 0 if report['status']=='candidate_scope_observed' else 1
    except (OSError,ValueError,TypeError,sqlite3.Error):
        print('Private coverage input or archive unavailable')
        return 1

if __name__=='__main__':
    import sys
    if sys.argv[1:]==['--self-test']:
        self_test()
    else:
        sys.exit(main())
