"""Read-only Parse ranking candidate coverage by latest observation."""
import argparse
import datetime as dt
import json
import os
import pathlib
import re
import runpy
import sqlite3
import tempfile

ROOT=pathlib.Path(__file__).resolve().parent
S=runpy.run_path(str(ROOT/'badminton-parse-ranking-staging.py'))
W=runpy.run_path(str(ROOT/'badminton-parse-local-worker.py'))
L=runpy.run_path(str(ROOT/'badminton-parse-health.py'))
UTC=dt.timezone.utc
DISCIPLINES=S['DISCIPLINES']

def health(db,now=None,*,top=100):
    now=now or dt.datetime.now(UTC)
    if now.tzinfo is None or type(top) is not int or not 1<=top<=1800:
        raise ValueError('invalid_scope')
    path=S['private_path'](db)
    report=dict(status='archive_missing',checkedAt=now.isoformat(),topPerDiscipline=top,
                targetPositions=top*len(DISCIPLINES),requestsAttempted=0,
                publicationEnabled=False,officialDataImported=False,publishedRankingWeekVerified=False,
                latestObservation=None,groups=None,rankCoveragePct=None,pointsCoveragePct=None)
    if not path.exists():return report
    conn=sqlite3.connect(path.as_uri()+'?mode=ro',uri=True,timeout=5)
    try:
        conn.execute('BEGIN')
        stamps=[]
        for stamp,count in conn.execute('SELECT observed_at,row_count FROM ranking_candidate_snapshots'):
            parsed=dt.datetime.fromisoformat(stamp)
            if parsed.tzinfo is None or parsed>now or type(count) is not int or count<1:
                raise ValueError('invalid_snapshot')
            if conn.execute('SELECT COUNT(*) FROM ranking_candidate_rows WHERE observed_at=?',(stamp,)).fetchone()[0]!=count:
                raise ValueError('snapshot_count_mismatch')
            stamps.append((parsed,stamp))
        if len({p for p,_ in stamps})!=len(stamps):
            raise ValueError('ambiguous_timestamp')
        if conn.execute('SELECT 1 FROM ranking_candidate_rows r WHERE NOT EXISTS (SELECT 1 FROM ranking_candidate_snapshots s WHERE s.observed_at=r.observed_at) LIMIT 1').fetchone():
            raise ValueError('orphan_rows')
        if not stamps:return dict(report,status='no_archived_observations')
        parsed,stamp=max(stamps)
        groups={d:{} for d in DISCIPLINES}
        for discipline,ident,rank,name,points in conn.execute('SELECT discipline,source_player_id,rank,name,points FROM ranking_candidate_rows WHERE observed_at=?',(stamp,)):
            if discipline not in groups or not isinstance(ident,str) or not re.fullmatch(r'[A-Za-z0-9_-]{1,80}',ident) or type(rank) is not int or not 1<=rank<=100000 or not isinstance(name,str) or not 1<=len(name.strip())<=200 or (points is not None and (type(points) is not int or points<0)):
                raise ValueError('invalid_candidate_row')
            if rank<=top:groups[discipline].setdefault(rank,[]).append(points)
        def pct(n,d):return round(100*n/d,2)
        result={}
        for d,positions in groups.items():
            unique=[v[0] for v in positions.values() if len(v)==1]
            ranks=len(unique)
            points=sum(v is not None for v in unique)
            ambiguous=sum(len(v)>1 for v in positions.values())
            result[d]=dict(targetPositions=top,unambiguousRankPositions=ranks,pointsPositions=points,
                           ambiguousRankPositions=ambiguous,missingRankPositions=top-ranks,
                           missingPointsPositions=top-points,rankCoveragePct=pct(ranks,top),
                           pointsCoveragePct=pct(points,top))
        total_ranks=sum(v['unambiguousRankPositions'] for v in result.values())
        total_points=sum(v['pointsPositions'] for v in result.values())
        return dict(report,status='private_archive_observed',latestObservation=stamp,
                    ageHours=round((now-parsed).total_seconds()/3600,2),snapshotCount=len(stamps),
                    groups=result,rankCoveragePct=pct(total_ranks,report['targetPositions']),
                    pointsCoveragePct=pct(total_points,report['targetPositions']))
    finally:
        conn.close()

def refresh(db,ledger,now=None,*,top=100,live=False,key='',runner=None,checkpoint=None):
    clock=lambda: now or dt.datetime.now(UTC)
    db,ledger=map(S['private_path'],(db,ledger))
    if db==ledger or (db.exists() and ledger.exists() and db.samefile(ledger)):
        raise ValueError('distinct_private_paths_required')
    if not db.parent.is_dir() or not ledger.parent.is_dir():
        raise ValueError('private_parent_required')
    before=health(db,clock(),top=top)
    h=L['health'](ledger,clock())
    report=dict(mode='live_opt_in' if live else 'dry_run',rankingBefore=before,rankingAfter=None,
                ledgerStatus=h['status'],remainingLocalBudget=h.get('remainingBudget'),
                requestsAttempted=0,reservedCredits=0,estimatedRefreshCredits=0,
                publicationEnabled=False,officialDataImported=False,refreshReason=None,
                nextEligibleAt=None,refreshBlockReason=None,outcome=None)
    def emit(status):
        report['status']=status
        if checkpoint is not None:checkpoint(report)
        return report
    if before['status']!='private_archive_observed':reason='missing_observation'
    elif clock()-dt.datetime.fromisoformat(before['latestObservation'])>=dt.timedelta(days=7):reason='weekly_refresh'
    else:reason=None
    report['refreshReason']=reason
    if not reason:return emit('fresh_observation')
    slot=h.get('dueSlots',{}).get('ranking',{'due':True})
    report['nextEligibleAt']=slot.get('nextEligibleAt')
    if h['status'] not in ('ledger_ready','budget_exhausted'):blocked='ledger_unavailable'
    elif h['providerCooldownActive']:blocked='provider_cooldown'
    elif h['unresolvedGuardActive']:blocked='unresolved_attempt'
    elif not slot['due']:blocked='not_due'
    elif h['remainingBudget']<W['B']['COST']['get_rankings']:blocked='monthly_budget'
    elif h['recentAttempts']>=h['minuteCap']:blocked='minute_budget'
    else:blocked=None
    report['refreshBlockReason']=blocked
    if blocked:return emit('refresh_deferred')
    report['estimatedRefreshCredits']=W['B']['COST']['get_rankings']
    if not live:return emit('dry_run_ready')
    if not isinstance(key,str) or not key.strip():return emit('missing_credential')
    emit('ranking_attempt_pending')
    r=W['guarded_probe'](ledger,'ranking',key,now=now,due_only=True,
                         ranking=runner or W['ranking_staging_probe'](db))
    saved=r.get('diagnostic',{}).get('privateStaging',{})
    report.update(requestsAttempted=r['requestsAttempted'],reservedCredits=r.get('budget',{}).get('reservedCredits',0),
                  outcome=dict(status=r['status'],storageStatus=saved.get('status','not_staged')))
    emit('ranking_attempt_observed')
    try:report['rankingAfter']=health(db,clock(),top=top)
    except (OSError,ValueError,TypeError,sqlite3.Error):
        return emit('ranking_health_check_failed')
    if r['status']!='candidate_shape_observed' or not r.get('outcomeRecorded') or saved.get('status') not in ('staged_private_candidates','already_staged'):
        return emit('ranking_refresh_stopped')
    if report['rankingAfter']['status']!='private_archive_observed':
        return emit('ranking_health_check_failed')
    return emit('ranking_refresh_observed')

def self_test():
    now=dt.datetime(2026,12,8,tzinfo=UTC)
    row=dict(rank=1,player_name='Synthetic Athlete',player_id='source-1',points=123)
    with tempfile.TemporaryDirectory() as td:
        db=pathlib.Path(td)/'rank.sqlite'
        assert health(db,now)['status']=='archive_missing' and not db.exists()
        S['stage'](db,dict(status='success',data={d:[row] for d in DISCIPLINES}),now,now)
        r=health(db,now,top=2)
        assert r['rankCoveragePct']==50 and r['pointsCoveragePct']==50
        later=now+dt.timedelta(days=7)
        S['stage'](db,dict(status='success',data={'MS':[row,dict(row,player_id='source-2'),dict(row,player_id='source-3',rank=2,points=None)]}),later,later)
        before=db.read_bytes()
        r=health(db,later,top=2)
        assert r['rankCoveragePct']==10 and r['pointsCoveragePct']==0
        assert r['groups']['MS']['ambiguousRankPositions']==1 and r['groups']['WS']['missingRankPositions']==2
        assert 'Synthetic Athlete' not in json.dumps(r) and db.read_bytes()==before
        try:health(db,now)
        except ValueError:pass
        else:raise AssertionError('future observation accepted')
        with sqlite3.connect(db) as conn:conn.execute('UPDATE ranking_candidate_snapshots SET row_count=99')
        try:health(db,later)
        except ValueError:pass
        else:raise AssertionError('invalid archive accepted')
    with tempfile.TemporaryDirectory() as td:
        db,ledger=[pathlib.Path(td)/n for n in ('ranking.sqlite','ledger.sqlite')]
        W['B']['initialize'](ledger)
        calls=[]
        def runner(key):
            calls.append(1)
            saved=S['stage'](db,dict(status='success',data={d:[row] for d in DISCIPLINES}),now,now)
            return dict(status='candidate_shape_observed',requestsAttempted=1,privateStaging=saved)
        r=refresh(db,ledger,now,top=1,runner=runner)
        assert r['status']=='dry_run_ready' and r['estimatedRefreshCredits']==2 and not db.exists() and not calls
        checkpoints=[]
        r=refresh(db,ledger,now,top=1,live=True,key='synthetic-key',runner=runner,checkpoint=lambda v:checkpoints.append(v['status']))
        assert r['status']=='ranking_refresh_observed' and r['reservedCredits']==2 and r['requestsAttempted']==1
        assert r['rankingAfter']['pointsCoveragePct']==100 and 'ranking_attempt_pending' in checkpoints
        assert refresh(db,ledger,now,live=True,key='synthetic-key',runner=runner)['status']=='fresh_observation'
        assert len(calls)==1
        later=now+dt.timedelta(days=7)
        r=refresh(db,ledger,later,top=1)
        assert r['status']=='dry_run_ready' and r['refreshReason']=='weekly_refresh'
        r=refresh(db,ledger,later,live=True,key='synthetic-key',runner=lambda key:dict(status='rate_or_quota_limited',requestsAttempted=1))
        assert r['status']=='ranking_refresh_stopped' and r['rankingAfter']['latestObservation']==r['rankingBefore']['latestObservation']
        assert refresh(db,ledger,later)['refreshBlockReason']=='provider_cooldown'
    print('PASS: ranking and points coverage, weekly refresh, guarded quota and dry run')

def main():
    p=argparse.ArgumentParser()
    p.add_argument('--db',required=True)
    p.add_argument('--top',type=int,default=100)
    p.add_argument('--ledger-db',help='Optional durable shared ledger for weekly refresh preview')
    p.add_argument('--live',action='store_true',help='Explicitly allow one guarded weekly ranking request')
    p.add_argument('--report',help='Separate private checkpoint report (required for live refresh)')
    p.add_argument('--authorized-private-use',action='store_true',required=True)
    a=p.parse_args()
    try:
        if a.live and (not a.ledger_db or not a.report):p.error('live refresh requires ledger and report')
        if a.report and not a.ledger_db:p.error('report requires ledger')
        if a.ledger_db:
            db,ledger=map(S['private_path'],(a.db,a.ledger_db))
            out=S['private_path'](a.report) if a.report else None
            if out is not None and (not out.parent.is_dir() or any(out==x or (out.exists() and x.exists() and out.samefile(x)) for x in (db,ledger))):
                raise ValueError('distinct_private_report_required')
            r=refresh(db,ledger,top=a.top,live=a.live,key=os.environ.get('PARSE_API_KEY',''),
                      checkpoint=(lambda v:W['save_report'](out,v)) if out is not None else None)
            print(json.dumps(r,sort_keys=True))
            return 0 if r['status'] in ('fresh_observation','dry_run_ready','ranking_refresh_observed') else 1
        r=health(a.db,top=a.top)
        print(json.dumps(r,sort_keys=True))
        return 0 if r['status']=='private_archive_observed' else 1
    except (OSError,ValueError,TypeError,sqlite3.Error):
        print('Private ranking archive invalid')
        return 1

if __name__=='__main__':
    import sys
    if sys.argv[1:]==['--self-test']:self_test()
    else:sys.exit(main())
