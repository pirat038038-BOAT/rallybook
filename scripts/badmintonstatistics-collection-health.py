"""Read-only private collection health and latest-candidate column coverage."""
import argparse
import contextlib
import datetime as dt
import json
import pathlib
import runpy
import sqlite3
import tempfile

ROOT=pathlib.Path(__file__).resolve().parent
F=runpy.run_path(str(ROOT/'badmintonstatistics-authorized-fetch.py'))
H=F['H']
P=H['P']
UTC=dt.timezone.utc
FIELDS={
    'ranking':('category','sourceMemberIds','name','rank','points','publishedDate'),
    'tournaments':('tournamentSourceId','name','dateFrom','dateTo','place','grade'),
    'matches':('tournamentSourceId','category','round','sourceMemberIdsA','sourceMemberIdsB',
               'playerA','playerB','scoreText','gameScoreCandidate','rankTextA','rankTextB','durationText','matchDate')}
STALE_AFTER={'ranking':dt.timedelta(days=7),'tournaments':dt.timedelta(days=7),'matches':None}

def ro(path):
    return sqlite3.connect(path.resolve().as_uri()+'?mode=ro',uri=True,timeout=10)

def timestamp(value,now=None):
    t=dt.datetime.fromisoformat(value)
    if t.tzinfo is None or (now is not None and t>now):
        raise ValueError('invalid_timestamp')
    return t

def guard_health(path,now):
    result=dict(status='guard_not_initialized',lastAttempt=None,nextEligibleAttempt=None,
                providerRestriction=None,reviewRequired=False,attemptHistory=None)
    if not path.exists():return result
    with contextlib.closing(ro(path)) as con:
        con.execute('BEGIN')
        tables={r[0] for r in con.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        if 'bstats_request_guard' not in tables:
            raise ValueError('invalid_guard_database')
        rows=con.execute('SELECT id,last_attempt FROM bstats_request_guard').fetchall()
        if len(rows)>1 or (rows and rows[0][0]!=1):raise ValueError('invalid_request_guard')
        if 'bstats_attempt_history' in tables:
            counts={}
            inserted=0
            for started,kind,finished,outcome,http_status,n in con.execute(
                    'SELECT started_at,kind,finished_at,outcome,http_status,inserted FROM bstats_attempt_history'):
                t=timestamp(started,now)
                if kind not in FIELDS or type(n) is not int or n<0:
                    raise ValueError('invalid_attempt_history')
                if outcome=='pending':
                    if finished is not None or n!=0 or http_status is not None:raise ValueError('invalid_pending_attempt')
                elif outcome not in F['OUTCOMES'] or finished is None or timestamp(finished,now)<t:
                    raise ValueError('invalid_attempt_outcome')
                counts[outcome]=counts.get(outcome,0)+1
                inserted+=n
            total=sum(counts.values())
            pending=counts.get('pending',0)
            successful=counts.get('private_capture_complete',0)
            if pending>1:raise ValueError('multiple_pending_attempts')
            result['attemptHistory']=dict(reserved=total,completed=total-pending,successful=successful,
                failed=total-pending-successful,pending=pending,insertedRows=inserted,outcomeCounts=counts)
        next_due=None
        if rows:
            previous=timestamp(rows[0][1],now)
            result['lastAttempt']=previous.isoformat()
            next_due=previous+F['INTERVAL']
        if 'bstats_provider_guard' in tables:
            blocked=con.execute('SELECT id,reason,until_at FROM bstats_provider_guard').fetchall()
            if len(blocked)>1 or (blocked and blocked[0][0]!=1):raise ValueError('invalid_provider_guard')
            if blocked:
                _,reason,until=blocked[0]
                if reason not in ('access_denied','provider_cooldown'):raise ValueError('invalid_restriction')
                if until is None:
                    return dict(result,status='provider_review_required',providerRestriction=reason,reviewRequired=True)
                if reason=='access_denied':raise ValueError('invalid_denial_expiry')
                deadline=timestamp(until)
                if deadline>now:
                    result['providerRestriction']=reason
                    next_due=max(next_due,deadline) if next_due else deadline
        if result['attemptHistory'] and result['attemptHistory']['pending']:
            return dict(result,status='attempt_review_required',reviewRequired=True)
        result['nextEligibleAttempt']=next_due.isoformat() if next_due else None
        result['status']='provider_cooldown' if result['providerRestriction'] else 'not_due' if next_due and next_due>now else 'eligible_by_local_guard'
        return result

def present(row,field):
    v=row.get(field)
    if field in ('rankTextA','rankTextB'):
        return isinstance(v,str) and bool(v.strip()) and v.strip() not in ('-','—','–','?')
    return v is not None and v!='' and v!=[] and v!={}

CATEGORIES=('MS','WS','MD','WD','XD','unknown')

def field_counts(kind):
    return {f:dict(present=0,total=0,pct=None) for f in FIELDS[kind]}

def category_counts():
    return {kind:{c:dict(rows=0,fields=field_counts(kind)) for c in CATEGORIES}
            for kind in ('ranking','matches')}

def count_fields(fields,row):
    for f,item in fields.items():
        item['total']+=1
        item['present']+=int(present(row,f))

def finalize_fields(fields):
    for item in fields.values():
        item['pct']=round(100*item['present']/item['total'],2) if item['total'] else None
        item['missing']=item['total']-item['present']

def archive_health(path,now):
    report={k:dict(latestRows=0,scopes=0,newestObservation=None,ageHours=None,
                   freshness='not_observed',fields={f:dict(present=0,total=0,pct=None) for f in fields})
            for k,fields in FIELDS.items()}
    categories=category_counts()
    if not path.exists():
        for group in report.values():finalize_fields(group['fields'])
        for groups in categories.values():
            for group in groups.values():finalize_fields(group['fields'])
        return dict(status='archive_not_initialized',kinds=report,byCategory=categories)
    with contextlib.closing(ro(path)) as con:
        con.execute('BEGIN')
        if con.execute("""SELECT 1 FROM bstats_snapshots s WHERE s.row_count!=(
            SELECT COUNT(*) FROM bstats_candidates r WHERE r.scope=s.scope
            AND r.observed_at=s.observed_at) LIMIT 1""").fetchone():
            raise ValueError('inconsistent_archive')
        if con.execute("""SELECT 1 FROM bstats_candidates r WHERE NOT EXISTS(
            SELECT 1 FROM bstats_snapshots s WHERE s.scope=r.scope AND s.observed_at=r.observed_at) LIMIT 1""").fetchone():
            raise ValueError('orphan_candidates')
        latest={}
        for scope,stamp,kind,n in con.execute('SELECT scope,observed_at,kind,row_count FROM bstats_snapshots ORDER BY observed_at'):
            t=timestamp(stamp,now)
            if kind not in FIELDS or n<1 or t.utcoffset()!=dt.timedelta(0) or t.isoformat(timespec='microseconds')!=stamp:
                raise ValueError('invalid_snapshot')
            if kind=='matches':
                native=scope.removeprefix('matches:')
                if scope!='matches:'+native or P['source_id'](P['BASE']+'Tournament?tournamentid='+native,'/Tournament','tournamentid')!=native:
                    raise ValueError('invalid_match_scope')
            elif scope!=kind:raise ValueError('invalid_scope')
            latest[scope]=(stamp,kind,n)
        catalog=set();match_scopes=set()
        for scope,(stamp,kind,n) in latest.items():
            group=report[kind]
            group['scopes']+=1;group['latestRows']+=n
            if group['newestObservation'] is None or stamp>group['newestObservation']:
                group['newestObservation']=stamp
            if kind=='matches':match_scopes.add(scope.removeprefix('matches:'))
            for (raw,) in con.execute('SELECT payload FROM bstats_candidates WHERE scope=? AND observed_at=?',(scope,stamp)):
                row=json.loads(raw)
                if not isinstance(row,dict):raise ValueError('invalid_candidate')
                if kind=='matches' and row.get('tournamentSourceId')!=scope.removeprefix('matches:'):
                    raise ValueError('wrong_match_scope')
                if kind=='tournaments':
                    ident=row['tournamentSourceId']
                    if ident in catalog:raise ValueError('duplicate_catalog_id')
                    catalog.add(ident)
                count_fields(group['fields'],row)
                if kind in categories:
                    cat=row.get('category')
                    selected=cat if isinstance(cat,str) and cat in CATEGORIES[:-1] else 'unknown'
                    sub=categories[kind][selected]
                    sub['rows']+=1
                    count_fields(sub['fields'],row)
        for kind,group in report.items():
            total=group['latestRows']
            if total:
                age=now-timestamp(group['newestObservation'],now)
                group['ageHours']=round(age.total_seconds()/3600,2)
                limit=STALE_AFTER[kind]
                group['freshness']='historical_capture_only' if limit is None else 'capture_stale' if age>limit else 'capture_recent'
            finalize_fields(group['fields'])
        for kind,groups in categories.items():
            if sum(g['rows'] for g in groups.values())!=report[kind]['latestRows']:
                raise ValueError('category_total_mismatch')
            for group in groups.values():finalize_fields(group['fields'])
        return dict(status='private_archive_observed',kinds=report,byCategory=categories,catalogNativeIds=len(catalog),
                    catalogWithMatchSnapshots=len(catalog&match_scopes),
                    catalogScopeCoveragePct=round(100*len(catalog&match_scopes)/len(catalog),2) if catalog else None)

def health(db,ledger,now=None):
    now=now or dt.datetime.now(UTC)
    if now.tzinfo is None:raise ValueError('invalid_time')
    db,ledger=map(P['private_path'],(db,ledger))
    if db==ledger or (db.exists() and ledger.exists() and db.samefile(ledger)):
        raise ValueError('distinct_private_paths_required')
    guard=guard_health(ledger,now)
    return dict(status='private_collection_health',checkedAt=now.isoformat(),
                guard=guard,archive=archive_health(db,now),
                coverageBasis='field_presence_in_latest_private_candidate_snapshots',
                attemptHistoryAvailable=guard['attemptHistory'] is not None,officialRankingVerified=False,
                officialResultsVerified=False,worldwideCoveragePct=None,
                publicationEnabled=False,requestsAttempted=0)

def self_test():
    now=dt.datetime(2026,12,8,tzinfo=UTC)
    base=P['BASE']
    with tempfile.TemporaryDirectory() as td:
        db=pathlib.Path(td)/'archive.sqlite';ledger=pathlib.Path(td)/'guard.sqlite'
        r=health(db,ledger,now)
        assert r['guard']['status']=='guard_not_initialized' and r['archive']['status']=='archive_not_initialized'
        assert not db.exists() and not ledger.exists()
        assert F['reserve'](ledger,now)=='reserved'
        ranking='<table><tr><th>Players</th><th>Rk</th><th>Category</th><th>Points</th></tr><tr><td><a href="/Player?playerid=101">Synthetic A</a></td><td>1</td><td>MS</td><td>0</td></tr></table>'
        assert H['ingest'](db,ranking,'ranking',base+'Rankings',now,now)['inserted']==1
        catalog='<table><tr><th>Tournament</th><th>Dates</th><th>Place</th><th>Grade</th></tr><tr><td><a href="/Tournament?tournamentid=A">Synthetic Open</a></td><td>1/5/2026-3/5/2026</td><td>Test</td><td></td></tr></table>'
        assert H['ingest'](db,catalog,'tournaments',base+'Tournament',now,now)['inserted']==1
        match='<table><tr>'+''.join('<th>'+v+'</th>' for v in P['MATCH_HEADER'])+'</tr><tr><td>MS</td></tr><tr><td>Final</td><td>-</td><td><a href="/Player?playerid=101">Synthetic A</a></td><td>21-19 / 21-18</td><td><a href="/Player?playerid=202">Synthetic B</a></td><td>12</td><td>45</td></tr></table>'
        assert H['ingest'](db,match,'matches',base+'Tournament?tournamentid=A',now,now)['inserted']==1
        before=(db.read_bytes(),ledger.read_bytes())
        r=health(db,ledger,now)
        assert r['guard']['status']=='not_due' and r['archive']['catalogScopeCoveragePct']==100
        fields=r['archive']['kinds']['ranking']['fields']
        assert fields['points']['pct']==100 and fields['publishedDate']['pct']==0
        fields=r['archive']['kinds']['matches']['fields']
        assert fields['gameScoreCandidate']['pct']==100 and fields['rankTextA']['pct']==0 and fields['rankTextB']['pct']==100
        assert fields['matchDate']['pct']==0 and r['archive']['kinds']['tournaments']['fields']['grade']['pct']==0
        assert (db.read_bytes(),ledger.read_bytes())==before and 'Synthetic' not in json.dumps(r)
        assert health(db,ledger,now+dt.timedelta(days=8))['archive']['kinds']['ranking']['freshness']=='capture_stale'
        F['record_restriction'](ledger,429,'28800',now)
        assert health(db,ledger,now+dt.timedelta(hours=7))['guard']['status']=='provider_cooldown'
        assert health(db,ledger,now+dt.timedelta(hours=8))['guard']['status']=='eligible_by_local_guard'
        F['record_restriction'](ledger,403,None,now)
        assert health(db,ledger,now+dt.timedelta(days=30))['guard']['reviewRequired']
        with sqlite3.connect(db) as con:con.execute('UPDATE bstats_snapshots SET row_count=999')
        try:health(db,ledger,now)
        except ValueError:pass
        else:raise AssertionError('corrupt archive accepted')
    with tempfile.TemporaryDirectory() as td:
        db=pathlib.Path(td)/'archive.sqlite';ledger=pathlib.Path(td)/'guard.sqlite'
        assert F['reserve'](ledger,now,'ranking')=='reserved'
        F['finish_attempt'](ledger,now,now,dict(status='request_failed',inserted=0))
        later=now+F['INTERVAL']
        assert F['reserve'](ledger,later,'matches')=='reserved'
        before=ledger.read_bytes()
        r=health(db,ledger,later)
        assert r['attemptHistoryAvailable'] and r['guard']['status']=='attempt_review_required'
        h=r['guard']['attemptHistory']
        assert h['reserved']==2 and h['completed']==1 and h['failed']==1 and h['pending']==1 and h['successful']==0
        assert ledger.read_bytes()==before and not db.exists()
    with tempfile.TemporaryDirectory() as td:
        db=pathlib.Path(td)/'archive.sqlite';ledger=pathlib.Path(td)/'guard.sqlite'
        def rankrow(cat,ident,points):
            ids=[ident] if cat in ('MS','WS') else [ident,ident+'B']
            links=' '.join('<a href="/Player?playerid='+i+'">Synthetic</a>' for i in ids)
            return '<tr><td>'+links+'</td><td>1</td><td>'+cat+'</td><td>'+str(points)+'</td></tr>'
        def board(rows):
            return '<table><tr><th>Players</th><th>Rk</th><th>Category</th><th>Points</th></tr>'+rows+'</table>'
        assert H['ingest'](db,board(rankrow('MS','old',50)),'ranking',base+'Rankings',now,now)['inserted']==1
        later=now+dt.timedelta(days=1)
        html=board(''.join(rankrow(cat,str(i+1),0 if i==0 else 100) for i,cat in enumerate(CATEGORIES[:-1])))
        assert H['ingest'](db,html,'ranking',base+'Rankings',later,later)['inserted']==5
        before=db.read_bytes()
        r=health(db,ledger,later)['archive']
        groups=r['byCategory']['ranking']
        assert all(groups[c]['rows']==1 and groups[c]['fields']['points']['pct']==100 for c in CATEGORIES[:-1])
        assert groups['MS']['fields']['publishedDate']['missing']==1
        assert groups['unknown']['rows']==0 and groups['unknown']['fields']['rank']['pct'] is None
        assert r['kinds']['ranking']['latestRows']==5
        assert r['kinds']['ranking']['fields']['points']['present']==sum(g['fields']['points']['present'] for g in groups.values())
        assert all(g['fields']['scoreText']['pct'] is None for g in r['byCategory']['matches'].values())
        assert db.read_bytes()==before and not ledger.exists()
    print('PASS: read-only guard, latest column presence, zero points, stale captures and archive integrity')

def main():
    p=argparse.ArgumentParser()
    p.add_argument('--db',required=True)
    p.add_argument('--ledger',required=True)
    p.add_argument('--authorized-private-use',action='store_true',required=True)
    a=p.parse_args()
    try:
        print(json.dumps(health(a.db,a.ledger),sort_keys=True))
        return 0
    except (OSError,ValueError,TypeError,KeyError,sqlite3.Error):
        print('Private collection health unavailable or invalid')
        return 1

if __name__=='__main__':
    import sys
    if sys.argv[1:]==['--self-test']:self_test()
    else:sys.exit(main())
