"""Explicit opt-in private daily recovery batch; no scheduler or publication."""
import argparse
import datetime as dt
import json
import os
import pathlib
import runpy
import sqlite3
import tempfile

ROOT=pathlib.Path(__file__).resolve().parent
P=runpy.run_path(str(ROOT/'badminton-parse-daily-plan.py'))
W=P['W']
C=runpy.run_path(str(ROOT/'badminton-parse-daily-coverage.py'))
A=runpy.run_path(str(ROOT/'badminton-parse-match-health.py'))
R=runpy.run_path(str(ROOT/'badminton-parse-retained-fields.py'))
T=runpy.run_path(str(ROOT/'badminton-parse-retention-store.py'))
UTC=dt.timezone.utc
BKK=dt.timezone(dt.timedelta(hours=7))

def snapshot_baseline(db,target,now):
    """Internal only: latest exact scope/ID observations, never serialized."""
    path=pathlib.Path(db).resolve()
    conn=sqlite3.connect(path.as_uri()+'?mode=ro',uri=True,timeout=5)
    try:
        conn.execute('BEGIN')
        latest={}
        for code,stamp,count in conn.execute('SELECT tournament_code,observed_at,row_count FROM match_candidate_snapshots WHERE requested_date=?',(target.isoformat(),)):
            t=dt.datetime.fromisoformat(stamp)
            if t.tzinfo is None or t>now or type(count) is not int or count<1:
                raise ValueError('invalid_snapshot')
            old=latest.get(code)
            if old and t==old[0]:raise ValueError('ambiguous_snapshot')
            if not old or t>old[0]:latest[code]=(t,stamp,count)
        out={}
        for code,(_,stamp,count) in latest.items():
            rows={}
            for mid,category,round_text,score in conn.execute('SELECT match_id,discipline,round_text,score_text FROM match_candidate_rows WHERE tournament_code=? AND requested_date=? AND observed_at=?',(code,target.isoformat(),stamp)):
                rows[mid]=(category in A['DISCIPLINES'],bool(isinstance(round_text,str) and round_text.strip()),
                           A['score_shape'](score) in ('2_game_pattern','3_game_pattern'))
            if len(rows)!=count:raise ValueError('snapshot_count_mismatch')
            out[code]=(stamp,rows)
        return out
    finally:
        conn.close()

def snapshot_regression(before,after):
    result=dict(refreshedScopes=0,priorRowsMissing=0,newRows=0,sharedRows=0,
                categoryLost=0,roundLost=0,completeGameSeriesLost=0)
    for code,(stamp,old) in before.items():
        if code not in after:
            result['priorRowsMissing']+=len(old)
            continue
        new_stamp,new=after[code]
        if stamp==new_stamp and old==new:continue
        result['refreshedScopes']+=1
        result['priorRowsMissing']+=len(old.keys()-new.keys())
        result['newRows']+=len(new.keys()-old.keys())
        for mid in old.keys() & new.keys():
            result['sharedRows']+=1
            for field,a,b in zip(('categoryLost','roundLost','completeGameSeriesLost'),old[mid],new[mid]):
                result[field]+=int(a and not b)
    result['regressionObserved']=any(result[k] for k in ('priorRowsMissing','categoryLost','roundLost','completeGameSeriesLost'))
    return result

def batch(calendar_db,ledger_db,match_db,target,*,limit=2,live=False,key='',now=None,
          detail=None,checkpoint=None,metadata_db=None,game_db=None,repair_core_fields=False,retention_db=None):
    if type(limit) is not int or not 1<=limit<=4:
        raise ValueError('invalid_batch_limit')
    if metadata_db is not None:
        metadata_db=pathlib.Path(metadata_db).resolve()
        others=[pathlib.Path(x).resolve() for x in (calendar_db,ledger_db,match_db)]
        if not metadata_db.parent.is_dir() or metadata_db in others or any(metadata_db.exists() and x.exists() and metadata_db.samefile(x) for x in others):
            raise ValueError('distinct_metadata_database_required')
    if game_db is not None:
        game_db=pathlib.Path(game_db).resolve()
        others=[pathlib.Path(x).resolve() for x in (calendar_db,ledger_db,match_db)]
        if metadata_db is not None:others.append(metadata_db)
        if not game_db.parent.is_dir() or game_db in others or any(game_db.exists() and x.exists() and game_db.samefile(x) for x in others):
            raise ValueError('distinct_game_database_required')
    if retention_db is not None:
        retention_db=W['private_path'](retention_db)
        others=[pathlib.Path(x).resolve() for x in (calendar_db,ledger_db,match_db,metadata_db,game_db) if x is not None]
        if not retention_db.parent.is_dir() or retention_db in others or any(retention_db.exists() and x.exists() and retention_db.samefile(x) for x in others):
            raise ValueError('distinct_retention_database_required')
    clock=now or dt.datetime.now(UTC)
    plan,tasks=P['plan'](calendar_db,ledger_db,target,clock,limit,
                         match_db=match_db,missing_only=True,metadata_db=metadata_db,repair_core_fields=repair_core_fields)
    report=dict(targetDate=target.isoformat(),mode='live_opt_in' if live else 'dry_run',
                plannedRequests=len(tasks),requestsAttempted=0,reservedCredits=0,
                stagedScopes=0,insertedCandidateRows=0,skippedNotDue=0,
                outcomes=[],publicationEnabled=False,officialDataImported=False,
                worldwideMatchCoveragePct=None,coverageBefore=None,coverageAfter=None,
                status=plan['status'],matchColumnHealthBefore=None,matchColumnHealthAfter=None,
                matchColumnHealthBeforeStatus='not_run',matchColumnHealthAfterStatus='not_run',
                snapshotRegression=None,snapshotRegressionStatus='not_run',
                retentionPreviewBefore=None,retentionPreviewAfter=None,
                retentionPreviewBeforeStatus='not_run',retentionPreviewAfterStatus='not_run')
    if metadata_db is not None:
        report.update(metadataRequested=True,metadataStagedScopes=0,insertedMetadataRows=0,metadataFieldsUnverified=True,
                      missingMetadataScopes=plan.get('missingMetadataScopes'),
                      plannedMetadataRecoveryScopes=plan.get('plannedMetadataRecoveryScopes',0),
                      metadataColumnCoverageBefore=plan.get('metadataColumnCoverage'),
                      metadataColumnCoverageAfter=None,missingMetadataScopesAfter=None)
    if repair_core_fields:
        report.update(partialCoreScopes=plan.get('partialCoreScopes'),
                      missingCoreCategoryRows=plan.get('missingCoreCategoryRows'),
                      missingCoreRoundRows=plan.get('missingCoreRoundRows'),
                      plannedPartialCoreScopes=plan.get('plannedPartialCoreScopes',0),
                      partialCoreScopesAfter=None)
        if metadata_db is not None:
            report.update(partialMetadataScopes=plan.get('partialMetadataScopes'),
                          missingMatchedMetadataCells=plan.get('missingMatchedMetadataCells'),
                          plannedPartialMetadataScopes=plan.get('plannedPartialMetadataScopes',0),
                          partialMetadataScopesAfter=None,missingMatchedMetadataCellsAfter=None,
                          incompleteFinalScoreScopes=plan.get('incompleteFinalScoreScopes'),
                          incompleteFinalScoreRows=plan.get('incompleteFinalScoreRows'),
                          plannedFinalScoreScopes=plan.get('plannedFinalScoreScopes',0),
                          incompleteFinalScoreScopesAfter=None,incompleteFinalScoreRowsAfter=None)
    if game_db is not None:
        report['gameProjection']={'status':'not_run','requestsAttempted':0,'inserted':0}
    if retention_db is not None:
        report['retentionStore']={'status':'not_run','requestsAttempted':0,'sourceWrites':0,'sidecarRefreshed':False}
    def measure(when,stamp):
        try:
            result=A['archive_health'](match_db,target.isoformat(),stamp)
            report['matchColumnHealth'+when]={k:result[k] for k in (
                'status','tournamentScopes','latestCandidateRows','disciplineCounts',
                'columnCoverage','gameObservations','decidingGameCoverage','scoreShapeCounts',
                'scoreOrientationVerified','coverageScope')}
            report['matchColumnHealth'+when+'Status']='observed'
        except (OSError,ValueError,TypeError,KeyError,sqlite3.Error):
            report['matchColumnHealth'+when+'Status']='unavailable'
    def measure_retention(when,stamp):
        try:
            report['retentionPreview'+when]=R['preview'](match_db,target,stamp)
            report['retentionPreview'+when+'Status']='observed'
        except (OSError,ValueError,TypeError,KeyError,sqlite3.Error,OverflowError):
            report['retentionPreview'+when+'Status']='unavailable'
    measure('Before',clock)
    measure_retention('Before',clock)
    baseline=None
    if live and report['matchColumnHealthBeforeStatus']=='observed':
        try:baseline=snapshot_baseline(match_db,target,clock)
        except (OSError,ValueError,TypeError,KeyError,sqlite3.Error):
            report['snapshotRegressionStatus']='unavailable'
    def emit():
        if checkpoint is not None:
            checkpoint(report)
    def finish():
        if live:
            finished_at=now or dt.datetime.now(UTC)
            measure('After',finished_at)
            measure_retention('After',finished_at)
            if report['matchColumnHealthAfterStatus']!='observed' and report['status']=='batch_completed':
                report['status']='match_health_check_failed'
            if baseline is not None and report['matchColumnHealthAfterStatus']=='observed':
                try:
                    report['snapshotRegression']=snapshot_regression(baseline,snapshot_baseline(match_db,target,now or dt.datetime.now(UTC)))
                    report['snapshotRegressionStatus']='observed'
                except (OSError,ValueError,TypeError,KeyError,sqlite3.Error):
                    report['snapshotRegressionStatus']='unavailable'
            else:report['snapshotRegressionStatus']='unavailable'
            if report['status']=='batch_completed':
                if report['snapshotRegressionStatus']!='observed':report['status']='snapshot_regression_check_failed'
                elif report['snapshotRegression']['regressionObserved']:report['status']='snapshot_regression_observed'
        if retention_db is not None and live:
            try:
                report['retentionStore']=T['refresh'](match_db,retention_db,target,now or dt.datetime.now(UTC))
            except (OSError,ValueError,TypeError,KeyError,sqlite3.Error,OverflowError):
                report['retentionStore']={'status':'retention_store_failed','requestsAttempted':0,'sourceWrites':0,'sidecarRefreshed':False}
                if report['status']=='batch_completed':report['status']='retention_store_failed'
        # Projection is local and independently reported, even if live
        # collection was skipped, blocked, or partly unsuccessful.
        if game_db is not None and live:
            W['project_staged_matches'](report,pathlib.Path(match_db),game_db)
            if report['gameProjection']['status']!='projected_private_candidates' and report['status']=='batch_completed':
                report['status']='game_projection_failed'
        emit()
        return report
    if plan['status']!='plan_ready':
        return finish()
    report['coverageBefore']=C['coverage'](calendar_db,match_db,target,clock)['calendarScopeCoveragePct']
    if not live:
        report['status']='dry_run_ready'
        emit()
        return report
    if not isinstance(key,str) or not key.strip():
        report['status']='missing_credential'
        return finish()
    runner=detail or W['match_staging_probe'](match_db,metadata_destination=metadata_db)
    report['status']='batch_in_progress'
    emit()
    for task in tasks:
        # A durable pre-call checkpoint and the ledger's guarded reservation
        # make interruptions visible; never bypass the due slot on retry.
        report['status']='attempt_pending'
        emit()
        result=W['guarded_probe'](ledger_db,'matches',key,now=now,
            due_only=True,tournament_code=task['tournamentCode'],
            match_date=task['matchDate'],detail=runner)
        status=result['status']
        saved=result.get('diagnostic',{}).get('privateStaging',{})
        storage=saved.get('status','not_staged')
        attempts=result['requestsAttempted']
        credits=result.get('budget',{}).get('reservedCredits',0)
        report['requestsAttempted']+=attempts
        report['reservedCredits']+=credits
        report['outcomes'].append(dict(status=status,storageStatus=storage,
                                       requestsAttempted=attempts,reservedCredits=credits))
        errors=saved.get('invalidOptionalFields')
        if isinstance(errors,dict) and all(type(errors.get(k)) is int and errors[k]>=0 for k in ('matchCode','scoreText','roundText')):
            report['outcomes'][-1]['invalidOptionalFields']={k:errors[k] for k in ('matchCode','scoreText','roundText')}
        if metadata_db is not None:
            meta=result.get('diagnostic',{}).get('privateMetadata',{})
            report['outcomes'][-1]['metadataStatus']=meta.get('status','not_staged')
        if status=='not_due':
            report['skippedNotDue']+=1
        elif status=='candidate_shape_observed' and result.get('outcomeRecorded') and storage in ('staged_private_candidates','already_staged'):
            report['stagedScopes']+=1
            report['insertedCandidateRows']+=saved.get('inserted',0)
            if metadata_db is not None:
                if meta.get('status') not in ('staged_private_metadata','already_staged'):
                    report['status']='metadata_staging_failed'
                    emit()
                    break
                report['metadataStagedScopes']+=1
                report['insertedMetadataRows']+=meta.get('inserted',0)
        else:
            report['status']='batch_stopped'
            emit()
            break
        report['status']='batch_in_progress'
        emit()
    else:
        report['status']='batch_completed'
    try:
        report['coverageAfter']=C['coverage'](calendar_db,match_db,target,now or dt.datetime.now(UTC))['calendarScopeCoveragePct']
    except (OSError,ValueError,TypeError,sqlite3.Error):
        report['coverageAfterStatus']='unavailable'
        if report['status']=='batch_completed':
            report['status']='coverage_check_failed'
    if metadata_db is not None or repair_core_fields:
        try:
            after,_=P['plan'](calendar_db,ledger_db,target,now or dt.datetime.now(UTC),limit,
                              match_db=match_db,missing_only=True,metadata_db=metadata_db,repair_core_fields=repair_core_fields)
            if repair_core_fields:
                report['partialCoreScopesAfter']=after.get('partialCoreScopes')
                report['missingCoreCategoryRowsAfter']=after.get('missingCoreCategoryRows')
                report['missingCoreRoundRowsAfter']=after.get('missingCoreRoundRows')
                if metadata_db is not None:
                    report['partialMetadataScopesAfter']=after.get('partialMetadataScopes')
                    report['missingMatchedMetadataCellsAfter']=after.get('missingMatchedMetadataCells')
                    report['incompleteFinalScoreScopesAfter']=after.get('incompleteFinalScoreScopes')
                    report['incompleteFinalScoreRowsAfter']=after.get('incompleteFinalScoreRows')
            if metadata_db is not None:
                report['metadataColumnCoverageAfter']=after.get('metadataColumnCoverage')
                report['missingMetadataScopesAfter']=after.get('missingMetadataScopes')
                report['metadataCoverageAfterStatus']='observed' if report['metadataColumnCoverageAfter'] is not None else 'unavailable'
        except (OSError,ValueError,TypeError,sqlite3.Error):
            if metadata_db is not None:report['metadataCoverageAfterStatus']='unavailable'
    return finish()

def self_test():
    calstage=runpy.run_path(str(ROOT/'badminton-parse-calendar-staging.py'))
    matchstage=runpy.run_path(str(ROOT/'badminton-parse-match-staging.py'))
    now=dt.datetime(2026,12,8,tzinfo=UTC)
    target=now.date()
    old={'scope':('old',{'one':(True,True,True),'two':(True,True,False)})}
    new={'scope':('new',{'one':(True,False,False),'three':(True,True,True)})}
    reg=snapshot_regression(old,new)
    assert reg==dict(refreshedScopes=1,priorRowsMissing=1,newRows=1,sharedRows=1,categoryLost=0,roundLost=1,completeGameSeriesLost=1,regressionObserved=True)
    assert not snapshot_regression(old,old)['regressionObserved']
    assert not snapshot_regression({},new)['regressionObserved']
    with tempfile.TemporaryDirectory() as td:
        cal,ledger,match=[pathlib.Path(td)/name for name in ('calendar.sqlite','ledger.sqlite','matches.sqlite')]
        W['B']['initialize'](ledger)
        rows=[dict(tournament_id=i,tournament_code=f'00000000-0000-4000-8000-{i:012d}',
                   tournament_name='Synthetic Open',date_start='2026-12-07',date_end='2026-12-09')
              for i in range(1,4)]
        calstage['ingest'](cal,dict(status='success',data=dict(year=2026,tournaments=rows,total_tournaments=3)),2026,now,now)
        payload=dict(status='success',data={'MS':[dict(match_id=1,player_1_name='Synthetic A',player_2_name='Synthetic B')]})
        matchstage['initialize'](match)
        empty=batch(cal,ledger,match,target,now=now,limit=4)
        assert empty['status']=='dry_run_ready' and empty['plannedRequests']==3
        assert empty['coverageBefore']==0.0
        assert empty['matchColumnHealthBefore']['status']=='no_archived_observations'
        assert empty['requestsAttempted']==0
        assert empty['retentionPreviewBeforeStatus']=='observed'
        assert empty['retentionPreviewBefore']['latestRows']==0
        assert empty['retentionPreviewAfterStatus']=='not_run'
        matchstage['stage'](match,payload,rows[0]['tournament_code'],target.isoformat(),now,now)
        games=pathlib.Path(td)/'games.sqlite'
        retention=pathlib.Path(td)/'retention.sqlite'
        before=(cal.read_bytes(),ledger.read_bytes(),match.read_bytes())
        calls=[]
        def fake(key,operation,code,date):
            calls.append(code)
            saved=matchstage['stage'](match,payload,code,date,now,now)
            return dict(status='candidate_shape_observed',requestsAttempted=1,privateStaging=saved)
        r=batch(cal,ledger,match,target,now=now,detail=fake,game_db=games,retention_db=retention)
        assert not retention.exists() and r['retentionStore']['status']=='not_run'
        assert not games.exists() and r['gameProjection']['status']=='not_run'
        assert r['matchColumnHealthBefore']['latestCandidateRows']==1
        assert r['matchColumnHealthBefore']['columnCoverage']['playerA']['coveragePct']==100.0
        assert r['matchColumnHealthAfter'] is None and r['matchColumnHealthAfterStatus']=='not_run'
        assert r['status']=='dry_run_ready' and r['plannedRequests']==2 and not calls
        assert before==(cal.read_bytes(),ledger.read_bytes(),match.read_bytes())
        r=batch(cal,ledger,match,target,now=now,detail=fake,repair_core_fields=True,limit=4)
        assert r['status']=='dry_run_ready' and r['plannedRequests']==3
        assert r['partialCoreScopes']==1 and r['plannedPartialCoreScopes']==1
        assert r['missingCoreRoundRows']==1 and r['partialCoreScopesAfter'] is None and not calls
        checkpoints=[]
        r=batch(cal,ledger,match,target,live=True,key='synthetic-key',now=now,limit=1,
                detail=fake,checkpoint=lambda value:checkpoints.append(value['status']),game_db=games,retention_db=retention)
        assert r['retentionStore']['status']=='private_retention_candidates_refreshed'
        assert r['retentionStore']['requestsAttempted']==0 and retention.exists()
        assert r['status']=='batch_completed' and r['stagedScopes']==1 and r['reservedCredits']==1
        assert r['snapshotRegressionStatus']=='observed' and not r['snapshotRegression']['regressionObserved']
        assert r['retentionPreviewBefore']['latestRows']==1
        assert r['retentionPreviewAfter']['latestRows']==2
        assert r['retentionPreviewAfter']['sourceWrites']==0
        assert r['retentionPreviewAfter']['requestsAttempted']==0
        assert r['coverageBefore']==33.33 and r['coverageAfter']==66.67
        assert len(calls)==1 and 'attempt_pending' in checkpoints
        r_preview=batch(cal,ledger,match,target,now=now,detail=fake,repair_core_fields=True,limit=4)
        assert r_preview['partialCoreScopes']==2 and r_preview['plannedPartialCoreScopes']==1 and r_preview['plannedRequests']==2
        assert r['gameProjection']['inserted']==2 and r['gameProjection']['requestsAttempted']==0
        assert r['outcomes'][0]['invalidOptionalFields']=={'matchCode':0,'scoreText':0,'roundText':0}
        assert r['matchColumnHealthAfter']['latestCandidateRows']==2
        assert r['matchColumnHealthAfter']['columnCoverage']['scoreText']['missing']==2
        assert 'synthetic-key' not in json.dumps(r) and calls[0] not in json.dumps(r)
        def blocked(*args):
            calls.append('blocked')
            return dict(status='rate_or_quota_limited',requestsAttempted=1)
        r=batch(cal,ledger,match,target,live=True,key='synthetic-key',now=now,detail=blocked)
        assert r['status']=='batch_stopped' and r['requestsAttempted']==1
        r=batch(cal,ledger,match,target,live=True,key='synthetic-key',now=now,detail=fake,game_db=games,retention_db=retention)
        assert r['retentionStore']['sidecarRefreshed'] and r['retentionStore']['sourceWrites']==0
        assert r['gameProjection']['alreadyProjected']==2
        assert r['matchColumnHealthBefore']==r['matchColumnHealthAfter']
        assert r['retentionPreviewBefore']==r['retentionPreviewAfter']
        assert r['status']=='provider_or_request_guard_active' and r['requestsAttempted']==0
        assert len(calls)==2
        try:batch(cal,ledger,match,target,now=now,retention_db=match)
        except ValueError:pass
        else:raise AssertionError('retention archive path collision accepted')
        try:batch(cal,ledger,match,target,now=now,game_db=match)
        except ValueError:pass
        else:raise AssertionError('game archive path collision accepted')
    with tempfile.TemporaryDirectory() as td:
        cal,ledger,match,meta=[pathlib.Path(td)/name for name in ('calendar.sqlite','ledger.sqlite','matches.sqlite','metadata.sqlite')]
        W['B']['initialize'](ledger)
        calstage['ingest'](cal,dict(status='success',data=dict(year=2026,tournaments=rows,total_tournaments=3)),2026,now,now)
        matchstage['stage'](match,payload,rows[0]['tournament_code'],target.isoformat(),now,now)
        metastore=runpy.run_path(str(ROOT/'badminton-parse-match-metadata.py'))
        calls=[]
        def staged(key,operation,code,date):
            calls.append(code)
            saved=matchstage['stage'](match,payload,code,date,now,now)
            metadata_payload=dict(status='success',data={'MS':[dict(payload['data']['MS'][0],court='Court 1')]})
            metadata=metastore['stage'](meta,metadata_payload,code,date,now,now)
            return dict(status='candidate_shape_observed',requestsAttempted=1,privateStaging=saved,privateMetadata=metadata)
        r=batch(cal,ledger,match,target,now=now,metadata_db=meta,detail=staged)
        assert r['status']=='dry_run_ready' and not meta.exists() and not calls
        assert r['missingMetadataScopes']==1 and r['plannedMetadataRecoveryScopes']==0
        assert r['metadataColumnCoverageBefore']['court']['eligible']==1
        assert r['metadataColumnCoverageAfter'] is None
        r=batch(cal,ledger,match,target,now=now,metadata_db=meta,live=True,key='synthetic-key',limit=1,detail=staged)
        assert r['status']=='batch_completed' and r['metadataStagedScopes']==1 and r['insertedMetadataRows']==1
        assert r['requestsAttempted']==1 and r['reservedCredits']==1 and len(calls)==1
        assert r['metadataFieldsUnverified'] and r['coverageAfter']==66.67
        assert r['metadataColumnCoverageAfter']['court']['coveragePct']==50.0
        assert r['missingMetadataScopesAfter']==1
        def storage_failed(key,operation,code,date):
            calls.append(code)
            saved=matchstage['stage'](match,payload,code,date,now,now)
            return dict(status='candidate_shape_observed',requestsAttempted=1,privateStaging=saved,privateMetadata={'status':'metadata_staging_failed'})
        r=batch(cal,ledger,match,target,now=now,metadata_db=meta,live=True,key='synthetic-key',detail=storage_failed)
        assert r['status']=='metadata_staging_failed' and r['stagedScopes']==1 and r['metadataStagedScopes']==0
        assert r['coverageAfter']==100 and r['reservedCredits']==1 and len(calls)==2
        assert r['metadataColumnCoverageAfter']['court']['eligible']==3
        assert r['metadataColumnCoverageAfter']['court']['coveragePct']==33.33
        assert r['missingMetadataScopesAfter']==2
        assert r['matchColumnHealthAfter']['latestCandidateRows']==3
        assert r['matchColumnHealthAfter']['columnCoverage']['discipline']['present']==3
        assert 'synthetic-key' not in json.dumps(r)
        # Core storage succeeded for the failed metadata scope. It must not
        # disappear from future plans, but the existing due slot still applies.
        r=batch(cal,ledger,match,target,now=now,metadata_db=meta,detail=staged,limit=4)
        assert r['missingMetadataScopes']==2 and r['plannedMetadataRecoveryScopes']==1
        assert r['requestsAttempted']==0 and len(calls)==2
        try:batch(cal,ledger,match,target,now=now,metadata_db=match)
        except ValueError:pass
        else:raise AssertionError('metadata archive path collision accepted')
    print('PASS: optional metadata batch, dry run and isolated storage failure')
    print('PASS: dry run, bounded guarded batch, checkpoint, cooldown and scope recovery')

def main():
    p=argparse.ArgumentParser()
    p.add_argument('--calendar-db',required=True)
    p.add_argument('--ledger-db',required=True)
    p.add_argument('--match-db',required=True)
    p.add_argument('--report',required=True)
    p.add_argument('--metadata-db',help='Optional distinct private raw metadata archive')
    p.add_argument('--retention-db',help='Optional distinct authorized private retention sidecar (live only)')
    p.add_argument('--project-games',help='Optional distinct private Game 1–3 projection database (live mode only)')
    p.add_argument('--repair-core-fields',action='store_true',help='Also recover archived scopes with missing category or round (within existing due slots)')
    p.add_argument('--date',type=dt.date.fromisoformat)
    p.add_argument('--limit',type=int,default=2)
    p.add_argument('--live',action='store_true',help='Explicitly allow guarded requests')
    p.add_argument('--authorized-private-use',action='store_true',required=True)
    a=p.parse_args()
    try:
        paths=list(map(W['private_path'],(a.calendar_db,a.ledger_db,a.match_db,a.report)))
        metadata=W['private_path'](a.metadata_db) if a.metadata_db else None
        games=W['private_path'](a.project_games) if a.project_games else None
        retention=W['private_path'](a.retention_db) if a.retention_db else None
        paths.extend(p for p in (metadata,games,retention) if p is not None)
        if len(set(paths))!=len(paths) or not paths[3].parent.is_dir():
            raise ValueError('distinct_private_paths_required')
        for i,x in enumerate(paths):
            for y in paths[:i]:
                if x.exists() and y.exists() and x.samefile(y):
                    raise ValueError('distinct_private_paths_required')
        cal,ledger,match,out=paths[:4]
        r=batch(cal,ledger,match,a.date or dt.datetime.now(BKK).date(),limit=a.limit,
                live=a.live,key=os.environ.get('PARSE_API_KEY',''),
                checkpoint=lambda value:W['save_report'](out,value),metadata_db=metadata,game_db=games,repair_core_fields=a.repair_core_fields,retention_db=retention)
        print(json.dumps(r,sort_keys=True))
        return 0 if r['status'] in ('dry_run_ready','batch_completed') else 1
    except (OSError,ValueError,TypeError,KeyError,sqlite3.Error):
        print('Private recovery batch unavailable; inspect durable ledger and report before retry')
        return 1

if __name__=='__main__':
    import sys
    if sys.argv[1:]==['--self-test']:
        self_test()
    else:
        sys.exit(main())
