"""Guarded local diagnostic worker; no publication or automatic installation."""
import argparse
import datetime as dt
import json
import os
import pathlib
import runpy
import sqlite3
import tempfile
import uuid

ROOT=pathlib.Path(__file__).resolve().parent
B=runpy.run_path(str(ROOT/'badminton-parse-budget.py'))
C=runpy.run_path(str(ROOT/'badminton-parse-calendar-probe.py'))
R=runpy.run_path(str(ROOT/'badminton-parse-rankings-probe.py'))
D=runpy.run_path(str(ROOT/'badminton-parse-detail-probe.py'))
UTC=dt.timezone.utc

def guarded_probe(db, operation, key, year=None, now=None, calendar=None, ranking=None, due_only=False, tournament_code=None, match_date='', detail=None):
    simulated_clock=now is not None
    now=now or dt.datetime.now(UTC)
    if now.tzinfo is None:
        raise ValueError('timezone_required')
    report={'checkedAt':now.astimezone(UTC).isoformat(),'operation':operation,
            'requestsAttempted':0,'publicationEnabled':False,
            'officialDataImported':False}
    if operation not in ('calendar','ranking',*D['ENDPOINTS']):
        return dict(report,status='invalid_operation')
    if not isinstance(key,str) or not key.strip():
        return dict(report,status='missing_credential')
    if operation=='calendar' and (type(year) is not int or not now.year-5<=year<=now.year+1):
        return dict(report,status='invalid_year')
    if operation in D['ENDPOINTS']:
        try:
            D['build_query'](operation,tournament_code,match_date)
            code=str(uuid.UUID(tournament_code)).upper()
        except (ValueError,TypeError,AttributeError):
            return dict(report,status='invalid_input')
        endpoint=D['ENDPOINTS'][operation]
        scope=f'{operation}:{code}'+(f':{match_date}' if operation=='matches' else '')
    elif operation=='calendar':
        endpoint,scope='list_tournaments',f'calendar:{year}'
    else:
        endpoint,scope='get_rankings','ranking'
    try:
        scope=scope if due_only else None
        budget=B['reserve'](db,endpoint,now,due_scope=scope,guarded=True)
    except (OSError,ValueError,sqlite3.Error):
        return dict(report,status='ledger_unavailable')
    report['budget']=budget
    if not budget['allowed']:
        reason=budget.get('reason')
        return dict(report,status=reason if reason in ('not_due','provider_cooldown','unresolved_attempt') else 'budget_blocked')
    # Reserve before I/O and never refund: even a failed transport might bill.
    try:
        if operation=='calendar':
            result=(calendar or C['probe'])(key,year)
        elif operation=='ranking':
            result=(ranking or R['probe'])(key)
        else:
            result=(detail or D['probe'])(key,operation,code,match_date)
    except (OSError,ValueError,TypeError):
        result={'status':'request_failed','requestsAttempted':1}
    report['diagnostic']=result
    report['requestsAttempted']=result['requestsAttempted']
    report['status']=result['status']
    try:
        B['record_outcome'](db,budget['reservationId'],result['status'],now if simulated_clock else dt.datetime.now(UTC))
        report['outcomeRecorded']=True
    except (OSError,ValueError,sqlite3.Error):
        report['outcomeRecorded']=False
        report['status']='outcome_storage_failed'
    return report

def private_path(value):
    path=pathlib.Path(value).expanduser().resolve()
    # Prevent publishing the SQLite ledger or reports through this checkout.
    if path==ROOT.parent or ROOT.parent in path.parents:
        raise ValueError('private_path_outside_checkout_required')
    return path

def save_report(path,report):
    with tempfile.NamedTemporaryFile(mode='w',encoding='utf-8',dir=path.parent,delete=False) as f:
        temporary=pathlib.Path(f.name)
        try:
            json.dump(report,f,ensure_ascii=True,sort_keys=True)
            f.write('\n')
            f.flush()
            os.fsync(f.fileno())
        except BaseException:
            f.close()
            temporary.unlink(missing_ok=True)
            raise
    try:
        os.replace(temporary,path)
    finally:
        temporary.unlink(missing_ok=True)

def calendar_staging_probe(destination, *, opener=None):
    staging=runpy.run_path(str(ROOT/'badminton-parse-calendar-staging.py'))
    def run(key,year):
        saved={'status':'not_staged','inserted':0}
        def sink(payload,season,observed):
            try:
                result=staging['ingest'](destination,payload,season,observed)
                saved.update(status=result['status'],inserted=result['inserted'])
            except (OSError,ValueError,TypeError,KeyError,sqlite3.Error):
                saved.update(status='staging_failed',inserted=0)
        result=C['probe'](key,year,opener,private_sink=sink)
        return dict(result,privateStaging=saved)
    return run

def ranking_staging_probe(destination, *, opener=None):
    staging=runpy.run_path(str(ROOT/'badminton-parse-ranking-staging.py'))
    def run(key):
        saved={'status':'not_staged','inserted':0}
        def sink(payload,observed):
            try:
                result=staging['stage'](destination,payload,observed)
                saved.update(status=result['status'],inserted=result['inserted'],groups=result['groups'])
            except (OSError,ValueError,TypeError,KeyError,sqlite3.Error):
                saved.update(status='staging_failed',inserted=0)
        result=R['probe'](key,opener,private_sink=sink)
        return dict(result,privateStaging=saved)
    return run

def match_staging_probe(destination, *, opener=None, metadata_destination=None):
    staging=runpy.run_path(str(ROOT/'badminton-parse-match-staging.py'))
    metadata=runpy.run_path(str(ROOT/'badminton-parse-match-metadata.py')) if metadata_destination is not None else None
    def run(key,operation,code,date):
        saved={'status':'not_staged','inserted':0}
        metadata_saved={'status':'not_staged','inserted':0,'requestsAttempted':0}
        def sink(payload,tournament,requested,observed):
            try:
                result=staging['stage'](destination,payload,tournament,requested,observed)
                saved.update(status=result['status'],inserted=result['inserted'],
                             missingScore=result['missingScore'],unknownDiscipline=result['unknownDiscipline'],
                             rejected=result['rejected'],ambiguous=result['ambiguous'])
            except (OSError,ValueError,TypeError,KeyError,sqlite3.Error,RecursionError):
                saved.update(status='staging_failed',inserted=0)
            if metadata is not None and saved['status'] in ('staged_private_candidates','already_staged'):
                try:
                    metadata_saved.update(metadata['stage'](metadata_destination,payload,tournament,requested,observed))
                except (OSError,ValueError,TypeError,KeyError,sqlite3.Error,RecursionError):
                    metadata_saved.update(status='metadata_staging_failed',inserted=0)
        result=D['probe'](key,operation,code,date,opener,private_sink=sink)
        result=dict(result,privateStaging=saved)
        if metadata is not None:
            result['privateMetadataStaging']=metadata_saved
        return result
    return run

def project_staged_matches(report,source,destination):
    """Offline recovery is allowed even when the request is skipped or fails.
    Preserve the API outcome and independently report the score projection.
    """
    if not source.is_file():
        report['gameProjection']={'status':'no_match_archive','inserted':0,'requestsAttempted':0}
        return report
    try:
        projection=runpy.run_path(str(ROOT/'badminton-parse-game-score.py'))
        report['gameProjection']=projection['project'](source,destination)
    except (OSError,ValueError,TypeError,sqlite3.Error):
        report['gameProjection']={'status':'projection_failed','inserted':0,'requestsAttempted':0}
    return report

def main():
    p=argparse.ArgumentParser()
    p.add_argument('--db',required=True)
    p.add_argument('--initialize',action='store_true')
    p.add_argument('--operation',choices=('calendar','ranking','matches','draws','bracket'))
    p.add_argument('--year',type=int)
    p.add_argument('--tournament-code')
    p.add_argument('--match-date',default='')
    p.add_argument('--report')
    p.add_argument('--live',action='store_true')
    p.add_argument('--due-only',action='store_true',help='Reserve at most once per configured interval')
    p.add_argument('--stage-calendar')
    p.add_argument('--stage-ranking')
    p.add_argument('--stage-matches')
    p.add_argument('--stage-metadata',help='Optional distinct private raw match metadata database')
    p.add_argument('--project-games',help='Optional distinct private Game 1–3 projection database')
    p.add_argument('--authorized-private-use',action='store_true')
    a=p.parse_args()
    try:
        db=private_path(a.db)
        if a.initialize:
            if a.live or a.operation or a.report or a.year is not None or a.tournament_code or a.match_date or a.due_only or a.stage_calendar or a.stage_ranking or a.stage_matches or a.stage_metadata or a.project_games or a.authorized_private_use:
                p.error('initialization must be separate')
            B['initialize'](db)
            print('Persistent ledger ready')
            return 0
        if not a.live or not a.operation or not a.report:
            p.error('explicit --live, --operation and --report required')
        if a.operation in D['ENDPOINTS']:
            if a.year is not None or not a.tournament_code:
                p.error('detail operation requires tournament code, not year')
        elif a.tournament_code or a.match_date:
            p.error('tournament code and match date are detail-only')
        target=private_path(a.report)
        if target==db or not target.parent.is_dir():
            p.error('distinct report path in existing private directory required')
        if target.exists() and db.exists() and os.path.samefile(target,db):
            p.error('report must not refer to ledger')
        calendar=ranking=detail=None
        projection_target=metadata_target=None
        if a.stage_metadata and not (a.stage_matches and a.operation=='matches' and a.authorized_private_use):
            p.error('metadata staging requires explicitly authorized match staging')
        if a.project_games and not (a.stage_matches and a.operation=='matches' and a.authorized_private_use):
            p.error('game projection requires explicitly authorized match staging')
        if a.stage_calendar or a.stage_ranking or a.stage_matches or a.authorized_private_use:
            selected=[(op,path) for op,path in (('calendar',a.stage_calendar),('ranking',a.stage_ranking),('matches',a.stage_matches)) if path]
            if not a.authorized_private_use or len(selected)!=1 or selected[0][0]!=a.operation:
                p.error('private staging requires matching operation, one destination and explicit authorization')
            stage_operation,stage_path=selected[0]
            destination=private_path(stage_path)
            if not destination.parent.is_dir() or destination in (db,target):
                p.error('distinct private staging database required')
            for other in (db,target):
                if destination.exists() and other.exists() and os.path.samefile(destination,other):
                    p.error('staging database must be distinct')
            if a.project_games:
                projection_target=private_path(a.project_games)
                if not projection_target.parent.is_dir() or projection_target in (db,target,destination):
                    p.error('distinct private projection database required')
                for other in (db,target,destination):
                    if projection_target.exists() and other.exists() and os.path.samefile(projection_target,other):
                        p.error('projection database must be distinct')
            if a.stage_metadata:
                metadata_target=private_path(a.stage_metadata)
                others=[db,target,destination]+([projection_target] if projection_target is not None else [])
                if not metadata_target.parent.is_dir() or metadata_target in others:
                    p.error('distinct private metadata database required')
                for other in others:
                    if metadata_target.exists() and other.exists() and os.path.samefile(metadata_target,other):
                        p.error('metadata database must be distinct')
            if stage_operation=='calendar':
                calendar=calendar_staging_probe(destination)
            elif stage_operation=='ranking':
                ranking=ranking_staging_probe(destination)
            else:
                detail=match_staging_probe(destination,metadata_destination=metadata_target)
        report=guarded_probe(db,a.operation,os.environ.get('PARSE_API_KEY',''),a.year,due_only=a.due_only,calendar=calendar,ranking=ranking,tournament_code=a.tournament_code,match_date=a.match_date,detail=detail)
        if projection_target is not None:
            report=project_staged_matches(report,destination,projection_target)
        save_report(target,report)
        print(json.dumps(report,sort_keys=True))
        if metadata_target is not None and report['requestsAttempted'] and report.get('diagnostic',{}).get('privateMetadataStaging',{}).get('status') not in ('staged_private_metadata','already_staged'):
            return 1
        if projection_target is not None and report['gameProjection']['status']!='projected_private_candidates':
            return 1
        if (a.stage_calendar or a.stage_ranking or a.stage_matches) and report['requestsAttempted'] and report.get('diagnostic',{}).get('privateStaging',{}).get('status') not in ('staged_private_candidates','already_staged'):
            return 1
        return 0 if report['status'] in ('preview_ok','candidate_shape_observed','not_due') else 1
    except (OSError,ValueError,sqlite3.Error):
        print('Private worker configuration or storage error')
        return 1

def self_test():
    now=dt.datetime(2026,12,8,tzinfo=UTC)
    with tempfile.TemporaryDirectory() as td:
        db=pathlib.Path(td)/'ledger.sqlite'
        calls=[]
        def mock(key):
            calls.append(1)
            return {'status':'connection_or_json_failed','requestsAttempted':1}
        assert guarded_probe(db,'ranking','secret',now=now,ranking=mock)['status']=='ledger_unavailable'
        B['initialize'](db)
        assert guarded_probe(db,'ranking','',now=now,ranking=mock)['status']=='missing_credential'
        assert guarded_probe(db,'calendar','secret',year=None,now=now)['status']=='invalid_year'
        for _ in range(4):
            r=guarded_probe(db,'ranking','secret',now=now,ranking=mock)
            assert r['status']=='connection_or_json_failed'
        assert r['budget']['estimatedReservedCredits']==8
        r=guarded_probe(db,'ranking','secret',now=now,ranking=mock)
        assert r['status']=='budget_blocked' and r['requestsAttempted']==0 and len(calls)==4
        assert 'secret' not in json.dumps(r)
        path=pathlib.Path(td)/'report.json'
        save_report(path,r)
        assert json.loads(path.read_text())==r
    with tempfile.TemporaryDirectory() as td:
        db=pathlib.Path(td)/'ledger.sqlite'
        B['initialize'](db)
        calls=[]
        def failed(key):
            calls.append(1)
            return {'status':'rate_or_quota_limited','requestsAttempted':1}
        first=guarded_probe(db,'ranking','secret',now=now,ranking=failed,due_only=True)
        assert first['status']=='rate_or_quota_limited'
        later=guarded_probe(db,'ranking','secret',now=now+dt.timedelta(hours=1),ranking=failed,due_only=True)
        assert later['status']=='provider_cooldown' and later['requestsAttempted']==0 and len(calls)==1
        assert later['budget']['estimatedReservedCredits']==2
        next_week=guarded_probe(db,'ranking','secret',now=now+dt.timedelta(days=7),ranking=failed,due_only=True)
        assert next_week['requestsAttempted']==1 and len(calls)==2
    with tempfile.TemporaryDirectory() as td:
        db=pathlib.Path(td)/'ledger.sqlite'
        B['initialize'](db)
        def denied(key):
            return {'status':'authentication_failed','requestsAttempted':1}
        result=guarded_probe(db,'ranking','secret',now=now,ranking=denied)
        assert result['outcomeRecorded']
        def forbidden(*args):
            raise AssertionError('network must not be called')
        blocked=guarded_probe(db,'calendar','secret',year=2026,now=now+dt.timedelta(hours=1),calendar=forbidden)
        assert blocked['status']=='provider_cooldown' and blocked['requestsAttempted']==0
        assert blocked['budget']['estimatedReservedCredits']==2
    with tempfile.TemporaryDirectory() as td:
        db=pathlib.Path(td)/'ledger.sqlite'
        B['initialize'](db)
        pending=B['reserve'](db,'get_rankings',now,guarded=True)
        def forbidden(*args):
            raise AssertionError('unresolved request must block network')
        blocked=guarded_probe(db,'calendar','secret',year=2026,now=now+dt.timedelta(minutes=1),calendar=forbidden)
        assert blocked['status']=='unresolved_attempt' and blocked['requestsAttempted']==0
        assert blocked['budget']['estimatedReservedCredits']==2
        B['record_outcome'](db,pending['reservationId'],'request_failed',now+dt.timedelta(minutes=1))
        r=guarded_probe(db,'ranking','secret',now=now+dt.timedelta(minutes=2),ranking=lambda key:{'status':'candidate_shape_observed','requestsAttempted':1})
        assert r['outcomeRecorded'] and r['budget']['estimatedReservedCredits']==4
    import io
    with tempfile.TemporaryDirectory() as td:
        db=pathlib.Path(td)/'ledger.sqlite'
        destination=pathlib.Path(td)/'calendar.sqlite'
        B['initialize'](db)
        current=dt.datetime.now(UTC)
        year=current.year
        row=dict(tournament_id=1,tournament_code='00000000-0000-4000-8000-000000000001',
                 tournament_name='Synthetic Open',date_start=f'{year}-01-01',date_end=f'{year}-01-02')
        payload=dict(status='success',data=dict(year=year,tournaments=[row],total_tournaments=1))
        calls=[]
        class Response(io.BytesIO):
            status=200
        def mock(req,timeout):
            calls.append(1)
            return Response(json.dumps(payload).encode())
        runner=calendar_staging_probe(destination,opener=mock)
        report=guarded_probe(db,'calendar','synthetic-key',year,calendar=runner,due_only=True)
        assert report['status']=='preview_ok' and report['outcomeRecorded']
        assert report['diagnostic']['privateStaging']['inserted']==1
        assert len(calls)==1 and report['budget']['estimatedReservedCredits']==1
        assert 'Synthetic Open' not in json.dumps(report)
        skipped=guarded_probe(db,'calendar','synthetic-key',year,calendar=runner,due_only=True)
        assert skipped['status']=='not_due' and len(calls)==1
        with sqlite3.connect(destination) as conn:
            assert conn.execute('SELECT COUNT(*) FROM calendar_candidates').fetchone()[0]==1
        bad=calendar_staging_probe(pathlib.Path(td)/'missing'/'bad.sqlite',opener=mock)
        result=bad('synthetic-key',year)
        assert result['status']=='preview_ok' and result['privateStaging']['status']=='staging_failed'
    with tempfile.TemporaryDirectory() as td:
        db=pathlib.Path(td)/'ledger.sqlite'
        destination=pathlib.Path(td)/'ranking.sqlite'
        B['initialize'](db)
        row=dict(rank=1,player_name='Synthetic Athlete',player_id='synthetic-id',points=123)
        payload=dict(status='success',data={d:[row] for d in ('MS','WS','MD','WD','XD')})
        calls=[]
        def mock(req,timeout):
            calls.append(1)
            return Response(json.dumps(payload).encode())
        runner=ranking_staging_probe(destination,opener=mock)
        report=guarded_probe(db,'ranking','synthetic-secret',ranking=runner,due_only=True)
        assert report['status']=='candidate_shape_observed' and report['outcomeRecorded']
        assert report['diagnostic']['privateStaging']['inserted']==5
        assert len(calls)==1 and report['budget']['estimatedReservedCredits']==2
        assert 'Synthetic Athlete' not in json.dumps(report) and 'synthetic-id' not in json.dumps(report)
        skipped=guarded_probe(db,'ranking','synthetic-secret',ranking=runner,due_only=True)
        assert skipped['status']=='not_due' and len(calls)==1
        with sqlite3.connect(destination) as conn:
            assert conn.execute('SELECT COUNT(*) FROM ranking_candidate_rows').fetchone()[0]==5
        # A shape preview may work even if the strict archive cannot accept it.
        def unknown_shape(req,timeout):
            return Response(json.dumps(dict(status='success',data=[row])).encode())
        bad=ranking_staging_probe(destination,opener=unknown_shape)('synthetic-secret')
        assert bad['status']=='candidate_shape_observed' and bad['privateStaging']['status']=='staging_failed'
        with sqlite3.connect(destination) as conn:
            assert conn.execute('SELECT COUNT(*) FROM ranking_candidate_rows').fetchone()[0]==5
    with tempfile.TemporaryDirectory() as td:
        db=pathlib.Path(td)/'ledger.sqlite'
        B['initialize'](db)
        code='00000000-0000-4000-8000-00000000000A'
        calls=[]
        def mock_detail(key,operation,code,date):
            calls.append((operation,code,date))
            return {'status':'candidate_shape_observed','requestsAttempted':1}
        invalid=guarded_probe(db,'matches','secret',now=now,tournament_code='bad',match_date='2025-08-31',detail=mock_detail,due_only=True)
        assert invalid['status']=='invalid_input' and not calls
        first=guarded_probe(db,'matches','secret',now=now,tournament_code=code.lower(),match_date='2025-08-31',detail=mock_detail,due_only=True)
        assert first['outcomeRecorded'] and first['budget']['estimatedReservedCredits']==1
        same=guarded_probe(db,'matches','secret',now=now,tournament_code=code,match_date='2025-08-31',detail=mock_detail,due_only=True)
        assert same['status']=='not_due' and len(calls)==1
        other=guarded_probe(db,'matches','secret',now=now,tournament_code=code,match_date='2025-09-01',detail=mock_detail,due_only=True)
        assert other['budget']['estimatedReservedCredits']==2 and len(calls)==2
        draw=guarded_probe(db,'draws','secret',now=now,tournament_code=code,detail=mock_detail,due_only=True)
        assert draw['budget']['estimatedReservedCredits']==3
        assert guarded_probe(db,'draws','secret',now=now,tournament_code=code,detail=mock_detail,due_only=True)['status']=='not_due'
        bracket=guarded_probe(db,'bracket','secret',now=now,tournament_code=code,detail=mock_detail,due_only=True)
        assert bracket['budget']['estimatedReservedCredits']==4
        blocked=guarded_probe(db,'ranking','secret',now=now,ranking=lambda key:None)
        assert blocked['status']=='budget_blocked' and len(calls)==4
    with tempfile.TemporaryDirectory() as td:
        db=pathlib.Path(td)/'ledger.sqlite'
        destination=pathlib.Path(td)/'matches.sqlite'
        B['initialize'](db)
        code='00000000-0000-4000-8000-00000000000A'
        date='2026-12-08'
        payload=dict(status='success',data={'MS':[dict(match_id=123,player_1_name='Synthetic A',player_2_name='Synthetic B',score_string='21-18 21-19')]})
        calls=[]
        def mock(req,timeout):
            calls.append(req.full_url)
            return Response(json.dumps(payload).encode())
        runner=match_staging_probe(destination,opener=mock)
        first=guarded_probe(db,'matches','synthetic-secret',tournament_code=code,match_date=date,detail=runner,due_only=True)
        assert first['status']=='candidate_shape_observed' and first['outcomeRecorded']
        assert first['diagnostic']['privateStaging']['inserted']==1
        assert first['budget']['estimatedReservedCredits']==1 and len(calls)==1
        assert 'Synthetic A' not in json.dumps(first) and 'synthetic-secret' not in json.dumps(first)
        again=guarded_probe(db,'matches','synthetic-secret',tournament_code=code,match_date=date,detail=runner,due_only=True)
        assert again['status']=='not_due' and len(calls)==1
        with sqlite3.connect(destination) as conn:
            assert conn.execute('SELECT COUNT(*) FROM match_candidate_rows').fetchone()[0]==1
        bad=match_staging_probe(pathlib.Path(td)/'missing'/'bad.sqlite',opener=mock)
        report=bad('synthetic-secret','matches',code,date)
        assert report['status']=='candidate_shape_observed' and report['privateStaging']['status']=='staging_failed'
    with tempfile.TemporaryDirectory() as td:
        db=pathlib.Path(td)/'ledger.sqlite'
        source=pathlib.Path(td)/'matches.sqlite'
        games=pathlib.Path(td)/'games.sqlite'
        B['initialize'](db)
        code='00000000-0000-4000-8000-00000000000A'
        date='2026-12-08'
        payload=dict(status='success',data={'MS':[dict(match_id=123,player_1_name='Synthetic A',player_2_name='Synthetic B',score_string='21-18 21-19')]})
        calls=[]
        def mock(req,timeout):
            calls.append(req.full_url)
            return Response(json.dumps(payload).encode())
        runner=match_staging_probe(source,opener=mock)
        first=guarded_probe(db,'matches','synthetic-secret',tournament_code=code,match_date=date,detail=runner,due_only=True)
        assert first['diagnostic']['privateStaging']['inserted']==1
        # Simulate projection interrupted after successful staging.
        failed=project_staged_matches(dict(first),source,pathlib.Path(td)/'missing'/'games.sqlite')
        assert failed['gameProjection']['status']=='projection_failed' and failed['status']==first['status']
        before=source.read_bytes()
        skipped=guarded_probe(db,'matches','synthetic-secret',tournament_code=code,match_date=date,detail=runner,due_only=True)
        assert skipped['status']=='not_due'
        recovered=project_staged_matches(skipped,source,games)
        assert recovered['gameProjection']['inserted']==1 and len(calls)==1 and recovered['requestsAttempted']==0
        assert recovered['gameProjection']['scoreOrientationVerified'] is False
        assert source.read_bytes()==before
        assert project_staged_matches(dict(skipped),source,games)['gameProjection']['alreadyProjected']==1
        assert 'Synthetic A' not in json.dumps(recovered)
        assert project_staged_matches({},pathlib.Path(td)/'absent.sqlite',games)['gameProjection']['status']=='no_match_archive'
    with tempfile.TemporaryDirectory() as td:
        db=pathlib.Path(td)/'ledger.sqlite'
        matches=pathlib.Path(td)/'matches.sqlite'
        metadata=pathlib.Path(td)/'metadata.sqlite'
        B['initialize'](db)
        code='00000000-0000-4000-8000-00000000000A'
        date='2026-12-08'
        payload=dict(status='success',data={'MS':[dict(match_id=123,player_1_name='Synthetic A',player_2_name='Synthetic B',score_string='21-18 21-19',start_time='09:30',duration=45,status='Finished',court='Court 1')]})
        calls=[]
        def mock(req,timeout):
            calls.append(req.full_url)
            return Response(json.dumps(payload).encode())
        runner=match_staging_probe(matches,opener=mock,metadata_destination=metadata)
        first=guarded_probe(db,'matches','synthetic-secret',tournament_code=code,match_date=date,detail=runner,due_only=True)
        assert first['status']=='candidate_shape_observed' and first['diagnostic']['privateStaging']['inserted']==1
        m=first['diagnostic']['privateMetadataStaging']
        assert m['status']=='staged_private_metadata' and m['inserted']==1 and all(v==1 for v in m['fieldPresentCounts'].values())
        assert not m['durationUnitVerified'] and not m['startTimeVerified'] and not m['publicationEnabled']
        assert len(calls)==1 and first['budget']['estimatedReservedCredits']==1
        assert all(v not in json.dumps(first) for v in ('Synthetic A','synthetic-secret','09:30','Court 1','Finished'))
        again=guarded_probe(db,'matches','synthetic-secret',tournament_code=code,match_date=date,detail=runner,due_only=True)
        assert again['status']=='not_due' and len(calls)==1
        with sqlite3.connect(metadata) as conn:
            assert conn.execute('SELECT COUNT(*) FROM match_metadata_rows').fetchone()[0]==1
        # Separate storage failure does not undo the successful match archive.
        broken=match_staging_probe(matches,opener=mock,metadata_destination=pathlib.Path(td)/'missing'/'metadata.sqlite')
        second=broken('synthetic-secret','matches',code,date)
        assert second['privateStaging']['status'] in ('staged_private_candidates','already_staged')
        assert second['privateMetadataStaging']['status']=='metadata_staging_failed'
        assert len(calls)==2
    print('PASS: same-response private raw metadata capture, no extra request, separate storage failure')
    print('PASS: reserve before request, fail closed, no refunds, atomic private report')

if __name__=='__main__':
    import sys
    if sys.argv[1:]==['--self-test']:
        self_test()
    else:
        sys.exit(main())
