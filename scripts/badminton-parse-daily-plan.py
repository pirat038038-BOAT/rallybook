"""Read-only private daily Parse match request plan. Never executes requests."""
import argparse
import datetime as dt
import json
import pathlib
import runpy
import sqlite3
import tempfile
import uuid

ROOT=pathlib.Path(__file__).resolve().parent
H=runpy.run_path(str(ROOT/'badminton-parse-health.py'))
W=runpy.run_path(str(ROOT/'badminton-parse-local-worker.py'))
G=runpy.run_path(str(ROOT/'badminton-parse-game-score.py'))
UTC=dt.timezone.utc
BKK=dt.timezone(dt.timedelta(hours=7))

def plan(calendar_db,ledger_db,target,now=None,limit=4,*,match_db=None,missing_only=False,metadata_db=None,repair_core_fields=False):
    now=now or dt.datetime.now(UTC)
    if now.tzinfo is None or type(target) is not dt.date or type(limit) is not int or not 1<=limit<=20:
        raise ValueError('invalid_plan_scope')
    if not 2000<=target.year<=now.astimezone(BKK).year+1:
        raise ValueError('invalid_target_year')
    if missing_only and match_db is None:
        raise ValueError('missing_only_requires_match_archive')
    if metadata_db is not None and (match_db is None or not missing_only):
        raise ValueError('metadata_recovery_requires_missing_only_match_archive')
    if type(repair_core_fields) is not bool or (repair_core_fields and (match_db is None or not missing_only)):
        raise ValueError('core_field_recovery_requires_missing_only_match_archive')
    report=dict(targetDate=target.isoformat(),timezone='Asia/Bangkok',checkedAt=now.astimezone(UTC).isoformat(),
                requestsAttempted=0,creditsReserved=0,publicationEnabled=False,coveragePct=None,
                confirmedFixtures=None,planOnly=True,plannedRequests=0,estimatedPlannedCredits=0)
    ledger=H['health'](ledger_db,now)
    if ledger['status'] not in ('ledger_ready','budget_exhausted'):
        return dict(report,status='ledger_unavailable',ledgerStatus=ledger['status']),[]
    report['remainingLocalBudget']=ledger['remainingBudget']
    path=pathlib.Path(calendar_db).resolve()
    conn=sqlite3.connect(path.as_uri()+'?mode=ro',uri=True,timeout=5)
    try:
        conn.execute('BEGIN')
        # Previous season can contain a tournament extending into January.
        # Select by parsed timestamp, not variable-precision string ordering.
        boards={}
        for year,stamp,complete,received in conn.execute('SELECT year,observed_at,complete,received FROM calendar_snapshots WHERE year IN (?,?)',(target.year-1,target.year)):
            parsed=dt.datetime.fromisoformat(stamp)
            if parsed.tzinfo is None or parsed>now:
                return dict(report,status='invalid_calendar_observation'),[]
            if year not in boards or parsed>boards[year][0]:
                boards[year]=(parsed,stamp,complete,received)
        if target.year not in boards:
            return dict(report,status='missing_current_season'),[]
        active={}
        unknown=0
        partial=[]
        for year,(_,stamp,complete,received) in boards.items():
            rows=conn.execute('SELECT tournament_code,start_date,end_date FROM calendar_candidates WHERE year=? AND observed_at=?',(year,stamp)).fetchall()
            if complete not in (0,1) or received<len(rows) or (complete and received!=len(rows)):
                return dict(report,status='invalid_calendar_observation'),[]
            if not complete:
                partial.append(year)
            for raw,start,end in rows:
                code=str(uuid.UUID(raw)).upper()
                if start is None or end is None:
                    unknown+=1
                    continue
                first,last=dt.date.fromisoformat(start),dt.date.fromisoformat(end)
                if first>last or first.year!=year:
                    return dict(report,status='invalid_calendar_observation'),[]
                if first<=target<=last:
                    active[code]=True
        report.update(candidateTournaments=len(active),unknownDateRows=unknown,partialSeasons=sorted(partial),
                      observedSeasons=sorted(boards),previousSeasonAvailable=target.year-1 in boards)
    finally:
        conn.close()
    archived=set()
    latest={}
    latest_ids={}
    core_gaps={}
    scores_by_scope={}
    final_score_gaps={}
    if match_db is not None:
        path=pathlib.Path(match_db).resolve()
        conn=sqlite3.connect(path.as_uri()+'?mode=ro',uri=True,timeout=5)
        try:
            conn.execute('BEGIN')
            date=target.isoformat()
            bad=conn.execute("""SELECT 1 FROM match_candidate_snapshots s WHERE s.requested_date=?
                AND s.row_count!=(SELECT COUNT(*) FROM match_candidate_rows r WHERE r.tournament_code=s.tournament_code
                AND r.requested_date=s.requested_date AND r.observed_at=s.observed_at) LIMIT 1""",(date,)).fetchone()
            orphan=conn.execute("""SELECT 1 FROM match_candidate_rows r WHERE r.requested_date=?
                AND NOT EXISTS (SELECT 1 FROM match_candidate_snapshots s WHERE s.tournament_code=r.tournament_code
                AND s.requested_date=r.requested_date AND s.observed_at=r.observed_at) LIMIT 1""",(date,)).fetchone()
            if bad or orphan:
                raise ValueError('inconsistent_match_archive')
            for raw,stamp,count in conn.execute('SELECT tournament_code,observed_at,row_count FROM match_candidate_snapshots WHERE requested_date=?',(date,)):
                parsed=dt.datetime.fromisoformat(stamp)
                if parsed.tzinfo is None or parsed>now or count<1:
                    raise ValueError('invalid_match_observation')
                code=str(uuid.UUID(raw)).upper()
                archived.add(code)
                if code not in latest or parsed>latest[code][0]:
                    latest[code]=(parsed,stamp,count)
            if metadata_db is not None:
                for code,(_,stamp,count) in latest.items():
                    latest_ids[code]={r[0] for r in conn.execute('SELECT match_id FROM match_candidate_rows WHERE tournament_code=? AND requested_date=? AND observed_at=?',(code,date,stamp))}
                    if len(latest_ids[code])!=count:raise ValueError('invalid_core_snapshot_ids')
                    if repair_core_fields:
                        scores_by_scope[code]=dict(conn.execute('SELECT match_id,score_text FROM match_candidate_rows WHERE tournament_code=? AND requested_date=? AND observed_at=?',(code,date,stamp)))
            if repair_core_fields:
                for code,(_,stamp,count) in latest.items():
                    if code not in active:continue
                    missing_category=missing_round=0
                    for discipline,round_text in conn.execute('SELECT discipline,round_text FROM match_candidate_rows WHERE tournament_code=? AND requested_date=? AND observed_at=?',(code,date,stamp)):
                        missing_category+=int(discipline not in ('MS','WS','MD','WD','XD'))
                        missing_round+=int(not isinstance(round_text,str) or not round_text.strip())
                    if missing_category or missing_round:
                        core_gaps[code]=(missing_category,missing_round)
        finally:
            conn.close()
        report.update(archivedCandidateScopes=len(set(active)&archived),
                      missingCandidateScopes=len(set(active)-archived),
                      missingOnly=missing_only,matchCompletenessVerified=False)
    metadata_gaps=set()
    partial_metadata_gaps={}
    if metadata_db is not None:
        # Compare the latest core snapshot to the exact same response metadata.
        # An absent DB is a recoverable gap; a corrupt existing DB is not.
        path=pathlib.Path(metadata_db).resolve()
        matched=set()
        fields=('start_time','duration','status','court')
        present=dict.fromkeys(fields,0)
        invalid=dict.fromkeys(fields,0)
        denominator=sum(latest[c][2] for c in set(active)&archived)
        if path.exists():
            conn=sqlite3.connect(path.as_uri()+'?mode=ro',uri=True,timeout=5)
            try:
                conn.execute('BEGIN')
                date=target.isoformat()
                profile='raw-metadata-v1'
                bad=conn.execute("""SELECT 1 FROM match_metadata_snapshots s
                    WHERE s.requested_date=? AND s.profile=? AND s.row_count!=(SELECT COUNT(*)
                    FROM match_metadata_rows r WHERE r.tournament_code=s.tournament_code
                    AND r.requested_date=s.requested_date AND r.observed_at=s.observed_at
                    AND r.profile=s.profile) LIMIT 1""",(date,profile)).fetchone()
                orphan=conn.execute("""SELECT 1 FROM match_metadata_rows r WHERE r.requested_date=?
                    AND r.profile=? AND NOT EXISTS (SELECT 1 FROM match_metadata_snapshots s
                    WHERE s.tournament_code=r.tournament_code AND s.requested_date=r.requested_date
                    AND s.observed_at=r.observed_at AND s.profile=r.profile) LIMIT 1""",(date,profile)).fetchone()
                if bad or orphan:raise ValueError('inconsistent_metadata_archive')
                for raw,stamp,count in conn.execute('SELECT tournament_code,observed_at,row_count FROM match_metadata_snapshots WHERE requested_date=? AND profile=?',(date,profile)):
                    parsed=dt.datetime.fromisoformat(stamp)
                    if parsed.tzinfo is None or parsed>now or count<1:
                        raise ValueError('invalid_metadata_observation')
                    code=str(uuid.UUID(raw)).upper()
                    if code in latest and (stamp,count)==latest[code][1:]:
                        ids={r[0] for r in conn.execute('SELECT match_id FROM match_metadata_rows WHERE tournament_code=? AND requested_date=? AND observed_at=? AND profile=?',(raw,date,stamp,profile))}
                        if ids==latest_ids[code]:
                            matched.add(code)
                            if code not in active:continue
                            missing_fields=0
                            for values in conn.execute('SELECT match_id,start_time_raw,duration_raw,status_raw,court_raw FROM match_metadata_rows WHERE tournament_code=? AND requested_date=? AND observed_at=? AND profile=?',(raw,date,stamp,profile)):
                                mid,*raw_values=values
                                if repair_core_fields and target<now.astimezone(BKK).date():
                                    try:raw_status=json.loads(raw_values[2]) if raw_values[2] is not None else None
                                    except (ValueError,TypeError,RecursionError):raw_status=None
                                    if isinstance(raw_status,str) and raw_status.strip().casefold() in ('finished','completed'):
                                        shape,games=G['parse_score'](scores_by_scope[code][mid])
                                        wins=[0,0]
                                        for left,right,complete_game in games:
                                            if complete_game:wins[int(right>left)]+=1
                                        if shape!='parsed_candidate' or max(wins)!=2 or not all(g[2] for g in games):
                                            final_score_gaps[code]=final_score_gaps.get(code,0)+1
                                for field,value in zip(fields,raw_values):
                                    if value is None:
                                        missing_fields+=1
                                        continue
                                    try:q=json.loads(value)
                                    except (ValueError,TypeError,RecursionError):
                                        invalid[field]+=1
                                        missing_fields+=1
                                        continue
                                    valid=(isinstance(q,str) and 0<len(q)<=200 and bool(q.strip())) or (field=='duration' and type(q) is int and 0<=q<=10000000)
                                    if valid:present[field]+=1
                                    else:
                                        invalid[field]+=1
                                        missing_fields+=1
                            if missing_fields:partial_metadata_gaps[code]=missing_fields
            finally:
                conn.close()
        metadata_gaps=(set(active)&archived)-matched
        report.update(metadataSnapshotMatchedScopes=len(set(active)&matched),
                      missingMetadataScopes=len(metadata_gaps),metadataEvidenceVerified=False,
                      metadataColumnCoverage={field:dict(eligible=denominator,present=present[field],missing=denominator-present[field],invalidRaw=invalid[field],coveragePct=round(100*present[field]/denominator,2) if denominator else None) for field in fields})
    if repair_core_fields:
        report.update(partialCoreScopes=len(core_gaps),
                      missingCoreCategoryRows=sum(x[0] for x in core_gaps.values()),
                      missingCoreRoundRows=sum(x[1] for x in core_gaps.values()))
    if repair_core_fields and metadata_db is not None:
        report.update(partialMetadataScopes=len(partial_metadata_gaps),
                      missingMatchedMetadataCells=sum(partial_metadata_gaps.values()),
                      incompleteFinalScoreScopes=len(final_score_gaps),
                      incompleteFinalScoreRows=sum(final_score_gaps.values()))
    repair_metadata=set(partial_metadata_gaps) if repair_core_fields else set()
    eligible=(set(active)-archived)|metadata_gaps|set(core_gaps)|repair_metadata|set(final_score_gaps) if missing_only else set(active)
    due=[]
    for code in sorted(eligible,key=lambda code:(code in archived,code not in metadata_gaps,-(sum(core_gaps.get(code,(0,0)))+partial_metadata_gaps.get(code,0)+final_score_gaps.get(code,0) if repair_core_fields else 0),code)):
        scope=f'matches:{code}:{target.isoformat()}'
        if ledger['dueSlots'].get(scope,{'due':True})['due']:
            due.append(code)
    report.update(dueCandidates=len(due),notDueCandidates=len(eligible)-len(due))
    if ledger['providerCooldownActive'] or ledger['unresolvedGuardActive']:
        return dict(report,status='provider_or_request_guard_active'),[]
    # Advisory cap: final reservation must still be checked atomically by worker.
    capacity=min(limit,ledger['remainingBudget'],max(0,ledger['minuteCap']-ledger['recentAttempts']))
    tasks=[dict(operation='matches',tournamentCode=code,matchDate=target.isoformat(),estimatedCredits=1)
           for code in due[:capacity]]
    if match_db is not None:
        report.update(plannedMissingScopes=sum(t['tournamentCode'] not in archived for t in tasks),
                      plannedPreviouslyArchivedScopes=sum(t['tournamentCode'] in archived for t in tasks))
    if metadata_db is not None:
        report['plannedMetadataRecoveryScopes']=sum(t['tournamentCode'] in metadata_gaps for t in tasks)
    if repair_core_fields:
        report['plannedPartialCoreScopes']=sum(t['tournamentCode'] in core_gaps for t in tasks)
        if metadata_db is not None:
            report['plannedPartialMetadataScopes']=sum(t['tournamentCode'] in repair_metadata for t in tasks)
            report['plannedFinalScoreScopes']=sum(t['tournamentCode'] in final_score_gaps for t in tasks)
    report.update(status='plan_ready',plannedRequests=len(tasks),estimatedPlannedCredits=len(tasks),
                  deferredDueCandidates=len(due)-len(tasks),providerAccountBalanceVerified=False)
    return report,tasks

def self_test():
    B=H['B']
    C=runpy.run_path(str(ROOT/'badminton-parse-calendar-staging.py'))
    now=dt.datetime(2026,12,8,tzinfo=UTC)
    target=dt.date(2026,12,8)
    with tempfile.TemporaryDirectory() as td:
        cal=pathlib.Path(td)/'calendar.sqlite'
        ledger=pathlib.Path(td)/'ledger.sqlite'
        B['initialize'](ledger)
        rows=[dict(tournament_id=i,tournament_code=f'00000000-0000-4000-8000-{i:012d}',
                   tournament_name='Synthetic Open',date_start='2026-12-07',date_end='2026-12-09')
              for i in range(1,4)]
        rows.append(dict(rows[0],tournament_id=4,tournament_code='00000000-0000-4000-8000-000000000004',date_end=None))
        C['ingest'](cal,dict(status='success',data=dict(year=2026,tournaments=rows,total_tournaments=4)),2026,now,now)
        code=rows[0]['tournament_code'].upper()
        B['reserve'](ledger,'get_tournament_matches',now,f'matches:{code}:{target.isoformat()}')
        before=(cal.read_bytes(),ledger.read_bytes())
        r,tasks=plan(cal,ledger,target,now,limit=1)
        assert r['candidateTournaments']==3 and r['notDueCandidates']==1 and r['unknownDateRows']==1
        assert r['plannedRequests']==1 and r['deferredDueCandidates']==1 and tasks[0]['tournamentCode']!=code
        assert r['creditsReserved']==0 and r['requestsAttempted']==0 and r['coveragePct'] is None
        assert 'Synthetic Open' not in json.dumps(r) and tasks[0]['tournamentCode'] not in json.dumps(r)
        assert before==(cal.read_bytes(),ledger.read_bytes())
        M=runpy.run_path(str(ROOT/'badminton-parse-match-staging.py'))
        match=pathlib.Path(td)/'matches.sqlite'
        candidate=dict(status='success',data={'MS':[dict(match_id=1,player_1_name='Synthetic A',player_2_name='Synthetic B')]})
        M['initialize'](match)
        empty_before=match.read_bytes()
        r,tasks=plan(cal,ledger,target,now,limit=4,match_db=match,missing_only=True)
        assert r['archivedCandidateScopes']==0 and r['missingCandidateScopes']==3
        assert len(tasks)==2 and r['plannedMissingScopes']==2
        assert match.read_bytes()==empty_before
        M['stage'](match,candidate,rows[1]['tournament_code'],target.isoformat(),now,now)
        old=match.read_bytes()
        r,tasks=plan(cal,ledger,target,now,limit=1,match_db=match)
        assert r['missingCandidateScopes']==2 and r['archivedCandidateScopes']==1
        assert r['plannedMissingScopes']==1 and tasks[0]['tournamentCode']==rows[2]['tournament_code'].upper()
        r,tasks=plan(cal,ledger,target,now,limit=4,match_db=match,missing_only=True)
        assert len(tasks)==1 and r['plannedPreviouslyArchivedScopes']==0 and r['notDueCandidates']==1
        assert match.read_bytes()==old
        r,tasks=plan(cal,ledger,target,now,limit=4,match_db=match)
        assert len(tasks)==2 and r['plannedPreviouslyArchivedScopes']==1
        r,tasks=plan(cal,ledger,target,now,limit=4,match_db=match,missing_only=True,repair_core_fields=True)
        assert r['partialCoreScopes']==1 and r['missingCoreRoundRows']==1 and r['missingCoreCategoryRows']==0
        assert r['plannedPartialCoreScopes']==1 and r['plannedMissingScopes']==1
        assert tasks[0]['tournamentCode']==rows[2]['tournament_code'].upper()
        assert match.read_bytes()==old
        try:plan(cal,ledger,target,now,match_db=match,repair_core_fields=True)
        except ValueError:pass
        else:raise AssertionError('partial recovery must require missing-only planning')
        meta=pathlib.Path(td)/'metadata.sqlite'
        r,tasks=plan(cal,ledger,target,now,limit=4,match_db=match,missing_only=True,metadata_db=meta)
        assert r['missingMetadataScopes']==1 and r['plannedMetadataRecoveryScopes']==1
        assert r['metadataColumnCoverage']['court']==dict(eligible=1,present=0,missing=1,invalidRaw=0,coveragePct=0.0)
        assert r['plannedMissingScopes']==1 and not meta.exists()
        assert tasks[0]['tournamentCode']==rows[2]['tournament_code'].upper()
        MS=runpy.run_path(str(ROOT/'badminton-parse-match-metadata.py'))
        metadata_candidate=dict(status='success',data={'MS':[dict(candidate['data']['MS'][0],court='Court 1',duration=35,status='Finished')]})
        MS['stage'](meta,metadata_candidate,rows[1]['tournament_code'],target.isoformat(),now,now)
        before_meta=meta.read_bytes()
        r,tasks=plan(cal,ledger,target,now,limit=4,match_db=match,missing_only=True,metadata_db=meta)
        assert r['metadataSnapshotMatchedScopes']==1 and r['missingMetadataScopes']==0
        assert r['plannedMetadataRecoveryScopes']==0 and meta.read_bytes()==before_meta
        assert r['metadataColumnCoverage']['court']['coveragePct']==100.0
        assert r['metadataColumnCoverage']['start_time']['coveragePct']==0.0
        assert 'Court 1' not in json.dumps(r)
        r,tasks=plan(cal,ledger,target,now,limit=4,match_db=match,missing_only=True,metadata_db=meta,repair_core_fields=True)
        assert r['partialMetadataScopes']==1 and r['missingMatchedMetadataCells']==1
        assert r['plannedPartialMetadataScopes']==1 and tasks[0]['tournamentCode']==rows[2]['tournament_code'].upper()
        assert meta.read_bytes()==before_meta
        assert r['incompleteFinalScoreRows']==0  # Same-day unfinished evidence is not a retry trigger.
        later=now+dt.timedelta(days=1)
        r,tasks=plan(cal,ledger,target,later,limit=4,match_db=match,missing_only=True,metadata_db=meta,repair_core_fields=True)
        assert r['incompleteFinalScoreRows']==1 and r['plannedFinalScoreScopes']==1
        assert meta.read_bytes()==before_meta
        with sqlite3.connect(meta) as conn:
            conn.execute("UPDATE match_metadata_rows SET duration_raw='true'")
        r,tasks=plan(cal,ledger,target,now,limit=4,match_db=match,missing_only=True,metadata_db=meta)
        assert r['metadataColumnCoverage']['duration']['invalidRaw']==1 and r['metadataColumnCoverage']['duration']['present']==0
        with sqlite3.connect(meta) as conn:
            conn.execute("UPDATE match_metadata_rows SET match_id='different'")
        r,tasks=plan(cal,ledger,target,now,limit=4,match_db=match,missing_only=True,metadata_db=meta)
        assert r['missingMetadataScopes']==1 and r['plannedMetadataRecoveryScopes']==1
        with sqlite3.connect(meta) as conn:
            conn.execute('UPDATE match_metadata_snapshots SET row_count=99')
        try:plan(cal,ledger,target,now,match_db=match,missing_only=True,metadata_db=meta)
        except ValueError:pass
        else:raise AssertionError('invalid metadata archive accepted')
        with sqlite3.connect(match) as conn:
            conn.execute('UPDATE match_candidate_snapshots SET row_count=99')
        try: plan(cal,ledger,target,now,match_db=match)
        except ValueError: pass
        else: raise AssertionError('invalid archive must fail closed')
        pending=B['reserve'](ledger,'get_rankings',now,guarded=True)
        r,tasks=plan(cal,ledger,target,now)
        assert r['status']=='provider_or_request_guard_active' and not tasks
        B['record_outcome'](ledger,pending['reservationId'],'rate_or_quota_limited',now)
        assert plan(cal,ledger,target,now)[0]['status']=='provider_or_request_guard_active'
    print('PASS: read-only daily candidate plan, due slots, caps, cooldown, no requests')

def main():
    p=argparse.ArgumentParser()
    p.add_argument('--calendar-db',required=True)
    p.add_argument('--ledger-db',required=True)
    p.add_argument('--match-db',help='Read existing private match archive for missing-scope priority')
    p.add_argument('--metadata-db',help='Private metadata archive; includes matching-snapshot gaps and aggregate field coverage')
    p.add_argument('--missing-only',action='store_true',help='Plan missing core scopes and, if configured, missing metadata snapshots')
    p.add_argument('--repair-core-fields',action='store_true',help='Also plan archived scopes with missing category, round or matched metadata fields')
    p.add_argument('--date',type=dt.date.fromisoformat)
    p.add_argument('--limit',type=int,default=4)
    p.add_argument('--private-plan',required=True)
    p.add_argument('--authorized-private-use',action='store_true',required=True)
    a=p.parse_args()
    try:
        cal,ledger,out=map(W['private_path'],(a.calendar_db,a.ledger_db,a.private_plan))
        if len({cal,ledger,out})!=3 or not out.parent.is_dir():
            raise ValueError('distinct_private_paths_required')
        if out.exists() and any(p.exists() and out.samefile(p) for p in (cal,ledger)):
            raise ValueError('distinct_private_paths_required')
        match=W['private_path'](a.match_db) if a.match_db else None
        if match is not None and (match in (cal,ledger,out) or any(match.exists() and p.exists() and match.samefile(p) for p in (cal,ledger,out))):
            raise ValueError('distinct_private_paths_required')
        meta=W['private_path'](a.metadata_db) if a.metadata_db else None
        if meta is not None and any(meta==x or (meta.exists() and x.exists() and meta.samefile(x)) for x in (cal,ledger,out,match) if x is not None):
            raise ValueError('distinct_private_paths_required')
        report,tasks=plan(cal,ledger,a.date or dt.datetime.now(BKK).date(),limit=a.limit,match_db=match,missing_only=a.missing_only,metadata_db=meta,repair_core_fields=a.repair_core_fields)
        W['save_report'](out,dict(report,tasks=tasks))
        print(json.dumps(report,sort_keys=True))
        return 0 if report['status']=='plan_ready' else 1
    except (OSError,ValueError,TypeError,sqlite3.Error):
        print('Private daily request plan unavailable')
        return 1

if __name__=='__main__':
    import sys
    if sys.argv[1:]==['--self-test']:
        self_test()
    else:
        sys.exit(main())
